from contextlib import nullcontext
from unittest.mock import MagicMock

import pytest
import config
import portfolio_dashboard as dashboard
from translations import format_currency, format_currency_change


@pytest.mark.parametrize('lang', ['en', 'de'])
def test_all_users_overview_uses_payment_totals_for_returns_and_summary(monkeypatch, lang):
    ui = MagicMock()
    ui.columns.return_value = [nullcontext(), nullcontext(), nullcontext()]
    monkeypatch.setattr(dashboard, 'st', ui)
    fetcher = MagicMock()
    fetcher.get_portfolio_value.return_value = 471220.90
    view = dashboard.PortfolioDashboard(fetcher)

    view.show_all_users_overview(config.STOCKS, lang)

    frame = ui.dataframe.call_args.args[0].data
    assert 'Total Pay-ins' in frame.columns
    assert 'Initial Investment' not in frame.columns
    expected_total = 0
    for owner in config.USERS:
        if owner['username'] == 'user':
            continue
        # Payments already contain the initial contribution and signed transfers.
        basis = sum(p['amount'] for p in owner['payments']) if 'payments' in owner else owner['initial_investment']
        expected_total += basis
        name = dashboard.format_user_display_name(owner['username'])
        row = frame.loc[frame['User'] == name].iloc[0]
        value = dashboard.get_user_portfolio_value(owner['username'], 471220.90)
        assert row['Total Pay-ins'] == format_currency(basis, lang)
        assert row['Total Return'] == format_currency_change(value - basis, lang)
        assert row['Return %'] == f'{100 * (value - basis) / basis:+.1f}%'
    metrics = {call.args[0]: call.args[1] for call in ui.metric.call_args_list}
    assert metrics['Total Invested'] == format_currency(expected_total, lang)


def test_overview_zero_payins_does_not_divide_or_reuse_initial_investment(monkeypatch):
    ui = MagicMock()
    ui.columns.return_value = [nullcontext(), nullcontext(), nullcontext()]
    monkeypatch.setattr(dashboard, 'st', ui)
    owner = {'username': 'juergen', 'initial_investment': 50000, 'payments': [{'amount': 0, 'date': '2026-01-01'}]}
    monkeypatch.setattr(config, 'USERS', [owner])
    fetcher = MagicMock()
    fetcher.get_portfolio_value.return_value = 100000
    dashboard.PortfolioDashboard(fetcher).show_all_users_overview([], 'en')
    row = ui.dataframe.call_args.args[0].data.iloc[0]
    assert row['Return %'] == '+0.0%'
    assert row['Total Pay-ins'] == format_currency(0, 'en')
