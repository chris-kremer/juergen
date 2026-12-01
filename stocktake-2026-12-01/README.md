# Authorized 1 December 2026 replacement checkpoint

The user completed a three-account stocktake, confirmed Revolut quantities/account attribution, supplied the Covestro payout receipt, and explicitly authorized applying all reconciled holdings, cash and purchase costs.

These JSON files are copies of the source reconciliation evidence. Their original `staged_only_not_applied` statuses describe the evidence-capture stage, not the current runtime: `config.py` now applies them through `stocktake.apply_stocktake`. They are replacement account checkpoints, not purchase instructions or additional cash flows.

- Source account 1: EUR 138,079.55 including cash.
- Source account 2: EUR 317,236.63 including cash.
- Revolut investment: EUR 15,904.72 including cash.
- Total source checkpoint: **EUR 471,220.90**, of which actual cash is **EUR 30,977.90** and 669 XEON units are **EUR 100,990.90**.
- ANT: 60 comdirect plus 94.02677910 Revolut units; total **154.02677910**. Known comdirect acquisition cost is EUR 6,034.56; Revolut acquisition cost is USD 7,825.86. Complete historical EUR/tax basis remains unknown.
- SKHY: **26.57988951** Revolut units; USD 2,999.93 acquisition cost. No ISIN, receipt ratio, additional fees or execution dates are guessed.
- Gazprom: 400 legal ADR units retained with the broker's zero mark. This is not a new sale or a newly realized tax loss.
- Covestro: no current holding or receivable. Net EUR 5,756.50 credited, booking date 2026-11-17 and value date 2026-11-16; gross proceeds/tax/fees are unknown. The payout is already included in actual reported cash and is never added again.

All original owner percentages, contributions and unit-accounting rules remain unchanged. The earlier confirmed withdrawal and USD cash bridge are retained as historical evidence, not deducted from these current balances again.

Broker marks are asynchronous source snapshots, not same-instant/live quotes. Live quote refreshes may produce a different current value without changing the exact source checkpoint. Historical charts and annual reports retain the archived pre-stocktake composition/cash context; they are visibly labelled as not transaction-accurate NAV/returns. New checkpoint holdings are not backfilled across old periods, and historical-peak claims are suppressed across this discontinuity.

Verification: `uv run --with pytest --with-requirements requirements.txt pytest -q`. Host-only trade-report integration tests exercise the actual local reporter when installed and skip explicitly on other machines; checkpoint unit tests use these checked-in fixtures rather than private staging paths.
