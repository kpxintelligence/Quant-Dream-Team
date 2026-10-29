# Execution and accounting corrections

29 October 2026 · follows the findings in [the original review](project-review-2026-10-29.md).

The changes below replace the original execution paths. They were validated with isolated state, mocked brokers and a real Freqtrade 2026.9 model in an in-memory database. No live trades or VPS deployment were performed.

| Original finding | Implemented correction | Evidence |
| --- | --- | --- |
| Close quantity depended on current price | Read actual broker positions; match market precision and contract size | Price doubles after open: all 10 base units close; contract-size regression |
| Accepted order assumed filled | Record intent/client ID; poll terminal status, use actual net fills, cancel unresolved remainder or retain a hold | Partial first/second leg, lost response after fill, compensation rejection |
| Duplicate requests/crash could replay | Immutable SQLite jobs, deterministic IDs, process locks and durable account holds | Duplicate payload, conflicting payload, two workers, journal restart |
| Crash between result and unlock | Terminal result and account-hold release share one transaction | Restart can claim account immediately after committed completion |
| HALT killed mid-hedge / Alpha adjustment bypassed it | Cooperative no-new-exposure gate, finish current hedge, permit exits; shared entry/stake/adjustment gate | HALT between two legs, close during HALT, all Alpha entry callbacks |
| Sum of trade return ratios | USD/USDT realized P&L over explicit reference capital; negative open P&L reduces risk budget | Unequal stakes: +$10 and −$45 correctly produce −3.5% on $1,000 |
| Live/Paper and estimated interest combined | One selected ledger, no fixed Yield funding added; missing basis is null | API ledger separation and empty-data checks |
| Missing market data looked healthy | Require fresh timestamp/complete numbers; no positive Funding/VIX/trend defaults | Failed/stale quotes, repeated funding period and no-trade refresh |
| ETF bought full budget repeatedly | Holdings-based target delta; sells before buys; cash/order-status checks | Repeated rebalance is noop, rejection/pending/closed-market paths |
| Keys tied to engine role instead of venue | Per-exchange credential map, passphrase, independent Alpha config, preserved Alpaca endpoint | Multiple venue adapters and API credential tests |
| Missing observed portfolio/timeline | Recorded snapshots, mode/scope selection, freshness, pending/reconciliation view | Browser assertions and screenshots below |
| Unpinned installs and unsafe old system test | Versioned dependency locks, offline test runner, CI, preserve existing environment/MCP/service files | Clean Python 3.12 install and shell syntax checks |

## Recovery rules

A timeout never proves rejection. Unknown orders retain an account hold; another request cannot bypass it. Reconciliation retrieves recorded order IDs/client IDs and broker holdings without placing trades. Pending or missing orders keep the hold. Balanced known fills can release it, with the result marked partial and unsubmitted slices left untouched.

If an operator has flattened a broken crypto pair outside the engine, reconciliation can release it only after all recorded orders are terminal, both actual positions are zero and no pending market orders remain. It records the external adjustment as failed/flat, not as a successful hedge. Other unexplained differences remain blocked. Do not delete the journal to force a retry.

Queued jobs are dispatched once. A queued job whose worker never started can be explicitly cancelled through reconciliation. Credentials cannot be changed through the UI/wizard while queued/running/unresolved jobs exist. Resource identity is an API-key fingerprint; separate keys or outside bots sharing an account are not coordinated.

## Accounting scope

Daily report: Freqtrade closed-trade `close_profit_abs` for one UTC day and one mode. Fees/funding already present in that field are not added a second time. Yield funding receipts remain unavailable and excluded. Percentage denominator is the configured paper wallet or live `available_capital` for the active mode.

The risk gate includes all current open losses, including overnight losses, and excludes positive unrealized gains from spendable profit. Loss/target locks persist through restart until the next UTC day. This is a conservative risk budget, not a cash-flow-adjusted account return. Alpha equity is a strategy ledger marked with fresh quotes; Alpaca equity comes from its account API; crypto snapshots contain last-checked pair exposure only.

The stop conversion uses Freqtrade's [documented helper](https://www.freqtrade.io/en/stable/strategy-callbacks/#stoploss-relative-to-open-price) with direction and leverage. Broker support, liquidity and slippage still determine actual stop execution. Alpaca order confirmation follows its [order lifecycle](https://docs.alpaca.markets/us/docs/orders-at-alpaca); accepted/pending is not treated as filled.

## Verification

- 58 offline unit/API tests pass on Python 3.12 with `requirements/test.lock` installed in a fresh environment.
- 20 browser checks, including 35 responsive layouts, pass against local fixtures. TradingView is stubbed in these tests. A separate read-only browser check also rendered the public TradingView chart, visually reviewed on desktop and mobile.
- Real Freqtrade 2026.9 strategy import, in-memory Trade accounting, stop helper and HALT gates pass using `requirements/freqtrade.lock` in a separate environment.
- Ruff F/E9 checks, Python/JavaScript/shell syntax and `git diff --check` pass.
- Screenshots below are synthetic test fixtures, not account performance. Equity uses two recorded fixture points solely to test rendering.

![Equity and positions — desktop test fixture](images/execution-dashboard-desktop.png)

![Equity and positions — mobile test fixture](images/execution-dashboard-mobile.png)

Production broker Paper/UAT, each venue's authentication/order semantics, restart during real fills, margin mode and full Linux installation remain unverified. See the [current README](../README.md#known-limitations) for operational limits and installation steps.
