# Evidence: Vibe-Trading + Kronos research

Recorded on 2026-11-03. This is a previously seen January–October 2026 diagnostic, not unseen/forward paper or live trading. The monthly profit target is **not met**. Runtime completion does not certify investment suitability or every sentence of an agent's narrative.

## Real upstream runtime

- Vibe-Trading revision `2ac20879389f0e0104b59ad2f2076db75cd41fb2`, package version `0.1.18`; source hashes checked before execution. See [runtime-validation.json](runtime-validation.json) and [source lock](../../../vendor/vibe-trading.lock.json).
- The documented `uv pip install --python .venv-vibe/bin/python -r requirements/vibe.lock` command also completed from the pinned Git URL. All six installed runtime source hashes still match; see [installation-validation.json](installation-validation.json).
- Run `swarm-20261103-043736-2843ec83`: all five tasks completed in 105.624 seconds, 11 iterations. The framework reported 14,943 input and 1,472 output tokens. These counts are runtime reports, not an independent billing audit.
- Actual upstream SwarmRuntime, worker, ChatLLM, Ollama provider and MCP tools were called. No LLM response mocks or handcrafted replacement proposal were used in this run.
- All five roles used the same local `qwen2.5:7b`, digest `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`, one worker at a time. No cloud inference call or broker tool was configured.
- Six successful MCP calls: four evidence sections, one policy submission, one backtest. [Tool traces](tool-trace.jsonl), [route](route.json), [raw runtime events](swarm/swarm-20261103-043736-2843ec83/events.jsonl), [run state](swarm/swarm-20261103-043736-2843ec83/run.json).
- The run reused 245 recorded real Kronos-small forecasts from the prior study. It did not rerun/fine-tune Kronos or test Vibe's Web UI, Electron, Shadow Account, every market engine or Hummingbot integration.

## Freeze and accounting

- [Source/evidence/data/model freeze](frozen.json): `2026-11-03T04:37:35.155023+00:00`.
- [Proposal](proposal.json): `2026-11-03T04:38:19.369968+00:00`, before the backtest. Forecast >1%, SMA60, ten-session switch interval, zero switch margin; fixed 50% cap. No second proposal or post-result parameter change.
- The old baseline was rerun at both cost levels; all metrics and monthly values exactly matched the prior Kronos report.
- The independent prior ledger auditor replayed four accounts: **546 events / 3,344 marks / 395 sizing decisions / ten months per account**. Cash, positions, prices, fills, fees, slippage, monthly realization, risk state, exposure caps and snapshot gap stress reconcile. Both proposal cost levels use identical signal plans. See [validation.json](validation.json).
- The independent auditor checks ledger arithmetic and risk/sizing records; it is not a separate reimplementation of the proposal's signal-selection logic. Causality, switch/exit semantics and policy bounds are covered by the new unit tests.
- The 10% instantaneous ETF shock scenario can exceed the one-million-baht budget despite passing the observed historical drawdown gate. This is snapshot stress, not an estimated probability or full-path crisis replay.

## Tests

- `.venv/bin/python tests/test_system.py`: **214 tests passed**, including seven new Vibe tests for bounded proposals, switching/exit behavior, past-only signals, synthetic accounting and rejected future forecasts, write-once submission, and child-environment isolation. Synthetic fixtures are confined to tests and are not market evidence.
- Browser checks passed at **320, 768 and 1440 pixels**: actual chart loaded, no page overflow or JavaScript errors, four comparison rows, ten monthly rows, four cost/gap rows and five agent rows; all local evidence links resolve. See [browser-validation.json](browser-validation.json). The chart and desktop/mobile screenshots were visually inspected.
- The optional actual local runtime is not started by CI. CI runs the offline tests and report browser checks without model weights, market cache or broker credentials.

## Narrative quality and missing evidence

The Catalyst abstained because no point-in-time news archive was available. Macro price proxies are an end-2025 snapshot, not contemporaneous GDP/CPI releases. Agent text includes stale/current wording, incomplete holding-rule wording, one omitted diagnostic/live caveat and a one-satang rounding discrepancy; [narrative-review.json](narrative-review.json) identifies them against preserved raw summaries. Primary report numbers are generated from the ledger rather than copied from the LLM response.

Costs use assumed fee/slippage, fixed FX 35 and THB5,000 monthly opex. No tax, actual FX, measured order-book impact, default, downtime, settlement or withdrawals. Earlier 2026 outcomes were supplied as research evidence, and model pretraining contamination cannot be excluded. No future profit or capital-protection claim is made.

## Reproduction boundary

See the [installation and operation guide](../../vibe-kronos-integration.md). Full ledger replay requires the existing market cache whose manifest/hash matches the prior Kronos study. The cache and model weights are outside Git. Runtime SQLite and lock files are excluded; recorded messages, proposal, ledger and traces are retained. The checked-in report can be viewed without an LLM or cache.
