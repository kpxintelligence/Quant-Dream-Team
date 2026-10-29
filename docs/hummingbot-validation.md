# Hummingbot validation — 30 October 2026

This is an engineering smoke-test record, not a profitability study or certification for live trading. No exchange credentials, funded wallet, live order or blockchain transaction was used.

## Automated checks

| Check | Result | Scope |
| --- | --- | --- |
| `python tests/test_system.py` | 78 tests passed | Isolated state, API/auth contracts, execution/accounting regressions, Live gate, request deduplication, unknown-operation holds, quote expiry/cost, heartbeat expiry and clock skew |
| `python tests/test_dashboard_browser.py` | 20 checks passed | Eight views, 40 viewport/view combinations, chart fallback, authentication, existing core workflows; intercepted API fixtures |
| `python tests/test_hummingbot_browser.py` | 5 checks passed | Live lock survives refresh; ambiguous create preserves ID; secret inputs cleared; upstream text escaped; quote never executes a swap; narrow layouts |
| `tests/smoke_hummingbot.py` inside pinned client image | 4 tests passed | Native Hummingbot/Pydantic contracts with synthetic connectors; equal arbitrage leg sizes, pending-leg barrier, fees/no-edge rejection, failed-leg stop, live connector rejection |
| Shell/JavaScript/Python checks | Passed | `bash -n`, `node --check`, `compileall`, `git diff --check` |

The native-image contract test runs with Docker `--network none` and never starts the trading application. Reproduce it from the repository root:

```bash
python3 - <<'PY'
import json
from pathlib import Path
import subprocess
root = Path.cwd()
image = json.loads((root / 'deploy/hummingbot/images.json').read_text())['client']
subprocess.run([
    'docker', 'run', '--rm', '--network', 'none', '--entrypoint', 'python',
    '-v', f'{root}/deploy/hummingbot/scripts:/home/hummingbot/scripts:ro',
    '-v', f'{root}/tests/smoke_hummingbot.py:/tmp/qdt-smoke.py:ro',
    image, '/tmp/qdt-smoke.py',
], check=True)
PY
```

## Actual local runtime observations

- Host: macOS ARM64, Docker Desktop; Docker 29.9.2 / Compose 5.6.1. Dashboard Python 3.14 locally; CI dependency target remains Python 3.12.
- Installer ran with the image digests committed in `deploy/hummingbot/images.json`. API, PostgreSQL and MQTT became ready. API published only on `127.0.0.1:8090`; database and MQTT have no published host ports.
- Gateway started with TLS/mTLS, exposed on loopback port 15888, and returned its networks/connectors.
- A real Jupiter SOL-USDC BUY quote was retrieved without a wallet. The authenticated Dashboard rendered it, and its Live execution button stayed disabled. A quote is not a transaction or fill.
- A Binance spot Paper market maker initialized public order books, placed/cancelled simulated limit orders and published marked-to-market Paper equity.
- A Binance/KuCoin Paper arbitrage strategy initialized both public order books and published combined Paper equity. No profitable live arbitrage or completed live trade is claimed. The paired-entry branch was separately tested with synthetic profitable books in the native-image test.
- At **2026-10-29 17:24:11 UTC** (30 October 00:24:11 Bangkok), both final smoke-test bots reported `running`. The task's Dashboard process was deliberately terminated.
- At **17:24:52 UTC**, both bot logs recorded a guard stop with `lease age=45.30s`, followed by `Hummingbot stopped`. QDT subsequently reported both as `stopped` and `guard_fresh=false`.
- Dashboard was restarted. The stopped bots did not auto-resume. They were archived through the API; final managed-bot count was zero and `live_enabled` remained false.
- Desktop and mobile views were rendered and visually inspected; no browser JavaScript errors were observed. Screenshots are snapshots from the local Paper/quote test, not current account statements.

During testing, upstream cached performance was found to keep a stopped headless bot looking active. QDT now requires fresh strategy lifecycle timestamps and reports stale/absent evidence as `unknown`. The stock arbitrage rate loader also could not import paper aliases; QDT's Paper arbitrage reads the two native paper connectors directly. Short health-request delays and Docker bind-file read gaps cannot extend a lease: only a successful fresh health check renews permission, and a cached lease still expires at its original deadline.

## Limits of this evidence

This was a short smoke test, not a multi-day soak test. It does not establish strategy returns, remote-VPS availability, successful live cancellation during exchange outages, partial-fill hedging across real venues, real broker credentials, chain settlement/reorg handling, LP operation, consolidated daily loss limits, or backup/restore readiness.

Live remains locked. The app exposes read/configuration paths for CEX and DeFi, but full live/LP operations need separate UAT and explicit authorization. See [capital preservation](capital-preservation.md) for the remaining requirements and [installation](hummingbot.md) for operation details.
