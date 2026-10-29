#!/usr/bin/env python3
"""Funding monitor. Unknown/stale data cannot reset the loss streak or trade."""

import argparse
from hashlib import sha256
import json
import time

import ccxt
from delta_neutral_executor import (
    ALLOWED_EXCHANGES,
    VT_HOME,
    execute_twap_delta_neutral,
    send_mobile_alert,
)
from quant_core.state import (
    SafetyError,
    atomic_json,
    file_lock,
    number,
    read_json,
    utc_now,
)

SIGNALS_DIR = VT_HOME / "signals"
GUARD_STATE_FILE = SIGNALS_DIR / "yield_guard_state.json"
YIELD_TARGET_FILE = SIGNALS_DIR / "yield_vault_target.json"


def funding_quote(exchange_id, symbol):
    if exchange_id not in ALLOWED_EXCHANGES:
        raise SafetyError("Unsupported exchange")
    client = getattr(ccxt, exchange_id)(
        {"enableRateLimit": True, "options": {"defaultType": "swap"}}
    )
    quote = client.fetch_funding_rate(symbol)
    rate = number(quote.get("fundingRate")) * 100
    stamp = number(quote.get("timestamp"), minimum=1)
    if not -10 <= time.time() - stamp / 1000 <= 1800:
        raise SafetyError("Stale funding quote")
    funding_time = number(quote.get("fundingTimestamp"), minimum=1)
    # Rates are compared per hour only when the exchange reports its interval.
    interval = quote.get("interval")
    hours = None
    if isinstance(interval, str) and interval.endswith("h"):
        hours = number(interval[:-1], minimum=0.01)
    return {
        "rate_pct": rate,
        "timestamp": stamp,
        "funding_timestamp": funding_time,
        "interval_hours": hours,
        "source": exchange_id,
        "observed_at": utc_now(),
    }


def scan_cross_exchange_arbitrage():
    opportunities = []
    for symbol in ("BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT"):
        quotes, errors = {}, {}
        for exchange in ("binance", "okx", "bybit"):
            try:
                quote = funding_quote(exchange, symbol)
                if quote["interval_hours"] is None:
                    raise SafetyError("Funding interval unavailable")
                quotes[exchange] = quote
            except Exception as exc:
                errors[exchange] = type(exc).__name__
        if len(quotes) < 2:
            continue
        ordered = sorted(
            quotes,
            key=lambda venue: quotes[venue]["rate_pct"]
            / quotes[venue]["interval_hours"],
        )
        low, high = ordered[0], ordered[-1]
        low_hourly = quotes[low]["rate_pct"] / quotes[low]["interval_hours"]
        high_hourly = quotes[high]["rate_pct"] / quotes[high]["interval_hours"]
        opportunities.append(
            {
                "symbol": symbol.replace(":USDT", ""),
                "long_exchange": low.upper(),
                "short_exchange": high.upper(),
                "cross_arb_apy_pct": round((high_hourly - low_hourly) * 24 * 365, 2),
                "annualized_is_estimate": True,
                "fees_included": False,
                "quotes": quotes,
                "errors": errors,
            }
        )
    return opportunities


def scan_defi_delta_neutral_pools():
    # No verified provider is connected. Never present invented pools as live data.
    return []


def run_guard_cycle(auto_unwind_enabled=True, allow_execution=True):
    with file_lock("yield-guard-cycle", VT_HOME):
        previous = read_json(GUARD_STATE_FILE)
        config = read_json(YIELD_TARGET_FILE)
        streak = int(previous.get("negative_funding_streak", 0))
        exchange, symbol = (
            config.get("exchange", "binance"),
            config.get("symbol_perp", "BTC/USDT:USDT"),
        )
        pair_key = f"{exchange}:{symbol}"
        if previous.get("pair_key") != pair_key:
            streak = 0
            previous = {}
        state = {
            "updated_at": utc_now(),
            "daemon_running": None,
            "auto_unwind_enabled": bool(
                previous.get("auto_unwind_enabled", auto_unwind_enabled)
            ),
            "active_pair": symbol.replace(":USDT", ""),
            "active_exchange": exchange.upper(),
            "pair_key": pair_key,
            "current_rate_8h_pct": None,
            "current_rate_pct": None,
            "negative_funding_streak": streak,
            "data_status": "unavailable",
            "guard_status": "ข้อมูล Funding ไม่พร้อม — ไม่มีการส่งคำสั่ง",
            "last_funding_timestamp": previous.get("last_funding_timestamp"),
            "position_closed": bool(previous.get("position_closed", False)),
            "last_unwind_job": previous.get("last_unwind_job"),
            "cross_exchange_arb": [],
            "defi_lp_pools": [],
            "defi_status": "ไม่มีแหล่งข้อมูลที่ยืนยันแล้ว",
        }
        state["target_revision"] = previous.get("target_revision")
        state["unwind_result"] = previous.get("unwind_result")
        try:
            quote = funding_quote(exchange, symbol)
            state.update(
                data_status="fresh",
                current_rate_pct=quote["rate_pct"],
                funding_interval_hours=quote["interval_hours"],
                observed_at=quote["observed_at"],
            )
            if quote["interval_hours"] == 8:
                state["current_rate_8h_pct"] = quote["rate_pct"]
            # Repeated refreshes of the same funding period do not advance the streak.
            period = quote["funding_timestamp"]
            if period != previous.get("last_funding_timestamp"):
                streak = streak + 1 if quote["rate_pct"] < 0 else 0
                state["last_funding_timestamp"] = period
            state["negative_funding_streak"] = streak
            state["guard_status"] = (
                f"Funding {quote['rate_pct']:+.4f}% · ติดลบ {streak} รอบ Funding"
            )
            config_identity = sha256(
                json.dumps(config, sort_keys=True).encode()
            ).hexdigest()
            if previous.get("target_revision") != config_identity:
                state["position_closed"] = False
                state["last_unwind_job"] = None
            state["target_revision"] = config_identity
            should_close = streak >= 3 or (
                quote["interval_hours"] is not None
                and quote["rate_pct"] * 8 / quote["interval_hours"] <= -0.025
            )
            if (
                allow_execution
                and state["auto_unwind_enabled"]
                and should_close
                and not state["position_closed"]
                and not state["last_unwind_job"]
                and config
                and config.get("action", "open") == "open"
            ):
                request_id = (
                    "guard-"
                    + sha256(
                        f"{pair_key}:{config_identity}:{period}".encode()
                    ).hexdigest()[:40]
                )
                # Persist the intent before dispatch so a crash cannot submit a fresh close job.
                state["last_unwind_job"] = request_id
                atomic_json(GUARD_STATE_FILE, state)
                outcome = execute_twap_delta_neutral(
                    exchange_id=exchange,
                    symbol_spot=config["symbol_spot"],
                    symbol_perp=symbol,
                    total_notional_usdt=config.get("total_notional_usdt", 1000.0),
                    slices=config.get("twap_slices", 5),
                    interval_sec=config.get("interval_sec", 5),
                    dry_run=bool(config.get("dry_run", True)),
                    action="close",
                    request_id=request_id,
                )
                state["unwind_result"] = outcome
                state["position_closed"] = (
                    outcome["status"] in {"completed", "noop"}
                    and outcome.get("remaining_base", 0) == 0
                )
                state["guard_status"] = f"ผลคำสั่งปิด: {outcome['status']} · {request_id}"
                if outcome["status"] != "dry_run":
                    send_mobile_alert(
                        "Quant Yield Guard", state["guard_status"], "high"
                    )
        except Exception as exc:
            state["error"] = type(exc).__name__
            state["guard_status"] = "ข้อมูล Funding หรือการตรวจสถานะไม่พร้อม — หยุดการสั่งงาน"
            state["data_status"] = "unavailable"
        state["cross_exchange_arb"] = scan_cross_exchange_arbitrage()
        atomic_json(GUARD_STATE_FILE, state)
        return state


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--observe-only", action="store_true")
    args = parser.parse_args()
    while True:
        try:
            print(
                json.dumps(
                    run_guard_cycle(allow_execution=not args.observe_only),
                    ensure_ascii=False,
                ),
                flush=True,
            )
        except Exception as exc:
            print(f"Guard stopped this cycle: {type(exc).__name__}", flush=True)
        if args.once:
            break
        time.sleep(900)
