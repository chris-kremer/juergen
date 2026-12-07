"""Annika's corrected EUR50 purchase of Christian's units, dated 2026-12-01."""
from decimal import Decimal

import pytest
from config import ASSET_RECONCILIATION, USERS
from ownership import OWNERSHIP_EVENTS, get_total_units, get_unit_balances, get_unit_price


def test_december_transfer_moves_existing_units_only():
    before = get_unit_balances(as_of='2026-11-30')
    after = get_unit_balances(as_of='2026-12-01')
    transferred = Decimal('52.240523')
    assert after['annika'] == before['annika'] + transferred
    assert after['christian'] == before['christian'] - transferred
    for owner in ('foehr', 'kremer', 'juergen'):
        assert after[owner] == before[owner]
    assert sum(after.values()) == sum(before.values()) == Decimal('492336.53')
    assert get_total_units() == Decimal('492336.53')


def test_december_transfer_uses_recorded_december_first_stocktake_not_current_quotes():
    events = [e for e in OWNERSHIP_EVENTS if e['date'] == '2026-12-01']
    assert len(events) == 1
    event = events[0]
    assert event['type'] == 'transfer'
    assert event['from_owner'] == 'christian'
    assert event['to_owner'] == 'annika'
    assert event['cash_reference_eur'] == Decimal('50.00')
    recorded_nav = Decimal(str(ASSET_RECONCILIATION['total_assets_eur']))
    assert recorded_nav == Decimal('471220.90')
    assert event['unit_price_eur'] == get_unit_price(recorded_nav, as_of='2026-12-01')
    assert event['units'] * event['unit_price_eur'] == pytest.approx(Decimal('50'), abs=Decimal('0.000001'))
    assert 'asynchronous' in event['note'].lower()


def test_december_payment_audit_entries_net_zero_without_new_cash():
    owners = {u['username']: u for u in USERS}
    for owner, amount, description in [('annika', 50, 'Share transfer from Christian'),
                                       ('christian', -50, 'Share transfer to Annika')]:
        rows = [p for p in owners[owner]['payments'] if p['date'] == '2026-12-01']
        assert rows == [{'amount': amount, 'date': '2026-12-01', 'type': description}]
