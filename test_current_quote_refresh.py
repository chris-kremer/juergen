"""Current quotes must not inherit the historical-data cache lifetime."""
import ast
from pathlib import Path
from unittest.mock import MagicMock

import pandas as pd
import pytest
import price_fetcher


def test_dashboard_current_fetch_bypasses_hourly_history_cache():
    # Exercise the actual nested loader without login/persistence/network side effects.
    tree = ast.parse(Path('app.py').read_text())
    loader = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'fetch_prices')
    loader.decorator_list = []
    fetcher = MagicMock()
    stocks = [{'symbol': 'TEST'}]
    namespace = {'get_prefetched_stock_prices': lambda: None,
                 'price_fetcher': fetcher, 'STOCKS': stocks}
    exec(compile(ast.Module(body=[loader], type_ignores=[]), 'app.py', 'exec'), namespace)
    namespace['fetch_prices']('en')
    fetcher.fetch_stock_prices.assert_called_once_with(stocks, 'en', use_cached_history=False)


@pytest.mark.parametrize('use_cache, expected', [(True, 72.0), (False, 50.0)])
def test_quote_and_fx_obey_same_cache_policy(monkeypatch, use_cache, expected):
    index = pd.DatetimeIndex(['2026-12-01'])
    cached_calls, fresh_calls = [], []
    def cached(symbol, **kwargs):
        cached_calls.append(symbol)
        return pd.DataFrame({'Close': [1.25 if symbol == 'EURUSD=X' else 90.0]}, index=index)
    def fresh(symbol, **kwargs):
        fresh_calls.append(symbol)
        return pd.DataFrame({'Close': [2.0 if symbol == 'EURUSD=X' else 100.0]}, index=index)
    monkeypatch.setattr(price_fetcher, 'fetch_yfinance_history', cached)
    monkeypatch.setattr(price_fetcher, '_fetch_yfinance_history_uncached', fresh)
    history = price_fetcher.fetch_stock_history_eur({'symbol': 'TEST', 'quote_currency': 'USD'}, period='5d', use_cache=use_cache)
    assert history.Close.iloc[-1] == pytest.approx(expected)
    assert (cached_calls if use_cache else fresh_calls) == ['TEST', 'EURUSD=X']
    assert not (fresh_calls if use_cache else cached_calls)
