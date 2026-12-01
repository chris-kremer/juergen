"""2026-12-01 authorized stocktake: replacement checkpoint, never a trade replay."""
import copy
import json
from pathlib import Path

STOCKTAKE_DATE = '2026-12-01'
HISTORY_SCOPE_NOTE = (
    'Holdings and cash reconciled on 2026-12-01. Current values use refreshed market quotes and FX; '
    'broker marks are fallbacks only when market data is unavailable, not a fixed portfolio total. '
    'Historical charts/PDF retain the archived pre-stocktake composition and cash context; '
    'they are not transaction-accurate NAV or returns and do not backfill the new quantities. '
    'Unknown execution dates and historical EUR FX/basis remain unknown. '
    'Current values include all three accounts; legacy USD cash corrections, the prior withdrawal '
    'and Covestro payout are already absorbed in actual cash. Historical-peak claims are suppressed.'
)
DATA = Path(__file__).parent / 'stocktake-2026-12-01'


def evidence(name):
    return json.loads((DATA / f'{name}.json').read_text())


def apply_stocktake(accounts):
    """Replace membership and balances deterministically; preserve instrument quote metadata."""
    templates = {h['isin']: copy.deepcopy(h) for a in accounts for h in a['holdings']}
    templates.update({
        'US03703U1079': dict(isin='US03703U1079', symbol='ANT', name='Anthropic Class A', industry='Software', quote_currency='USD'),
        'US3682872078': dict(isin='US3682872078', symbol=None, wkn='903276', name='Gazprom ADR (broker zero mark)', industry='Oil & Gas', quote_currency='EUR', price_mode='broker_zero_mark'),
    })
    result = []
    for name in ('account-2', 'account-1'):
        snapshot = evidence(name)
        holdings = []
        for row in snapshot['holdings']:
            h = copy.deepcopy(templates[row['isin']])
            for stale in ('broker_value_eur', 'cost_basis_note', 'valuation_note', 'shared_adjustment_id', 'native_cash_adjustments'):
                h.pop(stale, None)
            h.update(row, snapshot_date=STOCKTAKE_DATE, valuation_note='Asynchronous broker EUR stocktake mark; not a live quote')
            holdings.append(h)
        result.append(dict(account_id=snapshot['matched_existing_account_id'], cash_balance_eur=snapshot['cash_balance_eur'], snapshot_date=STOCKTAKE_DATE, holdings=holdings))
    rev = evidence('revolut-investment')
    holdings = []
    from shared_portfolio_adjustments import SHARED_USD_LOTS
    for row in rev['positions']:
        h = dict(isin='US03703U1079' if row['symbol'] == 'ANT' else None, wkn=None,
                 name='Anthropic Class A' if row['symbol'] == 'ANT' else 'SK hynix',
                 industry='Software' if row['symbol'] == 'ANT' else 'Semiconductors',
                 quote_currency='USD', acquisition_date=None, fees_usd=None,
                 snapshot_date=STOCKTAKE_DATE,
                 lots=copy.deepcopy([lot for lot in SHARED_USD_LOTS if lot['symbol'] == row['symbol']]),
                 valuation_note='User-reported broker EUR stocktake mark; historical EUR basis unknown')
        h.update(row)
        holdings.append(h)
    result.append(dict(account_id='revolut-investment', account_label=rev['account_label'], cash_balance_eur=rev['cash_balance_eur'], snapshot_date=STOCKTAKE_DATE, holdings=holdings))
    return result


def covestro_event():
    payout = evidence('covestro-payout')
    return dict(isin=payout['isin'], account_id=payout['matched_existing_account_id'], side='payout',
                quantity=100, booking_date=payout['booking_date'], value_date=payout['value_date'],
                net_cash_proceeds_eur=payout['net_cash_credit_eur'], gross_proceeds_eur=None,
                taxes_eur=None, fees_eur=None, execution_time=None, cash_already_in_checkpoint=True,
                source_note=payout['event_description'])
