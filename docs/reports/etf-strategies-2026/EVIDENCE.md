# Evidence: expanded ETF research

Date: 2026-11-03. Capital THB10m per account, monthly net profit target THB250k, drawdown limits THB1m and 10%. **No configuration meets the full 2026 target at both cost levels.** This is previously seen historical research, with no withdrawals, forward paper or live orders.

## Data and the preserved preflight failure

- Nineteen ETFs, 1,464 aligned XNYS sessions from 2021-01-04 through 2026-10-30. Six prior ETF series remain byte-equivalent as parsed records; thirteen additional funds have raw source SHA256 and timestamped provenance.
- Dataset SHA256: `cdcc422a8d6d76dd071e478421f0e4cb5bdd451b04fa21881f74961b7b431f89`. See [input-manifest.json](input-manifest.json). Full market cache is outside Git.
- The first preflight stopped before any strategy evaluation: inherited TLT 2021-07-02 and DBC 2021-03-08 adjusted OHLC boundaries differ by roughly 1e-16 relative due to floating-point arithmetic. Original prices were retained. Validation now tolerates 1e-12 relative roundoff and records affected rows; materially invalid bars still fail.
- [Original freeze/source/error](preflight-attempt-1/failure.json) are retained. Research was refrozen and additional sources fetched again before performance evaluation. Strategy parameters and universe did not change.

## Temporal selection and measured outcomes

- Eight methods × three exposure caps × two transaction cost levels = 48 accounts per period. Development is **continuous 2022–2025**, one initial deposit, persistent HWM and risk state, 48 monthly realizations. The 2026 diagnostic starts new accounts on the same capital basis; it is not a five-year continuous return claim.
- [Selection](selection.json) was written before evaluating 2026. Exactly one configuration passed both development cost/risk/profit filters: `multi-126-2-50`. It subsequently lost THB216,330.12 in January–October 2026, with THB1,018,649.71 adverse DD and a hard halt. Double-cost P&L is THB−189,909.85 with THB1,001,728.78 DD. Different costs can change risk exits and therefore the path.
- `sector-63-3-99` has the highest 2026 base-cost profit in the tested list and passes that period's DD checks at both costs: THB1,204,585.96 net, THB120,458.60/month, three target months; double-cost average THB94,791.81. However, its development accounts lost THB1,249,053.29 / THB1,266,437.34 and failed risk checks. It is explicitly retrospective and does not replace the frozen selection.
- All 24 configurations and both cost levels are retained in [report.json](report.json); all development results are in [development.json](development.json). Nothing is omitted for poor performance.

## Independent checks and retained artifacts

- All **96 accounts** passed the independent ledger replay and separately implemented signal reconstruction: **19,912 events, 232,704 equity marks, 6,681 sizing decisions, 58,176 signal days**. See per-case `checks` and [audit-summary.json](audit-summary.json).
- Cash, units, execution prices, fees, slippage, realized monthly profit, risk transitions, exposure caps and gap snapshots reconcile. The signal auditor independently rebuilds momentum ranks, trend exits, missing slots, covariance-based volatility sizing and past-data timestamps.
- Both cost levels use identical signal plans, while execution/risk paths may differ. The audit does not establish future performance or market-data correctness beyond the recorded checks.
- Full ledgers for the frozen candidate, SPY99 and JEPI99 are in [selected-ledgers.json.gz](selected-ledgers.json.gz). Other ledgers can be reproduced from frozen code/cache and checked against their recorded hashes.
- The retrospective sector case was exported after evaluation for monthly holdings and review; both rerun ledger hashes match the original evaluation exactly. See [retrospective-export.json](retrospective-export.json). No policy or selection was changed during this export.

## Tests and rendering

- `.venv/bin/python tests/test_system.py`: **222 tests passed**, including eight ETF tests covering policy bounds, defensive momentum hurdle, deterministic ties/missing slots, future-price invariance, daily trend exit, all exposure/cost caps with independent accounting, development-period selection, and data rejection/adjustment/roundoff behavior. Synthetic data are confined to unit tests.
- `.venv/bin/python scripts/validate_etf_research.py`: retained candidate and benchmark accounts replayed successfully from the hash-checked cache.
- Report browser checks **passed at 320/768/1440px**: both actual charts loaded, all expected result rows present, development table expands, no page overflow/JavaScript errors, and all local links resolve. Charts and desktop/mobile screenshots were visually inspected. See [browser-validation.json](browser-validation.json). CI runs this check without downloading market data or loading an LLM.

## Interpretation limits

Fee and slippage are assumptions, not observed broker fills. FX is fixed at 35; opex THB5,000/month. Adjusted total return already reflects fund expenses and distribution reinvestment; no second dividend/expense-ratio addition. These are not actual share/distribution cash accounts. No tax, actual FX, measured liquidity/market impact, default, downtime or settlement model.

SPY and JEPI benchmarks share the research risk controller and monthly realization, so they are not unrestricted buy-and-hold returns. The current chosen fund universe does not represent every discontinued historical ETF. A 2026 winner chosen after seeing the data is not unseen validation. Snapshot gap stress can exceed the stop budget and is not a probability forecast.
