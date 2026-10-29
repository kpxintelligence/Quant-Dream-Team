#!/usr/bin/env python3
"""Cross-venue TWAP using the same reconciled execution path as Yield."""

from delta_neutral_executor import VT_HOME, log_event
from quant_core.crypto import execute_pair


def execute_cross_exchange_arb_twap(
    long_exchange_id,
    short_exchange_id,
    symbol_perp,
    total_notional_usdt=1000.0,
    slices=5,
    interval_sec=5,
    dry_run=True,
    max_notional_cap_usdt=5000.0,
    action="open",
    request_id=None,
):
    payload = {key: value for key, value in locals().items() if key != "request_id"}
    result = execute_pair(payload, "cross", request_id, root=VT_HOME)
    log_event(
        {
            "status": result["status"].upper(),
            "job_id": result["job_id"],
            "message": result.get("message", ""),
        }
    )
    return result
