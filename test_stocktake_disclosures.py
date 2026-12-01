from contextlib import nullcontext
import json
from pathlib import Path
from unittest.mock import MagicMock
import config
import portfolio_dashboard as dashboard
from price_fetcher import PriceFetcher


def test_pending_cash_correction_is_explicitly_retired():
    pending = json.loads(Path('pending-trades/shared-ant-skhy-reconciliation.json').read_text())
    assert pending['status'] == 'absorbed_into_2026-12-01_stocktake'
    assert pending['cash_adjustment_usd'] == 0
    assert pending['historical_cash_adjustment_usd'] == -10825.79
    assert pending['account_id'] == 'revolut-investment'


def test_current_mixed_ant_caption_does_not_call_whole_holding_usd_basis(monkeypatch):
    ui = MagicMock()
    ui.columns.return_value = [nullcontext(), nullcontext()]
    ui.radio.return_value = 'since_purchase'
    ui.checkbox.return_value = True
    monkeypatch.setattr(dashboard, 'st', ui)
    view = dashboard.PortfolioDashboard(PriceFetcher())
    monkeypatch.setattr(view, '_plotly_chart', lambda *a, **k: None)
    view.show_portfolio_heatmap(config.STOCKS, {'username': 'user'}, 'en')
    captions = [call.args[0] for call in ui.caption.call_args_list]
    assert any('ANT combines actual EUR cost with USD cost at valuation FX' in c for c in captions)


def test_stocktake_notice_is_contextual_not_a_main_dashboard_banner(monkeypatch):
    ui = MagicMock()
    ui.session_state = {}
    monkeypatch.setattr(dashboard, 'st', ui)
    fetcher = MagicMock()
    fetcher.get_portfolio_value.return_value = 471220.90
    fetcher.get_user_daily_change_value.return_value = 0
    view = dashboard.PortfolioDashboard(fetcher)
    monkeypatch.setattr(view, '_calculate_tranche_returns', lambda *a: (100, 0, 0))
    monkeypatch.setattr(view, '_show_metric_grid', lambda *a: None)
    calls = []
    ui.info.side_effect = lambda text: calls.append(text)
    ui.caption.side_effect = lambda text: calls.append(text)
    for name in ('show_portfolio_heatmap', 'show_investment_tranches', 'show_all_users_overview',
                 'show_admin_aum_chart', 'show_tax_overview', 'show_login_statistics',
                 'show_historical_performance_chart', 'show_individual_stock_performance_chart',
                 'show_returns_chart', 'show_portfolio_breakdown', 'show_holdings_table'):
        monkeypatch.setattr(view, name, lambda *a, _name=name, **kw: calls.append(_name))
    view.show_dashboard({'username': 'user'}, config.STOCKS, [])
    assert config.HISTORY_SCOPE_NOTE not in calls
    note = next(c for c in calls if 'Historical charts use pre-reconciliation holdings' in c)
    assert len(note) < 180
    assert calls.index('show_portfolio_heatmap') < calls.index(note)
    assert calls.index(note) < calls.index('show_historical_performance_chart')
