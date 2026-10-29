#!/usr/bin/env python3
"""
Delta-Neutral Funding Rate & TWAP Executor (Port 1: Yield-Vault)
----------------------------------------------------------------
- ซอยไม้ใหญ่แบบ TWAP (Time-Weighted Average Price) เพื่อป้องกันราคาในกระดานไหล (Slippage)
- จับคู่ซื้อเหรียญจริง (Spot) + เปิดสัญญาขาลง (Short Perpetual Futures 1x) มูลค่าเท่ากันเป๊ะ
- อ่านเป้าหมายจาก ~/.vibe-trading/signals/yield_vault_target.json ที่ Grokbot สั่งการ
- อ่าน API Key จากตู้เซฟ ~/.vibe-trading/.broker_secrets.env (ไม่ผ่านแชท AI)
"""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import ccxt

SIGNAL_FILE = Path.home() / ".vibe-trading" / "signals" / "yield_vault_target.json"
LOG_FILE = Path.home() / ".vibe-trading" / "signals" / "yield_execution_log.jsonl"
SECRETS_FILE = Path.home() / ".vibe-trading" / ".broker_secrets.env"

if SECRETS_FILE.exists():
    for line in SECRETS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("export ") and "=" in line:
            k, v = line[len("export ") :].split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))


def log_event(event: dict):
    event["timestamp"] = datetime.now(timezone.utc).isoformat()
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    print(f"[{event['timestamp']}] {event.get('status')}: {event.get('message')}")


def execute_twap_delta_neutral(
    exchange_id: str,
    symbol_spot: str,
    symbol_perp: str,
    total_notional_usdt: float,
    slices: int = 10,
    interval_sec: int = 30,
    dry_run: bool = True,
):
    """ซอยไม้เปิด Spot Buy + Perp Short 1x พร้อมกันทีละส่วน (TWAP)"""
    slice_usdt = total_notional_usdt / max(slices, 1)
    ex_class = getattr(ccxt, exchange_id)
    spot_ex = ex_class(
        {
            "apiKey": os.getenv("YIELD_API_KEY", ""),
            "secret": os.getenv("YIELD_API_SECRET", ""),
            "enableRateLimit": True,
        }
    )
    perp_ex = ex_class(
        {
            "apiKey": os.getenv("YIELD_API_KEY", ""),
            "secret": os.getenv("YIELD_API_SECRET", ""),
            "enableRateLimit": True,
            "options": {"defaultType": "swap"},
        }
    )

    for i in range(1, slices + 1):
        ticker = spot_ex.fetch_ticker(symbol_spot)
        price = float(ticker["last"])
        qty = round(slice_usdt / price, 6)

        if dry_run:
            log_event(
                {
                    "status": "DRY_RUN_SLICE",
                    "slice": f"{i}/{slices}",
                    "symbol_spot": symbol_spot,
                    "symbol_perp": symbol_perp,
                    "price": price,
                    "qty": qty,
                    "notional_usdt": slice_usdt,
                    "message": (
                        f"[Paper/DryRun] ซอยไม้ที่ {i}/{slices}: "
                        f"ซื้อ Spot {qty} {symbol_spot} + Short Perp 1x {qty} ที่ราคา ~{price}"
                    ),
                }
            )
        else:
            try:
                perp_ex.set_leverage(1, symbol_perp)
            except Exception:
                pass
            spot_order = spot_ex.create_market_buy_order(symbol_spot, qty)
            perp_order = perp_ex.create_market_sell_order(symbol_perp, qty)
            log_event(
                {
                    "status": "LIVE_SLICE_FILLED",
                    "slice": f"{i}/{slices}",
                    "spot_order_id": spot_order.get("id"),
                    "perp_order_id": perp_order.get("id"),
                    "qty": qty,
                    "message": f"เปิดไม้จริง {i}/{slices} สำเร็จ ({qty} หน่วย)",
                }
            )

        if i < slices:
            time.sleep(interval_sec)


if __name__ == "__main__":
    if not SIGNAL_FILE.exists():
        sample = {
            "exchange": "binance",
            "symbol_spot": "BTC/USDT",
            "symbol_perp": "BTC/USDT:USDT",
            "total_notional_usdt": 1000.0,
            "twap_slices": 5,
            "interval_sec": 5,
            "dry_run": True,
            "updated_by": "grokbot",
        }
        SIGNAL_FILE.parent.mkdir(parents=True, exist_ok=True)
        SIGNAL_FILE.write_text(json.dumps(sample, indent=2), encoding="utf-8")

    cfg = json.loads(SIGNAL_FILE.read_text(encoding="utf-8"))
    execute_twap_delta_neutral(
        exchange_id=cfg.get("exchange", "binance"),
        symbol_spot=cfg["symbol_spot"],
        symbol_perp=cfg["symbol_perp"],
        total_notional_usdt=float(cfg["total_notional_usdt"]),
        slices=int(cfg.get("twap_slices", 5)),
        interval_sec=int(cfg.get("interval_sec", 10)),
        dry_run=bool(cfg.get("dry_run", True)),
    )
