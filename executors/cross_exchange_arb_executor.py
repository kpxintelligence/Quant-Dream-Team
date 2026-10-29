#!/usr/bin/env python3
"""
💱 Cross-Exchange Funding Rate Arbitrage Executor (Hummingbot-Style TWAP)
-------------------------------------------------------------------------
ยิงคำสั่งกินส่วนต่างดอกเบี้ย Funding Rate "ข้ามกระดาน" (เช่น Long Perp 1x ที่ OKX + Short Perp 1x ที่ Binance)
พร้อมระบบพิทักษ์เงินต้น:
  1. ซอยไม้ย่อยแบบ TWAP พร้อมกันทั้ง 2 กระดานเพื่อไม่ให้ราคาไหล
  2. Atomic Cross-Exchange Rollback: หากกระดานที่ 1 สำเร็จ แต่กระดานที่ 2 ล้มเหลว
     จะยิงคำสั่งปิดสถานะกระดานที่ 1 คืนทันที เพื่อไม่ให้ถือขาเดียวค้างไว้!
  3. รองรับทั้งคำสั่ง "open" (เปิดคู่ Long/Short ข้ามกระดาน) และ "close" (ปิดรวบทั้ง 2 กระดานกลับเป็น USDT)
"""
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import ccxt

from delta_neutral_executor import ALLOWED_EXCHANGES, HALT_FILE, SECRETS_FILE, log_event, send_mobile_alert


def execute_cross_exchange_arb_twap(
    long_exchange_id: str,
    short_exchange_id: str,
    symbol_perp: str,
    total_notional_usdt: float = 1000.0,
    slices: int = 5,
    interval_sec: int = 5,
    dry_run: bool = True,
    max_notional_cap_usdt: float = 5000.0,
    action: str = "open",
) -> dict:
    if HALT_FILE.exists() and not dry_run and action == "open":
        msg = "🚨 ยกเลิกคำสั่ง Cross-Exchange Arbitrage เนื่องจากระบบติดสถานะ HALT (หยุดฉุกเฉิน)"
        log_event({"status": "BLOCKED_BY_KILL_SWITCH", "message": msg}, notify=True, priority="high")
        return {"status": "blocked", "message": msg}

    if total_notional_usdt <= 0 or total_notional_usdt > max_notional_cap_usdt:
        msg = f"🛡️ ปฏิเสธคำสั่ง: วงเงิน {total_notional_usdt} USDT เกินเพดานความปลอดภัยสูงสุด ({max_notional_cap_usdt} USDT)"
        log_event({"status": "BLOCKED_BY_RISK_CAP", "message": msg}, notify=True, priority="high")
        return {"status": "blocked", "message": msg}

    long_id = long_exchange_id.strip().lower()
    short_id = short_exchange_id.strip().lower()
    if long_id not in ALLOWED_EXCHANGES or short_id not in ALLOWED_EXCHANGES:
        msg = f"🛡️ ปฏิเสธคำสั่ง: กระดานเทรด ({long_id}, {short_id}) ไม่อยู่ในรายการที่อนุญาต"
        log_event({"status": "BLOCKED_INVALID_EXCHANGE", "message": msg}, notify=True, priority="high")
        return {"status": "blocked", "message": msg}

    slices = max(1, min(int(slices), 50))
    interval_sec = max(0, min(int(interval_sec), 300))
    long_ex_cls = getattr(ccxt, long_id)
    short_ex_cls = getattr(ccxt, short_id)

    long_ex = long_ex_cls(
        {
            "apiKey": os.getenv("YIELD_API_KEY", ""),
            "secret": os.getenv("YIELD_API_SECRET", ""),
            "enableRateLimit": True,
            "options": {"defaultType": "swap"},
        }
    )
    short_ex = short_ex_cls(
        {
            "apiKey": os.getenv("ALPHA_API_KEY", "") or os.getenv("YIELD_API_KEY", ""),
            "secret": os.getenv("ALPHA_API_SECRET", "") or os.getenv("YIELD_API_SECRET", ""),
            "enableRateLimit": True,
            "options": {"defaultType": "swap"},
        }
    )

    slice_usdt = total_notional_usdt / max(slices, 1)
    action_th = (
        f"เปิด Cross-Arb (Long {long_exchange_id.upper()} + Short {short_exchange_id.upper()})"
        if action == "open"
        else f"ปิดรวบ Cross-Arb ({long_exchange_id.upper()} & {short_exchange_id.upper()})"
    )

    for i in range(1, slices + 1):
        if HALT_FILE.exists() and not dry_run and action == "open":
            msg = f"🚨 หยุดซอยไม้ Cross-Arb ทันทีที่ไม้ {i}/{slices} เนื่องจากกดปุ่มฉุกเฉิน"
            log_event({"status": "HALTED_MID_CROSS_ARB", "message": msg}, notify=True, priority="urgent")
            return {"status": "halted", "message": msg}

        ticker = short_ex.fetch_ticker(symbol_perp)
        price = float(ticker["last"])
        qty = round(slice_usdt / price, 6)

        if dry_run:
            log_event(
                {
                    "status": f"DRY_RUN_CROSS_ARB_{action.upper()}",
                    "slice": f"{i}/{slices}",
                    "symbol": symbol_perp,
                    "long_exchange": long_exchange_id.upper(),
                    "short_exchange": short_exchange_id.upper(),
                    "qty": qty,
                    "price": price,
                    "message": f"[โหมดจำลอง] {action_th} ไม้ที่ {i}/{slices}: จำนวน {qty} {symbol_perp} ที่ราคา ~${price}",
                },
                notify=(i == slices),
            )
        else:
            leg1_filled = False
            try:
                try:
                    long_ex.set_leverage(1, symbol_perp)
                    short_ex.set_leverage(1, symbol_perp)
                except Exception:
                    pass

                if action == "open":
                    o1 = long_ex.create_market_buy_order(symbol_perp, qty)
                    leg1_filled = True
                    o2 = short_ex.create_market_sell_order(symbol_perp, qty)
                else:
                    o1 = long_ex.create_market_sell_order(symbol_perp, qty, params={"reduceOnly": True})
                    leg1_filled = True
                    o2 = short_ex.create_market_buy_order(symbol_perp, qty, params={"reduceOnly": True})

                log_event(
                    {
                        "status": f"LIVE_CROSS_ARB_{action.upper()}_FILLED",
                        "slice": f"{i}/{slices}",
                        "long_order_id": o1.get("id"),
                        "short_order_id": o2.get("id"),
                        "qty": qty,
                        "message": f"✅ {action_th} ไม้จริง {i}/{slices} สำเร็จ ({qty} หน่วย)",
                    },
                    notify=(i == slices),
                )
            except Exception as exc:
                rb_note = ""
                if leg1_filled:
                    try:
                        if action == "open":
                            long_ex.create_market_sell_order(symbol_perp, qty, params={"reduceOnly": True})
                        else:
                            long_ex.create_market_buy_order(symbol_perp, qty)
                        rb_note = f" | 🛡️ ทำ Atomic Rollback ปิดขา {long_exchange_id.upper()} คืนอัตโนมัติแล้ว!"
                    except Exception as rb_err:
                        rb_note = f" | 🚨 Rollback ล้มเหลว: {rb_err}"
                err_msg = f"⚠️ Cross-Arb ขัดข้องในไม้ {i}/{slices}: {exc}{rb_note}"
                log_event({"status": "CROSS_ARB_ROLLED_BACK", "message": err_msg}, notify=True, priority="urgent")
                return {"status": "error", "message": err_msg}

        if i < slices:
            time.sleep(interval_sec)

    return {
        "status": "ok",
        "message": f"🎯 ดำเนินการ {action_th} เหรียญ {symbol_perp} ครบ {slices} ไม้ย่อยเรียบร้อยแล้ว!",
    }
