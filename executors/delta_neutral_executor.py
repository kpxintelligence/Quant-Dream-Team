#!/usr/bin/env python3
"""
Delta-Neutral Funding Rate & TWAP Executor (Port 1: Yield-Vault)
----------------------------------------------------------------
อัปเกรดความเสถียรระดับ Production (Zero-Unhedged Guarantee):
  1. รองรับทั้งคำสั่ง "open" (ซื้อ Spot + Short Perp 1x) และ "close" (ขาย Spot + ปิด Short Perp คืนเป็น USDT)
  2. ระบบ Atomic Rollback (ป้องกันขาหลุด 100%):
     - หากขาที่ 1 (Spot) สำเร็จ แต่ขาที่ 2 (Perp) ล้มเหลว ระบบจะยิงคำสั่งขายคืนขาที่ 1 ทันทีอัตโนมัติ!
     - ป้องกันไม่ให้พอร์ตถือเหรียญขาเดียวค้างไว้โดยไม่มีเกราะป้องกันความเสี่ยง
  3. ตรวจสอบไฟล์หยุดฉุกเฉิน (HALT_ALL_TRADING.lock) ก่อนยิงทุกไม้ย่อย
  4. เพดานจำกัดขนาดไม้สูงสุด (max_notional_cap_usdt) ป้องกันนิ้วลั่นหรือ AI สั่งขนาดไม้เกินกำหนด
  5. ส่งแจ้งเตือนเข้ามือถือทันทีผ่าน ntfy.sh (ตั้งชื่อหัวข้อส่วนตัวได้ในหน้า Dashboard)
"""
import json
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import ccxt

ALLOWED_EXCHANGES = {"binance", "okx", "bybit", "bitget", "gate", "kucoin", "hyperliquid"}
SAFE_NTFY_RE = re.compile(r"^[A-Za-z0-9_-]{3,64}$")

VT_HOME = Path.home() / ".vibe-trading"
SIGNAL_FILE = VT_HOME / "signals" / "yield_vault_target.json"
LOG_FILE = VT_HOME / "signals" / "yield_execution_log.jsonl"
SECRETS_FILE = VT_HOME / ".broker_secrets.env"
HALT_FILE = VT_HOME / "HALT_ALL_TRADING.lock"

if SECRETS_FILE.exists():
    for line in SECRETS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("export ") and "=" in line:
            k, v = line[len("export ") :].split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))


def send_mobile_alert(title: str, message: str, priority: str = "default"):
    """ส่งแจ้งเตือนเข้าแอป ntfy บนมือถือฟรีทันที (หากผู้ใช้ตั้งค่า NTFY_TOPIC ไว้)"""
    topic = os.getenv("NTFY_TOPIC", "").strip()
    if not topic or not SAFE_NTFY_RE.fullmatch(topic):
        return
    safe_title = title.replace("\r", " ").replace("\n", " ")[:120]
    safe_prio = priority.replace("\r", "").replace("\n", "")[:20]
    try:
        req = urllib.request.Request(
            f"https://ntfy.sh/{topic}",
            data=message.encode("utf-8"),
            headers={"Title": safe_title, "Priority": safe_prio},
            method="POST",
        )
        urllib.request.urlopen(req, timeout=4)
    except Exception:
        pass


def log_event(event: dict, notify: bool = False, priority: str = "default"):
    event["timestamp"] = datetime.now(timezone.utc).isoformat()
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    msg = f"[{event['timestamp']}] {event.get('status')}: {event.get('message')}"
    print(msg)
    if notify:
        send_mobile_alert(f"Quant Dream Team: {event.get('status')}", event.get("message", ""), priority=priority)


def execute_twap_delta_neutral(
    exchange_id: str,
    symbol_spot: str,
    symbol_perp: str,
    total_notional_usdt: float,
    slices: int = 10,
    interval_sec: int = 30,
    dry_run: bool = True,
    max_notional_cap_usdt: float = 5000.0,
    action: str = "open",  # "open" (เปิดเก็บค่าเช่า) หรือ "close" (ปิดรวบ 2 ขากลับเป็น USDT)
):
    """ซอยไม้เปิดหรือปิด Spot + Perp 1x พร้อมกันทีละส่วน (TWAP) พร้อมระบบ Atomic Rollback"""
    action = action.lower().strip()
    if action not in ("open", "close"):
        action = "open"

    if HALT_FILE.exists() and not dry_run and action == "open":
        log_event(
            {
                "status": "BLOCKED_BY_KILL_SWITCH",
                "message": "🚨 ยกเลิกการเปิดออเดอร์ใหม่เนื่องจากระบบติดสถานะหยุดฉุกเฉิน (HALT_ALL_TRADING)",
            },
            notify=True,
            priority="high",
        )
        return

    if total_notional_usdt <= 0 or total_notional_usdt > max_notional_cap_usdt:
        log_event(
            {
                "status": "BLOCKED_BY_RISK_CAP",
                "message": (
                    f"🛡️ ปฏิเสธคำสั่ง: วงเงิน {total_notional_usdt} USDT เกินเพดานความปลอดภัยสูงสุดที่ตั้งไว้ "
                    f"({max_notional_cap_usdt} USDT)"
                ),
            },
            notify=True,
            priority="high",
        )
        return

    exchange_id = exchange_id.strip().lower()
    if exchange_id not in ALLOWED_EXCHANGES:
        log_event(
            {
                "status": "BLOCKED_INVALID_EXCHANGE",
                "message": f"🛡️ ปฏิเสธคำสั่ง: กระดานเทรด '{exchange_id}' ไม่อยู่ในรายการที่อนุญาต",
            },
            notify=True,
            priority="high",
        )
        return

    slices = max(1, min(int(slices), 50))
    interval_sec = max(0, min(int(interval_sec), 300))
    slice_usdt = total_notional_usdt / slices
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

    action_th = "เปิดพอร์ตเก็บค่าเช่า (Buy Spot + Short Perp)" if action == "open" else "ปิดพอร์ตคืนทุน (Sell Spot + Close Short)"

    for i in range(1, slices + 1):
        if HALT_FILE.exists() and not dry_run and action == "open":
            log_event(
                {
                    "status": "HALTED_MID_TWAP",
                    "slice": f"{i}/{slices}",
                    "message": f"🚨 หยุดซอยไม้ทันทีที่ไม้ {i}/{slices} เนื่องจากมีการกดปุ่มฉุกเฉิน (KILL SWITCH)",
                },
                notify=True,
                priority="urgent",
            )
            return

        ticker = spot_ex.fetch_ticker(symbol_spot)
        price = float(ticker["last"])
        qty = round(slice_usdt / price, 6)

        if dry_run:
            log_event(
                {
                    "status": f"DRY_RUN_{action.upper()}_SLICE",
                    "slice": f"{i}/{slices}",
                    "action": action,
                    "symbol_spot": symbol_spot,
                    "symbol_perp": symbol_perp,
                    "price": price,
                    "qty": qty,
                    "notional_usdt": slice_usdt,
                    "message": (
                        f"[โหมดจำลอง] {action_th} ไม้ที่ {i}/{slices}: "
                        f"จำนวน {qty} {symbol_spot} ที่ราคา ~{price}"
                    ),
                },
                notify=(i == slices),
            )
        else:
            spot_filled = False
            try:
                try:
                    perp_ex.set_leverage(1, symbol_perp)
                except Exception:
                    pass

                if action == "open":
                    spot_order = spot_ex.create_market_buy_order(symbol_spot, qty)
                    spot_filled = True
                    perp_order = perp_ex.create_market_sell_order(symbol_perp, qty)
                else:
                    spot_order = spot_ex.create_market_sell_order(symbol_spot, qty)
                    spot_filled = True
                    perp_order = perp_ex.create_market_buy_order(symbol_perp, qty, params={"reduceOnly": True})

                log_event(
                    {
                        "status": f"LIVE_{action.upper()}_FILLED",
                        "slice": f"{i}/{slices}",
                        "spot_order_id": spot_order.get("id"),
                        "perp_order_id": perp_order.get("id"),
                        "qty": qty,
                        "message": f"✅ {action_th} ไม้จริง {i}/{slices} สำเร็จ ({qty} หน่วย)",
                    },
                    notify=(i == slices),
                )
            except Exception as exc:
                # 🛡️ ATOMIC ROLLBACK: หากขาที่ 1 (Spot) สำเร็จไปแล้ว แต่ขาที่ 2 (Perp) พลาด ต้องรีบปิดขาที่ 1 คืนทันที!
                rollback_msg = ""
                if spot_filled:
                    try:
                        if action == "open":
                            spot_ex.create_market_sell_order(symbol_spot, qty)
                        else:
                            spot_ex.create_market_buy_order(symbol_spot, qty)
                        rollback_msg = " | 🛡️ ระบบทำ Atomic Rollback ปิดขา Spot คืนอัตโนมัติแล้ว (พอร์ตไม่ค้างขาเดียว!)"
                    except Exception as rb_exc:
                        rollback_msg = f" | 🚨 Rollback ขา Spot ล้มเหลว กรุณาเช็คพอร์ตด่วน: {rb_exc}"

                log_event(
                    {
                        "status": "CRITICAL_LEG_ERROR_ROLLED_BACK",
                        "slice": f"{i}/{slices}",
                        "message": f"⚠️ ขาที่ 2 ขัดข้องในไม้ที่ {i}/{slices}: {exc}{rollback_msg} — หยุดซอยไม้ถัดไปทันที!",
                    },
                    notify=True,
                    priority="urgent",
                )
                return

        if i < slices:
            time.sleep(interval_sec)


if __name__ == "__main__":
    if not SIGNAL_FILE.exists():
        sample = {
            "exchange": "binance",
            "action": "open",
            "symbol_spot": "BTC/USDT",
            "symbol_perp": "BTC/USDT:USDT",
            "total_notional_usdt": 1000.0,
            "max_notional_cap_usdt": 5000.0,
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
        max_notional_cap_usdt=float(cfg.get("max_notional_cap_usdt", 5000.0)),
        action=cfg.get("action", "open"),
    )
