#!/usr/bin/env python3
"""
🏛️ US ETF Barbell & Capital Shield Engine (SPY, QQQ, GLD, SGOV, IBIT, TQQQ, SOXL)
---------------------------------------------------------------------------------
ดูแลพอร์ต ETF สหรัฐฯ และทองคำแบบครบวงจร ทั้งโหมดวิเคราะห์สั่งการ และยิงออเดอร์อัตโนมัติผ่าน Alpaca API:
  1. 🛡️ เกราะสลับสินทรัพย์พิทักษ์เงินต้น (Macro Regime Shield):
     - เช็คเทรนด์ใหญ่ (SMA 50 / SMA 200) และดัชนีความกลัว (^VIX)
     - สภาวะปกติ (Bull/Calm): ถือ SPY / QQQ + GLD (ทองคำ) + SGOV (พันธบัตรสหรัฐฯ กินดอก ~5%/ปี)
     - สภาวะวิกฤต (Crash/High VIX): ย้ายเงินต้นหนีเข้า SGOV (พันธบัตรระยะสั้น ปลอดภัย 100%) + GLD ทันที!
  2. 💰 เครื่องคำนวณค่าเช่า Covered Call อัตโนมัติ (Safe Strike Calculator):
     - คำนวณราคา Strike ปลอดภัย (OTM +3.5% ถึง +5%, Delta ~0.20)
     - กฎเหล็ก: ห้ามขาย Strike ต่ำกว่าต้นทุนเฉลี่ยของพอร์ต (Cost Basis Protection)
  3. 🚀 ETF Alpha-Rocket (TQQQ / SOXL / IBIT Momentum Breakout):
     - ดักจังหวะ Breakout พร้อมจุดตัดขาดทุนสั้น -2% และจุดเลื่อน Stop Loss บังหน้าทุน (+1.5%)
"""
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ALLOWED_ALPACA_BASES = {
    "https://paper-api.alpaca.markets",
    "https://api.alpaca.markets",
}
SAFE_YAHOO_SYMBOL_RE = re.compile(r"^[A-Za-z0-9^.%=-]{1,16}$")

VT_HOME = Path.home() / ".vibe-trading"
SIGNALS_DIR = VT_HOME / "signals"
ETF_STATE_FILE = SIGNALS_DIR / "etf_portfolio_state.json"
ETF_CONFIG_FILE = SIGNALS_DIR / "etf_config.json"
SECRETS_FILE = VT_HOME / ".broker_secrets.env"
HALT_FILE = VT_HOME / "HALT_ALL_TRADING.lock"

if SECRETS_FILE.exists():
    for line in SECRETS_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith("export ") and "=" in line:
            k, v = line[len("export ") :].split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))


def fetch_yahoo_chart(symbol: str, range_str: str = "1y", interval: str = "1d") -> list[dict]:
    """ดึงข้อมูลราคาย้อนหลังจาก Yahoo Finance โดยไม่ต้องใช้ API Key"""
    if not SAFE_YAHOO_SYMBOL_RE.fullmatch(symbol):
        raise ValueError(f"Invalid symbol: {symbol}")
    if range_str not in ("1mo", "3mo", "6mo", "1y", "2y"):
        range_str = "1y"
    if interval not in ("1d", "1h", "1wk"):
        interval = "1d"
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={range_str}&interval={interval}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    result = data["chart"]["result"][0]
    quotes = result["indicators"]["quote"][0]
    closes = [c for c in (quotes.get("close") or []) if c is not None]
    highs = [h for h in (quotes.get("high") or []) if h is not None]
    vols = [v for v in (quotes.get("volume") or []) if v is not None]
    return {"closes": closes, "highs": highs, "volumes": vols}


def analyze_etf_barbell(cost_basis_map: dict = None) -> dict:
    """สแกนพอร์ต ETF ทั้งฝั่งเกราะรักษาเงินต้น (SPY, QQQ, GLD, SGOV) และฝั่งซิ่ง (TQQQ, SOXL, IBIT)"""
    cost_basis_map = cost_basis_map or {}
    core_etfs = ["SPY", "QQQ", "GLD", "SGOV", "IBIT"]
    alpha_etfs = ["TQQQ", "SOXL", "IBIT"]

    vix_level = 18.0
    try:
        vix_data = fetch_yahoo_chart("%5EVIX", range_str="1mo", interval="1d")
        if vix_data["closes"]:
            vix_level = round(float(vix_data["closes"][-1]), 2)
    except Exception:
        pass

    core_results = []
    spy_above_sma200 = True

    for sym in core_etfs:
        try:
            chart = fetch_yahoo_chart(sym, range_str="1y", interval="1d")
            closes = chart["closes"]
            if not closes:
                continue
            price = round(float(closes[-1]), 2)
            sma50 = round(sum(closes[-50:]) / min(len(closes), 50), 2)
            sma200 = round(sum(closes[-200:]) / min(len(closes), 200), 2)
            trend_up = price >= sma200

            if sym == "SPY":
                spy_above_sma200 = trend_up

            # คำนวณราคาขาย Covered Call ที่ปลอดภัย (สูงกว่าราคาปัจจุบัน ~4% และต้องสูงกว่าต้นทุนซื้อเสมอ!)
            user_cost = float(cost_basis_map.get(sym, 0.0) or price)
            safe_strike = round(max(price * 1.04, user_cost * 1.015), 0)
            est_monthly_yield_pct = 0.42 if sym == "SGOV" else (1.2 if sym in ("SPY", "QQQ") else 1.8)

            if sym == "SGOV":
                action_verdict = "🏦 พักเงินกินดอกเบี้ยพันธบัตรสหรัฐฯ (~5.0%/ปี เงินต้นไม่แกว่ง)"
            elif trend_up and vix_level < 28:
                action_verdict = f"✅ ถือรับเทรนด์ขาขึ้น + ขาย Covered Call ที่ Strike ${safe_strike}"
            else:
                action_verdict = "🛡️ ตลาดเสี่ยง! สลับลดพอร์ตหุ้น ย้ายเงินต้นไปพักใน SGOV / GLD"

            core_results.append(
                {
                    "symbol": sym,
                    "price": price,
                    "sma50": sma50,
                    "sma200": sma200,
                    "trend": "🟢 ขาขึ้น (เหนือ SMA200)" if trend_up else "🔴 ขาลง (ต่ำกว่า SMA200)",
                    "safe_call_strike": safe_strike if sym != "SGOV" else None,
                    "est_monthly_yield_pct": est_monthly_yield_pct,
                    "verdict": action_verdict,
                }
            )
        except Exception as e:
            core_results.append({"symbol": sym, "error": str(e)})

    # ประเมินโหมดเกราะพิทักษ์เงินต้นรวม (Macro Regime)
    if spy_above_sma200 and vix_level < 22:
        regime = "🟢 สภาวะปกติ (Growth & Income Mode)"
        target_allocation = {"SPY_QQQ": 55, "GLD": 20, "SGOV_CASH_SHIELD": 15, "ALPHA_ETF": 10}
    elif spy_above_sma200 and vix_level < 28:
        regime = "🟡 สภาวะเฝ้าระวัง (Caution Shield Mode)"
        target_allocation = {"SPY_QQQ": 35, "GLD": 25, "SGOV_CASH_SHIELD": 35, "ALPHA_ETF": 5}
    else:
        regime = "🚨 สภาวะหลบภัยพิทักษ์เงินต้น 100% (Fortress Bunker Mode)"
        target_allocation = {"SPY_QQQ": 0, "GLD": 30, "SGOV_CASH_SHIELD": 70, "ALPHA_ETF": 0}

    # สแกนฝั่ง ETF พอร์ตซิ่ง (TQQQ, SOXL, IBIT)
    alpha_results = []
    for sym in alpha_etfs:
        try:
            chart = fetch_yahoo_chart(sym, range_str="3mo", interval="1d")
            closes = chart["closes"]
            highs = chart["highs"]
            if len(closes) < 22:
                continue
            price = round(float(closes[-1]), 2)
            high20 = round(float(max(highs[-21:-1])), 2)
            sma20 = round(sum(closes[-20:]) / 20, 2)
            breakout = price > high20 and price > sma20 and vix_level < 26
            stop_loss_price = round(price * 0.98, 2)  # -2% ตัดขาดทุนไว
            breakeven_trigger = round(price * 1.015, 2)  # +1.5% เลื่อนบังทุน

            alpha_results.append(
                {
                    "symbol": sym,
                    "price": price,
                    "high_20d": high20,
                    "signal": "🚀 BREAKOUT (เปิดไม้ซิ่งได้)" if breakout else "⚪ WAIT (รอยืนเหนือ High 20 วัน)",
                    "stop_loss_2pct": stop_loss_price,
                    "breakeven_trigger": breakeven_trigger,
                }
            )
        except Exception as e:
            alpha_results.append({"symbol": sym, "error": str(e)})

    report = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
        "vix": vix_level,
        "macro_regime": regime,
        "recommended_allocation_pct": target_allocation,
        "core_etfs": core_results,
        "alpha_etfs": alpha_results,
    }
    SIGNALS_DIR.mkdir(parents=True, exist_ok=True)
    ETF_STATE_FILE.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def execute_alpaca_etf_rebalance(total_budget_usd: float = 1000.0, dry_run: bool = True) -> dict:
    """
    ยิงคำสั่งปรับสัดส่วนพอร์ต ETF อัตโนมัติผ่าน Alpaca API (หรือโหมดจำลอง Paper/Dry-Run)
    ตามเกราะพิทักษ์เงินต้น (SPY, GLD, SGOV, TQQQ)
    """
    if HALT_FILE.exists() and not dry_run:
        return {"status": "blocked", "message": "🚨 ระบบติดสถานะหยุดฉุกเฉิน (HALT)"}

    state = analyze_etf_barbell()
    alloc = state["recommended_allocation_pct"]
    orders_plan = [
        {"symbol": "SPY", "pct": alloc["SPY_QQQ"], "usd": round(total_budget_usd * alloc["SPY_QQQ"] / 100.0, 2)},
        {"symbol": "GLD", "pct": alloc["GLD"], "usd": round(total_budget_usd * alloc["GLD"] / 100.0, 2)},
        {"symbol": "SGOV", "pct": alloc["SGOV_CASH_SHIELD"], "usd": round(total_budget_usd * alloc["SGOV_CASH_SHIELD"] / 100.0, 2)},
        {"symbol": "TQQQ", "pct": alloc["ALPHA_ETF"], "usd": round(total_budget_usd * alloc["ALPHA_ETF"] / 100.0, 2)},
    ]

    alpaca_key = os.getenv("ALPACA_API_KEY", "").strip()
    alpaca_secret = os.getenv("ALPACA_API_SECRET", "").strip()
    alpaca_base = os.getenv("ALPACA_BASE_URL", "https://paper-api.alpaca.markets").rstrip("/")
    if alpaca_base not in ALLOWED_ALPACA_BASES:
        alpaca_base = "https://paper-api.alpaca.markets"

    if dry_run or not alpaca_key or not alpaca_secret:
        return {
            "status": "dry_run",
            "regime": state["macro_regime"],
            "orders": orders_plan,
            "message": f"[โหมดจำลอง ETF] คำนวณสัดส่วนเกราะพิทักษ์ทุน ({state['macro_regime']}) สำหรับงบ ${total_budget_usd} เรียบร้อยแล้ว!",
        }

    executed = []
    for item in orders_plan:
        if item["usd"] < 5.0:
            continue
        payload = json.dumps(
            {
                "symbol": item["symbol"],
                "notional": str(item["usd"]),
                "side": "buy",
                "type": "market",
                "time_in_force": "day",
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{alpaca_base}/v2/orders",
            data=payload,
            headers={
                "APCA-API-KEY-ID": alpaca_key,
                "APCA-API-SECRET-KEY": alpaca_secret,
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=8) as resp:
                res_data = json.loads(resp.read().decode("utf-8"))
                executed.append({"symbol": item["symbol"], "usd": item["usd"], "order_id": res_data.get("id")})
        except Exception as e:
            executed.append({"symbol": item["symbol"], "usd": item["usd"], "error": str(e)})

    return {
        "status": "live_executed",
        "regime": state["macro_regime"],
        "orders": executed,
        "message": f"✅ ส่งคำสั่งปรับพอร์ต ETF ผ่าน Alpaca ({state['macro_regime']}) เรียบร้อยแล้ว!",
    }


if __name__ == "__main__":
    out = analyze_etf_barbell()
    print(json.dumps(out, indent=2, ensure_ascii=False))
