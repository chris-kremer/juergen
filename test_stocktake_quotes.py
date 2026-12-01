"""Current cash stays actual; mark provenance and mixed-basis FX stay explicit."""
import copy
from datetime import datetime, timezone
import json
from pathlib import Path
from unittest.mock import MagicMock
import pandas as pd
import pytest
import config
import price_fetcher
from price_fetcher import PriceFetcher
from test_stocktake import load_trade_script


@pytest.mark.parametrize('rate', [1.1, 1.25])
@pytest.mark.parametrize('missing', [False, True])
def test_current_cash_and_broker_fallback_are_not_legacy_corrections(monkeypatch, rate, missing):
    stocks = [copy.deepcopy(s) for s in config.STOCKS if s['symbol'] in ('ANT', 'SKHY', 'CASH')]
    idx = pd.DatetimeIndex(['2026-12-01'])
    monkeypatch.setattr(price_fetcher, 'fetch_yfinance_history', lambda symbol, **kw: pd.DataFrame({'Close': [rate if symbol == 'EURUSD=X' else 100]}, index=idx))
    monkeypatch.setattr(price_fetcher, 'fetch_stock_history_eur', lambda *a, **k: pd.DataFrame() if missing else pd.DataFrame({'Close': [100/rate]}, index=idx))
    result, failed = PriceFetcher().fetch_stock_prices(stocks, show_progress=False)
    cash = next(s for s in result if s['symbol'] == 'CASH')
    assert PriceFetcher().get_stock_value(cash) == pytest.approx(30977.90)
    assert not cash.get('native_cash_adjustments')
    for position in result:
        if position['symbol'] == 'CASH':
            continue
        assert position['valuation_fx_rate'] == pytest.approx(1/rate)
        assert position['fx_source'] == 'market_history'
        if missing:
            assert PriceFetcher().get_stock_value(position) == pytest.approx(position['value_eur'])
            assert position['price_source'] == 'broker_snapshot'
        else:
            assert position['price_source'] == 'live'
    assert set(failed) == ({'ANT', 'SKHY'} if missing else set())


def test_real_calculate_combines_mixed_basis_and_saves_labels_without_real_state_write(monkeypatch, tmp_path):
    module = load_trade_script()
    now = datetime(2026, 12, 1, 16, tzinfo=timezone.utc)
    def get(url, **kwargs):
        symbol = url.rsplit('/', 1)[-1]
        meta = {'symbol': symbol, 'currency': 'EUR' if symbol == 'SSUN.F' else 'USD',
                'regularMarketPrice': 1.25 if symbol == 'EURUSD=X' else 100,
                'regularMarketTime': now.timestamp()}
        response = MagicMock()
        response.json.return_value = {'chart': {'result': [{'meta': meta}]}}
        return response
    positions = module.load_positions()  # actual canonical + supplemental loader
    monkeypatch.setattr(module.requests, 'get', get)
    monkeypatch.setattr(module, 'fresh_regular', lambda meta, now: meta)
    monkeypatch.setattr(module.Path, 'home', lambda: tmp_path)
    module.calculate(now=now, positions=positions)
    saved = json.loads((tmp_path / '.local/share/semiconductor-trade-pnl/latest.json').read_text())
    ant = next(s for s in saved['positions'] if s['symbol'] == 'ANT')
    assert ant['basis_eur'] == pytest.approx(6034.56 + 7825.86/1.25)
    assert ant['basis_convention'] == 'mixed_actual_eur_and_usd_cost_at_current_fx'
    assert saved['pnl_eur'] == pytest.approx(sum(p['pnl_eur'] for p in saved['positions']))
    assert 'not historical EUR' in saved['basis_note']


def test_stocktake_notice_distinguishes_live_values_from_broker_fallbacks():
    note = config.HISTORY_SCOPE_NOTE
    assert 'Current values use refreshed market quotes and FX' in note
    assert 'broker marks are fallbacks' in note
    assert 'not live same-instant prices' not in note


def test_reconciled_portfolio_value_moves_with_market_quotes(monkeypatch):
    stocks = copy.deepcopy(config.STOCKS)
    original = copy.deepcopy(stocks)
    level = [100.0]
    idx = pd.DatetimeIndex(['2026-12-01'])
    monkeypatch.setattr(price_fetcher, 'fetch_yfinance_history',
                        lambda *a, **k: pd.DataFrame({'Close': [1.1]}, index=idx))
    monkeypatch.setattr(price_fetcher, 'fetch_stock_history_eur',
                        lambda *a, **k: pd.DataFrame({'Close': [level[0]]}, index=idx))
    fetcher = PriceFetcher()
    first, failed = fetcher.fetch_stock_prices(stocks, show_progress=False)
    assert not failed
    level[0] = 101.0
    second, failed = fetcher.fetch_stock_prices(stocks, show_progress=False)
    assert not failed
    live_positions = [s for s in second if s.get('price_source') == 'live']
    expected = [s for s in stocks if s['symbol'] != 'CASH' and s.get('price_mode') != 'broker_zero_mark']
    assert len(live_positions) == len(expected) > 0
    delta = sum(fetcher.get_stock_value(s) for s in second) - sum(fetcher.get_stock_value(s) for s in first)
    assert delta == pytest.approx(sum(s['quantity'] for s in expected))
    assert stocks == original  # quantities, cash and basis never change on refresh
    assert fetcher.get_stock_value(next(s for s in second if s['symbol'] == 'CASH')) == pytest.approx(30977.90)
    assert next(s for s in second if s.get('price_mode') == 'broker_zero_mark')['current_price'] == 0


def test_real_report_rejects_stale_quotes(monkeypatch, tmp_path):
    module = load_trade_script()
    now = datetime(2026, 12, 1, 16, tzinfo=timezone.utc)
    def get(url, **kwargs):
        symbol = url.rsplit('/', 1)[-1]
        response = MagicMock()
        response.json.return_value = {'chart': {'result': [{'meta': {
            'symbol': symbol, 'currency': 'USD', 'regularMarketPrice': 100,
            'regularMarketTime': now.timestamp() - 10*86400}}]}}
        return response
    monkeypatch.setattr(module.requests, 'get', get)
    monkeypatch.setattr(module.Path, 'home', lambda: tmp_path)
    position = next(s for s in config.STOCKS if s['symbol'] == 'ANT')
    with pytest.raises(ValueError, match='stale quote'):
        module.calculate(now=now, positions=[position])
    assert not (tmp_path / '.local/share/semiconductor-trade-pnl/latest.json').exists()
