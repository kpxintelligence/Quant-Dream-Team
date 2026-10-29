#!/usr/bin/env python3
"""Spot/perpetual TWAP with durable order tracking and broker reconciliation."""

import argparse
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

for base in (
    Path(__file__).resolve().parent.parent,
    Path.home() / ".vibe-trading" / "lib",
):
    if (base / "quant_core").is_dir():
        sys.path.insert(0, str(base))

from quant_core.crypto import (
    ALLOWED_EXCHANGES as ALLOWED_EXCHANGES,
    execute_pair,
    secrets_values,
)
from quant_core.state import atomic_json, file_lock, read_json, state_dir, utc_now

VT_HOME = state_dir()
SIGNAL_FILE = VT_HOME / "signals" / "yield_vault_target.json"
LOG_FILE = VT_HOME / "signals" / "yield_execution_log.jsonl"
SECRETS_FILE = VT_HOME / ".broker_secrets.env"
HALT_FILE = VT_HOME / "HALT_ALL_TRADING.lock"
SAFE_NTFY_RE = re.compile(r"^[A-Za-z0-9_-]{3,64}$")


def send_mobile_alert(title, message, priority="default"):
    topic = os.getenv(
        "NTFY_TOPIC", secrets_values(VT_HOME).get("NTFY_TOPIC", "")
    ).strip()
    if not SAFE_NTFY_RE.fullmatch(topic):
        return
    try:
        request = urllib.request.Request(
            f"https://ntfy.sh/{topic}",
            data=message.encode(),
            headers={
                "Title": title.replace("\r", " ").replace("\n", " ")[:120],
                "Priority": priority,
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=4):
            pass
    except Exception:
        pass


def log_event(event, notify=False, priority="default"):
    event = {**event, "timestamp": utc_now()}
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with file_lock("yield-log", VT_HOME):
        with open(LOG_FILE, "a", encoding="utf-8") as file:
            os.chmod(LOG_FILE, 0o600)
            file.write(json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n")
    if notify:
        send_mobile_alert("Quant Dream Team", event.get("message", ""), priority)


def execute_twap_delta_neutral(
    exchange_id,
    symbol_spot,
    symbol_perp,
    total_notional_usdt,
    slices=5,
    interval_sec=10,
    dry_run=True,
    max_notional_cap_usdt=5000.0,
    action="open",
    request_id=None,
):
    payload = {key: value for key, value in locals().items() if key != "request_id"}
    result = execute_pair(payload, "delta", request_id, root=VT_HOME)
    log_event(
        {
            "status": result["status"].upper(),
            "job_id": result["job_id"],
            "message": result.get("message", ""),
        }
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--request-id")
    args = parser.parse_args()
    if not SIGNAL_FILE.exists():
        atomic_json(
            SIGNAL_FILE,
            {
                "exchange": "binance",
                "action": "open",
                "symbol_spot": "BTC/USDT",
                "symbol_perp": "BTC/USDT:USDT",
                "total_notional_usdt": 1000.0,
                "twap_slices": 5,
                "interval_sec": 10,
                "dry_run": True,
            },
        )
    cfg = read_json(SIGNAL_FILE)
    result = execute_twap_delta_neutral(
        exchange_id=cfg["exchange"],
        symbol_spot=cfg["symbol_spot"],
        symbol_perp=cfg["symbol_perp"],
        total_notional_usdt=cfg["total_notional_usdt"],
        slices=cfg.get("twap_slices", 5),
        interval_sec=cfg.get("interval_sec", 10),
        dry_run=cfg.get("dry_run", True),
        max_notional_cap_usdt=cfg.get("max_notional_cap_usdt", 5000.0),
        action=cfg.get("action", "open"),
        request_id=args.request_id,
    )
    print(json.dumps(result, ensure_ascii=False))
