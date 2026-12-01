"""Authorized checkpoint contracts; asynchronous broker marks are not live quotes."""
import ast
import copy
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from datetime import datetime

import pandas as pd
import pytest
import config
import portfolio_dashboard as dashboard
import report_generator
import price_fetcher
from price_fetcher import PriceFetcher

# Checked-in source evidence keeps checkpoint tests portable to CI/deployment clones.
STAGING = Path(__file__).parent / 'stocktake-2026-12-01'


def staged(name):
    return json.loads((STAGING / f'{name}.json').read_text())


def test_exact_accounts_membership_basis_and_checkpoint():
    accounts = {a['account_id']: a for a in config.PORTFOLIO_ACCOUNTS}
    assert set(accounts) == {'1183194735', '1182076586', 'revolut-investment'}
    for name in ('account-1', 'account-2'):
        evidence = staged(name)
        account = accounts[evidence['matched_existing_account_id']]
        assert account['cash_balance_eur'] == evidence['cash_balance_eur']
        assert {h['isin'] for h in account['holdings']} == {h['isin'] for h in evidence['holdings']}
        for row in evidence['holdings']:
            actual = next(h for h in account['holdings'] if h['isin'] == row['isin'])
            assert all(actual[k] == v for k, v in row.items())
    rev = accounts['revolut-investment']
    assert rev['cash_balance_eur'] == 3819.77
    assert {h['symbol'] for h in rev['holdings']} == {'ANT', 'SKHY'}
    for row in staged('revolut-investment')['positions']:
        actual = next(h for h in rev['holdings'] if h['symbol'] == row['symbol'])
        assert all(actual[k] == v for k, v in row.items())
    stocks = {s['symbol']: s for s in config.STOCKS}
    assert stocks['XEON.DE']['quantity'] == 669
    assert stocks['XEON.DE']['value_eur'] == pytest.approx(100990.90)
    assert stocks['CASH']['quantity'] == pytest.approx(30977.90)
    assert stocks['CASH']['price'] == 1
    assert not stocks['CASH'].get('native_cash_adjustments')
    assert stocks['CASH']['confirmed_withdrawal_eur'] == 0
    assert sum(s['value_eur'] for s in config.STOCKS) == pytest.approx(471220.90)
    assert config.ASSET_RECONCILIATION['total_assets_eur'] == 471220.90
    assert config.ASSET_RECONCILIATION['valuation_adjustments_eur'] == 0
    assert config.ASSET_SNAPSHOT_DATE == config.HOLDINGS_UPDATED_DATE == '2026-12-01'


def test_checkpoint_rebuild_is_idempotent_and_does_not_mutate_input():
    assert hasattr(config, 'apply_stocktake')
    before = copy.deepcopy(config.PORTFOLIO_ACCOUNTS)
    once = config.apply_stocktake(before)
    assert config.apply_stocktake(once) == once == config.PORTFOLIO_ACCOUNTS
    assert before == config.PORTFOLIO_ACCOUNTS
    assert config._aggregate_stocks(once) == config.STOCKS


def test_covestro_paid_once_with_known_dates_and_unknown_gross_tax():
    assert not any(s.get('isin') == 'DE0006062144' for s in config.STOCKS)
    payouts = [t for t in config.EXECUTED_TRADES if t.get('isin') == 'DE0006062144']
    assert len(payouts) == 1
    event = payouts[0]
    assert event['booking_date'] == '2026-11-17'
    assert event['value_date'] == '2026-11-16'
    assert event['net_cash_proceeds_eur'] == 5756.50
    assert event['gross_proceeds_eur'] is event['taxes_eur'] is event['fees_eur'] is None
    assert event['cash_already_in_checkpoint'] is True
    assert not event.get('execution_time')


def test_gazprom_retains_units_zero_mark_without_requesting_quote(monkeypatch):
    gazprom = next((s for s in config.STOCKS if s.get('isin') == 'US3682872078'), None)
    assert gazprom is not None
    assert gazprom['quantity'] == 400
    assert gazprom['cost_basis_eur'] == 1776.80
    monkeypatch.setattr(price_fetcher, 'fetch_yfinance_history', lambda *a, **k: pytest.fail('No market quote for zero broker mark'))
    result, failed = PriceFetcher().fetch_stock_prices([gazprom], show_progress=False)
    assert failed == []
    assert result[0]['current_price'] == 0
    assert result[0]['price_source'] == 'broker_zero_mark'
    sanitized, _ = PriceFetcher().sanitize_stock_prices(result)
    assert PriceFetcher().get_portfolio_value(sanitized) == 0


def test_ant_full_mixed_basis_combines_known_eur_and_usd_without_tax_basis_invention():
    ant = next(s.copy() for s in config.STOCKS if s['symbol'] == 'ANT')
    assert ant['quantity'] == 154.0267791
    assert ant['account_quantities'] == {'1182076586': 60, 'revolut-investment': 94.0267791}
    assert ant['cost_basis_eur'] is None  # incomplete actual EUR basis
    assert ant['known_cost_basis_eur'] == 6034.56
    assert ant['cost_basis_usd'] == 7825.86
    ant.update(current_price=100 / 1.25, valuation_fx_rate=1 / 1.25)
    row = dashboard.build_portfolio_heatmap_rows([ant], color_mode='since_purchase')[0]
    basis = 6034.56 + 7825.86 / 1.25
    assert row['performance_pct'] == pytest.approx((ant['quantity'] * 80 / basis - 1) * 100)
    assert row['performance_basis'] == 'Mixed EUR cost + USD cost at valuation FX, not historical EUR return'
    with pytest.raises(ValueError, match='EUR acquisition basis'):
        dashboard.calculate_tax_simulation([ant])


def test_users_ownership_contributions_unchanged():
    old = ast.parse(subprocess.check_output(['git', 'show', 'HEAD:config.py'], text=True))
    new = ast.parse(Path('config.py').read_text())
    def users(tree):
        return ast.dump(next(n.value for n in tree.body if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'USERS' for t in n.targets)))
    assert users(old) == users(new)
    for name in ('ownership.py', 'user_data.json'):
        assert Path(name).read_bytes() == subprocess.check_output(['git', 'show', f'HEAD:{name}'])


def test_history_uses_archived_composition_not_checkpoint_quantities(monkeypatch):
    assert hasattr(config, 'HISTORICAL_STOCKS')
    monkeypatch.setattr(dashboard, 'fetch_stock_history_eur', lambda *a, **k: pd.DataFrame())
    view = dashboard.PortfolioDashboard(PriceFetcher())
    expected = sum(s['quantity'] * s.get('historical_price', s['price']) for s in config.HISTORICAL_STOCKS if s.get('history_policy') != 'exclude_unknown_execution_date')
    value, _ = view._get_single_date_data(datetime(2026, 1, 2), {'username': 'user'})
    assert value == pytest.approx(expected)
    assert value != pytest.approx(471220.90)
    assert view._get_user_historical_portfolio_peak(config.STOCKS, {'username': 'user'}) is None
    assert 'not transaction-accurate' in config.HISTORY_SCOPE_NOTE
    monkeypatch.setattr(report_generator, 'fetch_stock_history_eur', lambda *a, **k: pd.DataFrame())
    generator = report_generator.AnnualReportGenerator(PriceFetcher())
    monkeypatch.setattr(generator, '_build_monthly_returns', lambda *a: pd.DataFrame())
    context = generator._build_report_context({'username': 'user'}, config.STOCKS, 2025)
    assert context['user_series'].eq(expected).all()
    assert context['history_scope_note'] == config.HISTORY_SCOPE_NOTE


def load_trade_script():
    path = Path('/home/chris/.hermes/scripts/semiconductor_trade_pnl_20261106.py')
    local_state = Path.home() / '.local/share/semiconductor-trade-pnl/additional-trades.json'
    if not path.exists() or not local_state.exists():
        pytest.skip('Host integration: local trade reporter/state not installed; checkpoint unit tests remain portable')
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('stocktake_trade_pnl', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_actual_trade_loader_uses_full_canonical_basket_without_duplicates():
    module = load_trade_script()
    assert hasattr(module, 'load_positions')
    positions = module.load_positions()
    assert {s['symbol'] for s in positions} == {'SSUN.F', 'MU', 'NVDA', 'ANT', 'SKHY'}
    assert len(positions) == 5
    ant = next(s for s in positions if s['symbol'] == 'ANT')
    assert ant['quantity'] == 154.0267791
    basis, label = module.reporting_basis(ant, 1.25)
    assert basis == pytest.approx(6034.56 + 7825.86 / 1.25)
    assert label == 'mixed_actual_eur_and_usd_cost_at_current_fx'
    skhy = next(s for s in positions if s['symbol'] == 'SKHY')
    assert module.reporting_basis(skhy, 1.25) == (2999.93 / 1.25, 'usd_cost_at_current_fx')
    additional = json.loads(Path('/home/chris/.local/share/semiconductor-trade-pnl/additional-trades.json').read_text())
    assert additional['positions'] == []
