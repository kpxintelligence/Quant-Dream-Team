#!/usr/bin/env python3
"""
🏆 Quant Dream Team — Master Command Center Dashboard (Port 8800)
-----------------------------------------------------------------
ศูนย์บัญชาการรวมทั้ง 4 ระบบไว้ในหน้าเว็บเดียว (รองรับทั้งคอมและจอมือถือ + มีรหัสล็อกปลอดภัย):
  1. ตู้เซฟกรอก API Key โบรกเกอร์ (Binance / OKX) แยกพอร์ตที่ 1 และพอร์ตที่ 2
  2. แผงควบคุมพอร์ตที่ 1 (Yield-Vault): เช็ค Funding Rate สด + คำนวณ % ต่อปี + สั่งซอยไม้ TWAP
  3. แผงควบคุมพอร์ตที่ 2 (Alpha-Rocket): จัดการสัญญาณ Freqtrade Pyramiding + ดูสถานะ
  4. แผงสมอง AI (Self-Evolving Skill & Memory): ดูและแก้ไขกฎที่ Grokbot พัฒนาตัวเอง
  5. ปุ่มหยุดฉุกเฉินทั้งระบบ (Global Kill Switch)
"""
import hmac
import json
import os
import re
import secrets as py_secrets
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import ccxt
import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

app = FastAPI(title="Quant Dream Team Master Dashboard")

ALLOWED_EXCHANGES = {"binance", "okx", "bybit", "bitget", "gate", "kucoin", "hyperliquid"}
SAFE_NTFY_RE = re.compile(r"^[A-Za-z0-9_-]{3,64}$")
UNSAFE_SECRET_CHARS = set('\r\n\0"$`\\')

_FAILED_PIN_ATTEMPTS: dict[str, list[float]] = {}
MAX_PIN_FAILURES = 5
LOCKOUT_SECONDS = 900  # 15 นาที
MAX_TRACKED_IPS = 1024


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

HOME = Path.home()
VT_DIR = HOME / "Vibe-Trading"
FT_DIR = HOME / "freqtrade-alpha"
HB_DIR = HOME / "yield-executor"
VT_HOME = HOME / ".vibe-trading"
SIGNALS_DIR = VT_HOME / "signals"
SECRETS_FILE = VT_HOME / ".broker_secrets.env"
DASHBOARD_TOKEN_FILE = VT_HOME / ".dashboard_token"
YIELD_TARGET_FILE = SIGNALS_DIR / "yield_vault_target.json"
YIELD_LOG_FILE = SIGNALS_DIR / "yield_execution_log.jsonl"
ALPHA_SIGNAL_FILE = SIGNALS_DIR / "alpha_rocket_signals.json"
RISK_GOV_FILE = SIGNALS_DIR / "risk_governor.json"
SKILL_FILE = VT_HOME / "skills" / "barbell-master-policy" / "SKILL.md"
HALT_FILE = VT_HOME / "HALT_ALL_TRADING.lock"

SIGNALS_DIR.mkdir(parents=True, exist_ok=True)


def _get_expected_token() -> str:
    env_tok = os.getenv("DASHBOARD_ACCESS_KEY", "").strip()
    if env_tok:
        return env_tok
    if DASHBOARD_TOKEN_FILE.exists():
        tok = DASHBOARD_TOKEN_FILE.read_text(encoding="utf-8").strip()
        if tok:
            return tok
    if os.getenv("DASHBOARD_ALLOW_UNAUTH_TEST") == "1":
        return ""
    # 🛡️ Fail-Closed: หากยังไม่มีไฟล์รหัสผ่าน ให้สร้างรหัสผ่าน 128-bit อัตโนมัติทันที (ห้ามเปิดโล่ง!)
    DASHBOARD_TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    generated = py_secrets.token_hex(16)
    umask_prev = os.umask(0o077)
    try:
        DASHBOARD_TOKEN_FILE.write_text(generated + "\n", encoding="utf-8")
        os.chmod(DASHBOARD_TOKEN_FILE, 0o600)
    finally:
        os.umask(umask_prev)
    return generated


def verify_access(request: Request, x_dashboard_key: Optional[str] = Header(default=None)):
    expected = _get_expected_token()
    if not expected and os.getenv("DASHBOARD_ALLOW_UNAUTH_TEST") == "1":
        return True

    client_ip = request.client.host if request.client else "unknown"
    now = time.time()

    # ล้างรายการ IP ที่หมดเวลาล็อกแล้วหากตารางใหญ่เกินกำหนด (ป้องกัน Memory Exhaustion)
    if len(_FAILED_PIN_ATTEMPTS) >= MAX_TRACKED_IPS:
        expired_ips = [
            ip for ip, ts_list in _FAILED_PIN_ATTEMPTS.items()
            if not any(now - t < LOCKOUT_SECONDS for t in ts_list)
        ]
        for ip in expired_ips:
            _FAILED_PIN_ATTEMPTS.pop(ip, None)

    recent_fails = [t for t in _FAILED_PIN_ATTEMPTS.get(client_ip, []) if now - t < LOCKOUT_SECONDS]
    _FAILED_PIN_ATTEMPTS[client_ip] = recent_fails

    if len(recent_fails) >= MAX_PIN_FAILURES:
        raise HTTPException(
            status_code=429,
            detail="ใส่รหัสผิดเกิน 5 ครั้ง ระบบล็อกชั่วคราว 15 นาทีเพื่อความปลอดภัย",
        )

    provided = (x_dashboard_key or "").strip()
    if not provided or not hmac.compare_digest(provided, expected):
        _FAILED_PIN_ATTEMPTS.setdefault(client_ip, []).append(now)
        raise HTTPException(status_code=401, detail="รหัสผ่านเข้า Dashboard ไม่ถูกต้อง กรุณาใส่รหัสผ่านที่มุมขวาบน")

    _FAILED_PIN_ATTEMPTS.pop(client_ip, None)
    return True


def _sanitize_secret_val(val: str, field_name: str = "secret") -> str:
    cleaned = (val or "").strip()
    if any(ch in UNSAFE_SECRET_CHARS for ch in cleaned):
        raise HTTPException(
            status_code=400,
            detail=f"ไม่อนุญาตให้มีอักขระพิเศษที่เป็นอันตรายในช่อง {field_name}",
        )
    return cleaned


def _read_secrets() -> dict:
    data = {
        "BROKER_EXCHANGE": "binance",
        "YIELD_API_KEY": "",
        "YIELD_API_SECRET": "",
        "ALPHA_API_KEY": "",
        "ALPHA_API_SECRET": "",
    }
    if SECRETS_FILE.exists():
        for line in SECRETS_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("export ") and "=" in line:
                k, v = line[len("export ") :].split("=", 1)
                data[k.strip()] = v.strip().strip('"')
    return data


def _mask(val: str) -> str:
    if not val or len(val) < 8:
        return "ยังไม่ได้ตั้งค่า" if not val else "****"
    return f"{val[:4]}****{val[-4:]}"


class KeysPayload(BaseModel):
    exchange: str = "binance"
    yield_api_key: Optional[str] = None
    yield_api_secret: Optional[str] = None
    alpha_api_key: Optional[str] = None
    alpha_api_secret: Optional[str] = None
    alpaca_api_key: Optional[str] = None
    alpaca_api_secret: Optional[str] = None
    ntfy_topic: Optional[str] = None


class YieldConfigPayload(BaseModel):
    exchange: str = "binance"
    action: str = "open"
    symbol_spot: str = "BTC/USDT"
    symbol_perp: str = "BTC/USDT:USDT"
    total_notional_usdt: float = Field(default=1000.0, gt=0.0, le=5000.0)
    twap_slices: int = Field(default=5, ge=1, le=50)
    interval_sec: int = Field(default=10, ge=1, le=300)
    dry_run: bool = True
    run_now: bool = False


class AlphaSignalsPayload(BaseModel):
    signals: dict


class SkillUpdatePayload(BaseModel):
    content: str = Field(..., max_length=200000)


class RiskGovernorPayload(BaseModel):
    risk_mode: str = "balanced"
    daily_profit_target_pct: float = Field(default=1.5, gt=0.0, le=50.0)
    daily_max_loss_pct: float = Field(default=1.5, gt=0.0, le=50.0)
    on_target_reached: str = "house_money_trailing"
    auto_breakeven_trigger_pct: float = Field(default=1.2, gt=0.0, le=20.0)
    auto_breakeven_lock_pct: float = Field(default=0.25, ge=0.0, le=10.0)
    principal_protection_house_money_only: bool = False
    max_pyramiding_levels: int = Field(default=2, ge=0, le=5)
    stake_multiplier: float = Field(default=1.0, gt=0.0, le=5.0)
    port1_ratio_pct: int = Field(default=85, ge=0, le=100)
    port2_ratio_pct: int = Field(default=15, ge=0, le=100)


class ETFRebalancePayload(BaseModel):
    total_budget_usd: float = Field(default=1000.0, gt=0.0, le=100000.0)
    dry_run: bool = True


class CrossArbPayload(BaseModel):
    long_exchange_id: str = "okx"
    short_exchange_id: str = "binance"
    symbol_perp: str = "BTC/USDT:USDT"
    total_notional_usdt: float = Field(default=1000.0, gt=0.0, le=5000.0)
    slices: int = Field(default=3, ge=1, le=50)
    dry_run: bool = True
    action: str = "open"


def _load_risk_gov() -> dict:
    default_gov = {
        "risk_mode": "balanced",
        "daily_profit_target_pct": 1.5,
        "daily_max_loss_pct": 1.5,
        "current_daily_pnl_pct": 0.0,
        "on_target_reached": "house_money_trailing",
        "auto_breakeven_trigger_pct": 1.2,
        "auto_breakeven_lock_pct": 0.25,
        "principal_protection_house_money_only": False,
        "max_pyramiding_levels": 2,
        "stake_multiplier": 1.0,
        "port1_ratio_pct": 85,
        "port2_ratio_pct": 15,
    }
    if RISK_GOV_FILE.exists():
        try:
            default_gov.update(json.loads(RISK_GOV_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return default_gov


@app.get("/api/overview", dependencies=[Depends(verify_access)])
def get_overview():
    secrets = _read_secrets()

    yield_cfg = {
        "exchange": secrets.get("BROKER_EXCHANGE", "binance"),
        "symbol_spot": "BTC/USDT",
        "symbol_perp": "BTC/USDT:USDT",
        "total_notional_usdt": 1000.0,
        "twap_slices": 5,
        "interval_sec": 10,
        "dry_run": True,
    }
    if YIELD_TARGET_FILE.exists():
        try:
            yield_cfg.update(json.loads(YIELD_TARGET_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass

    logs = []
    if YIELD_LOG_FILE.exists():
        lines = YIELD_LOG_FILE.read_text(encoding="utf-8").splitlines()[-15:]
        for line in reversed(lines):
            try:
                logs.append(json.loads(line))
            except Exception:
                pass

    alpha_signals = {
        "BTC/USDT:USDT": {"bias": "long", "reason": "Initial default"},
        "ETH/USDT:USDT": {"bias": "long", "reason": "Initial default"},
        "SOL/USDT:USDT": {"bias": "long", "reason": "Initial default"},
    }
    if ALPHA_SIGNAL_FILE.exists():
        try:
            alpha_signals = json.loads(ALPHA_SIGNAL_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass

    skill_text = SKILL_FILE.read_text(encoding="utf-8") if SKILL_FILE.exists() else ""
    mem_dir = VT_HOME / "memory"
    memory_count = len(list(mem_dir.glob("*.md"))) if mem_dir.exists() else 0

    return {
        "halted": HALT_FILE.exists(),
        "keys_status": {
            "exchange": secrets.get("BROKER_EXCHANGE", "binance"),
            "yield_key_masked": _mask(secrets.get("YIELD_API_KEY", "")),
            "alpha_key_masked": _mask(secrets.get("ALPHA_API_KEY", "")),
            "alpaca_key_masked": _mask(secrets.get("ALPACA_API_KEY", "")),
            "ntfy_topic": secrets.get("NTFY_TOPIC", ""),
            "has_yield_key": bool(secrets.get("YIELD_API_KEY")),
            "has_alpha_key": bool(secrets.get("ALPHA_API_KEY")),
            "has_alpaca_key": bool(secrets.get("ALPACA_API_KEY")),
        },
        "components": {
            "vibe_trading_installed": (VT_DIR / ".venv").exists(),
            "yield_executor_installed": (HB_DIR / "delta_neutral_executor.py").exists(),
            "freqtrade_installed": (FT_DIR / "user_data" / "strategies" / "AlphaRocketPyramiding.py").exists(),
            "memory_files_count": memory_count,
        },
        "yield_config": yield_cfg,
        "yield_logs": logs,
        "alpha_signals": alpha_signals,
        "risk_governor": _load_risk_gov(),
        "skill_content": skill_text,
    }


@app.get("/api/funding-rates", dependencies=[Depends(verify_access)])
def get_live_funding_rates():
    results = []
    symbols = ["BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT"]
    try:
        ex = ccxt.binance({"enableRateLimit": True, "options": {"defaultType": "swap"}})
        for sym in symbols:
            try:
                fr = ex.fetch_funding_rate(sym)
                rate_8h = float(fr.get("fundingRate") or 0.0)
                rate_pct_8h = rate_8h * 100.0
                daily_pct = rate_pct_8h * 3.0
                apy_pct = daily_pct * 365.0
                breakeven_days = round(0.14 / daily_pct, 1) if daily_pct > 0 else None
                results.append(
                    {
                        "symbol": sym.replace(":USDT", ""),
                        "mark_price": round(float(fr.get("markPrice") or 0.0), 2),
                        "rate_8h_pct": round(rate_pct_8h, 4),
                        "daily_pct": round(daily_pct, 4),
                        "apy_pct": round(apy_pct, 2),
                        "breakeven_days": breakeven_days,
                        "verdict": (
                            "🔥 คุ้มมาก (น่าเก็บค่าเช่า)"
                            if apy_pct >= 12
                            else ("✅ ปกติ (ถือรับดอกเบี้ยได้)" if apy_pct > 0 else "⚠️ ติดลบ (ห้ามเปิด / ควรปิด)")
                        ),
                    }
                )
            except Exception as e:
                results.append({"symbol": sym, "error": str(e)})
    except Exception as e:
        return {"status": "error", "error": str(e), "rates": []}
    return {"status": "ok", "rates": results}


@app.post("/api/keys", dependencies=[Depends(verify_access)])
def save_keys(payload: KeysPayload):
    current = _read_secrets()
    exchange = payload.exchange.strip().lower() or "binance"
    if exchange not in ALLOWED_EXCHANGES:
        raise HTTPException(status_code=400, detail=f"ไม่รองรับกระดานเทรด '{exchange}' กรุณาเลือกจากรายการที่อนุญาต")

    y_key = _sanitize_secret_val(payload.yield_api_key, "yield_api_key") if payload.yield_api_key else current.get("YIELD_API_KEY", "")
    y_sec = _sanitize_secret_val(payload.yield_api_secret, "yield_api_secret") if payload.yield_api_secret else current.get("YIELD_API_SECRET", "")
    a_key = _sanitize_secret_val(payload.alpha_api_key, "alpha_api_key") if payload.alpha_api_key else current.get("ALPHA_API_KEY", "")
    a_sec = _sanitize_secret_val(payload.alpha_api_secret, "alpha_api_secret") if payload.alpha_api_secret else current.get("ALPHA_API_SECRET", "")
    alp_key = _sanitize_secret_val(payload.alpaca_api_key, "alpaca_api_key") if payload.alpaca_api_key else current.get("ALPACA_API_KEY", "")
    alp_sec = _sanitize_secret_val(payload.alpaca_api_secret, "alpaca_api_secret") if payload.alpaca_api_secret else current.get("ALPACA_API_SECRET", "")
    ntfy_topic = _sanitize_secret_val(payload.ntfy_topic, "ntfy_topic") if payload.ntfy_topic is not None else current.get("NTFY_TOPIC", "")
    if ntfy_topic and not SAFE_NTFY_RE.fullmatch(ntfy_topic):
        raise HTTPException(
            status_code=400,
            detail="ชื่อหัวข้อ ntfy ต้องประกอบด้วยตัวอักษรภาษาอังกฤษ ตัวเลข ขีดกลาง (-) หรือขีดล่าง (_) ความยาว 3-64 ตัวอักษรเท่านั้น",
        )

    umask_prev = os.umask(0o077)
    try:
        SECRETS_FILE.write_text(
            f'export BROKER_EXCHANGE="{exchange}"\n'
            f'export YIELD_API_KEY="{y_key}"\n'
            f'export YIELD_API_SECRET="{y_sec}"\n'
            f'export ALPHA_API_KEY="{a_key or y_key}"\n'
            f'export ALPHA_API_SECRET="{a_sec or y_sec}"\n'
            f'export ALPACA_API_KEY="{alp_key}"\n'
            f'export ALPACA_API_SECRET="{alp_sec}"\n'
            f'export NTFY_TOPIC="{ntfy_topic}"\n',
            encoding="utf-8",
        )
        os.chmod(SECRETS_FILE, 0o600)

        # ซิงค์ API Key พอร์ตที่ 2 เข้ากับไฟล์ตั้งค่าของ Freqtrade อัตโนมัติ
        ft_cfg_path = FT_DIR / "user_data" / "config.json"
        if ft_cfg_path.exists():
            try:
                ft_cfg = json.loads(ft_cfg_path.read_text(encoding="utf-8"))
                ft_cfg.setdefault("exchange", {})["name"] = exchange
                ft_cfg["exchange"]["key"] = a_key or y_key
                ft_cfg["exchange"]["secret"] = a_sec or y_sec
                ft_cfg_path.write_text(json.dumps(ft_cfg, indent=2), encoding="utf-8")
                os.chmod(ft_cfg_path, 0o600)
            except Exception:
                pass
    finally:
        os.umask(umask_prev)

    return {"status": "ok", "message": "บันทึก API Key + ตั้งค่าแจ้งเตือนมือถือลงตู้เซฟ (chmod 600) เรียบร้อยแล้ว!"}


@app.post("/api/yield-config", dependencies=[Depends(verify_access)])
def update_yield_config(payload: YieldConfigPayload):
    exchange = payload.exchange.strip().lower()
    if exchange not in ALLOWED_EXCHANGES:
        raise HTTPException(status_code=400, detail=f"ไม่รองรับกระดานเทรด '{exchange}'")

    if HALT_FILE.exists() and not payload.dry_run and payload.action == "open":
        raise HTTPException(status_code=400, detail="ระบบติดสถานะ HALT (หยุดฉุกเฉิน) กรุณาปลดล็อกก่อนรันโหมดเงินจริง")

    cfg = {
        "exchange": exchange,
        "action": payload.action if payload.action in ("open", "close") else "open",
        "symbol_spot": payload.symbol_spot,
        "symbol_perp": payload.symbol_perp,
        "total_notional_usdt": payload.total_notional_usdt,
        "twap_slices": payload.twap_slices,
        "interval_sec": payload.interval_sec,
        "dry_run": payload.dry_run,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    YIELD_TARGET_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")

    if payload.run_now and (HB_DIR / "delta_neutral_executor.py").exists():
        py_bin = str(VT_DIR / ".venv" / "bin" / "python")
        if not Path(py_bin).exists():
            py_bin = "python3"
        subprocess.Popen([py_bin, str(HB_DIR / "delta_neutral_executor.py")])
        action_label = "เปิดพอร์ตซอยไม้ TWAP" if payload.action == "open" else "ปิดรวบ 2 ขา (Unwind TWAP กลับเป็น USDT)"
        return {"status": "ok", "message": f"บันทึกการตั้งค่าและเริ่มรัน {action_label} ทันที!"}

    return {"status": "ok", "message": "บันทึกการตั้งค่าพอร์ตที่ 1 (Yield-Vault) เรียบร้อยแล้ว!"}


@app.post("/api/alpha-signals", dependencies=[Depends(verify_access)])
def update_alpha_signals(payload: AlphaSignalsPayload):
    ALPHA_SIGNAL_FILE.write_text(json.dumps(payload.signals, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"status": "ok", "message": "อัปเดตสัญญาณเป้าหมายให้ Freqtrade (Alpha-Rocket) เรียบร้อยแล้ว!"}


@app.post("/api/skill", dependencies=[Depends(verify_access)])
def update_skill(payload: SkillUpdatePayload):
    SKILL_FILE.parent.mkdir(parents=True, exist_ok=True)
    SKILL_FILE.write_text(payload.content, encoding="utf-8")
    return {"status": "ok", "message": "บันทึกคัมภีร์กฎ Barbell Master Policy เรียบร้อยแล้ว!"}


@app.post("/api/risk-governor", dependencies=[Depends(verify_access)])
def update_risk_governor(payload: RiskGovernorPayload):
    current = _load_risk_gov()
    current.update(payload.dict())
    current["updated_at"] = datetime.now(timezone.utc).isoformat()
    RISK_GOV_FILE.write_text(json.dumps(current, indent=2, ensure_ascii=False), encoding="utf-8")
    return {
        "status": "ok",
        "message": (
            f"🛡️ บันทึกระดับความเสี่ยง ({payload.risk_mode.upper()}) | "
            f"เป้ากำไรวันนี้ +{payload.daily_profit_target_pct}% | "
            f"ลิมิตขาดทุนสูงสุด -{payload.daily_max_loss_pct}% เรียบร้อยแล้ว!"
        ),
    }


@app.get("/api/etf-barbell", dependencies=[Depends(verify_access)])
def get_etf_barbell():
    try:
        import sys
        exec_dir = str(Path(__file__).resolve().parent.parent / "executors")
        if exec_dir not in sys.path:
            sys.path.insert(0, exec_dir)
        if str(HB_DIR) not in sys.path:
            sys.path.insert(0, str(HB_DIR))
        from etf_barbell_engine import analyze_etf_barbell
        return {"status": "ok", "data": analyze_etf_barbell()}
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/api/yield-guard", dependencies=[Depends(verify_access)])
def get_yield_guard_status(refresh: bool = False):
    try:
        import sys
        exec_dir = str(Path(__file__).resolve().parent.parent / "executors")
        if exec_dir not in sys.path:
            sys.path.insert(0, exec_dir)
        if str(HB_DIR) not in sys.path:
            sys.path.insert(0, str(HB_DIR))
        from yield_auto_guard_daemon import GUARD_STATE_FILE, run_guard_cycle
        if refresh or not GUARD_STATE_FILE.exists():
            return {"status": "ok", "data": run_guard_cycle()}
        return {"status": "ok", "data": json.loads(GUARD_STATE_FILE.read_text(encoding="utf-8"))}
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.post("/api/cross-exchange-arb", dependencies=[Depends(verify_access)])
def trigger_cross_exchange_arb(payload: CrossArbPayload):
    try:
        import sys
        exec_dir = str(Path(__file__).resolve().parent.parent / "executors")
        if exec_dir not in sys.path:
            sys.path.insert(0, exec_dir)
        if str(HB_DIR) not in sys.path:
            sys.path.insert(0, str(HB_DIR))
        from cross_exchange_arb_executor import execute_cross_exchange_arb_twap
        return execute_cross_exchange_arb_twap(
            long_exchange_id=payload.long_exchange_id,
            short_exchange_id=payload.short_exchange_id,
            symbol_perp=payload.symbol_perp,
            total_notional_usdt=payload.total_notional_usdt,
            slices=payload.slices,
            interval_sec=1,
            dry_run=payload.dry_run,
            action=payload.action,
        )
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/api/etf-rebalance", dependencies=[Depends(verify_access)])
def run_etf_rebalance(payload: ETFRebalancePayload):
    try:
        import sys
        exec_dir = str(Path(__file__).resolve().parent.parent / "executors")
        if exec_dir not in sys.path:
            sys.path.insert(0, exec_dir)
        if str(HB_DIR) not in sys.path:
            sys.path.insert(0, str(HB_DIR))
        from etf_barbell_engine import execute_alpaca_etf_rebalance
        return execute_alpaca_etf_rebalance(total_budget_usd=payload.total_budget_usd, dry_run=payload.dry_run)
    except Exception as e:
        return {"status": "error", "message": str(e)}


@app.post("/api/halt", dependencies=[Depends(verify_access)])
def toggle_halt(enable: bool = True):
    if enable:
        HALT_FILE.write_text(datetime.now(timezone.utc).isoformat(), encoding="utf-8")
        if YIELD_TARGET_FILE.exists():
            try:
                cfg = json.loads(YIELD_TARGET_FILE.read_text(encoding="utf-8"))
                cfg["dry_run"] = True
                YIELD_TARGET_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            except Exception:
                pass
        subprocess.run(["pkill", "-f", "delta_neutral_executor.py"], check=False)
        subprocess.run(["pkill", "-f", "freqtrade"], check=False)
        return {"status": "halted", "message": "🚨 สับคัตเอาต์หยุดการเทรดทั้งหมดและสลับกลับโหมดปลอดภัยแล้ว!"}
    else:
        if HALT_FILE.exists():
            HALT_FILE.unlink()
        return {"status": "resumed", "message": "✅ ปลดล็อกระบบกลับมาพร้อมทำงานตามปกติ"}


@app.get("/api/daily-report", dependencies=[Depends(verify_access)])
def get_daily_report(demo: bool = False):
    rg = _load_risk_gov()
    target_pct = float(rg.get("daily_profit_target_pct", 1.5))
    max_loss_pct = float(rg.get("daily_max_loss_pct", 1.5))
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    trade_sources = []
    report_errors = []

    if demo:
        gross_profit_usd = 48.60
        gross_profit_pct = 2.43
        gross_loss_usd = -8.20
        gross_loss_pct = -0.41
        yield_income_usd = 4.10
        yield_income_pct = 0.21
        net_pnl_usd = round(gross_profit_usd + gross_loss_usd + yield_income_usd, 2)
        net_pnl_pct = round(gross_profit_pct + gross_loss_pct + yield_income_pct, 2)
        win_count = 4
        loss_count = 1
        breakeven_saved = 2
    else:
        gross_profit_usd = 0.0
        gross_profit_pct = 0.0
        gross_loss_usd = 0.0
        gross_loss_pct = 0.0
        win_count = 0
        loss_count = 0
        breakeven_saved = 0

        # ดึงข้อมูลจากฐานข้อมูล SQLite ของ Freqtrade ถ้ามี
        import sqlite3
        for db_name in ("tradesv3.sqlite", "tradesv3.dryrun.sqlite"):
            db_path = FT_DIR / "user_data" / db_name
            if not db_path.exists():
                db_path = FT_DIR / db_name
            if db_path.exists():
                try:
                    conn = sqlite3.connect(str(db_path))
                    cur = conn.cursor()
                    cur.execute(
                        "SELECT close_profit_abs, close_profit FROM trades WHERE is_open = 0 AND date(close_date) = ?",
                        (today_str,),
                    )
                    for row in cur.fetchall():
                        p_abs = float(row[0] or 0.0)
                        p_pct = float(row[1] or 0.0) * 100.0
                        if p_abs >= 0:
                            gross_profit_usd += p_abs
                            gross_profit_pct += p_pct
                            win_count += 1
                            if 0.1 <= p_pct <= 0.4:
                                breakeven_saved += 1
                        else:
                            gross_loss_usd += p_abs
                            gross_loss_pct += p_pct
                            loss_count += 1
                    conn.close()
                    trade_sources.append("paper" if "dryrun" in db_name else "live")
                except Exception:
                    report_errors.append("อ่านรายการซื้อขายบางส่วนไม่สำเร็จ")

        # ประเมินดอกเบี้ยค่าเช่าพอร์ตที่ 1 วันนี้จากไฟล์ตั้งค่า
        yield_notional = 1000.0
        if YIELD_TARGET_FILE.exists():
            try:
                yield_notional = float(json.loads(YIELD_TARGET_FILE.read_text(encoding="utf-8")).get("total_notional_usdt", 1000.0))
            except Exception:
                pass
        yield_income_pct = 0.045
        yield_income_usd = round(yield_notional * (yield_income_pct / 100.0), 2)
        net_pnl_usd = round(gross_profit_usd + gross_loss_usd + yield_income_usd, 2)
        net_pnl_pct = round(gross_profit_pct + gross_loss_pct + yield_income_pct, 2)

    total_trades = win_count + loss_count
    win_rate = round((win_count / total_trades) * 100.0, 1) if total_trades > 0 else None
    target_progress_pct = round(min(max((net_pnl_pct / max(target_pct, 0.1)) * 100.0, 0.0), 150.0), 1)

    return {
        "date": today_str,
        "is_demo": demo,
        "trade_sources": ["demo"] if demo else trade_sources,
        "has_trade_data": demo or bool(trade_sources),
        "yield_income_is_estimate": not demo,
        "report_errors": report_errors,
        "percentage_basis": "sum_of_trade_returns",
        "gross_profit_usd": round(gross_profit_usd, 2),
        "gross_profit_pct": round(gross_profit_pct, 2),
        "gross_loss_usd": round(gross_loss_usd, 2),
        "gross_loss_pct": round(gross_loss_pct, 2),
        "yield_income_usd": round(yield_income_usd, 2),
        "yield_income_pct": round(yield_income_pct, 3),
        "net_pnl_usd": net_pnl_usd,
        "net_pnl_pct": net_pnl_pct,
        "target_pct": target_pct,
        "max_loss_pct": max_loss_pct,
        "target_progress_pct": target_progress_pct,
        "win_count": win_count,
        "loss_count": loss_count,
        "win_rate_pct": win_rate,
        "breakeven_saved_count": breakeven_saved,
    }


@app.post("/api/daily-report/notify", dependencies=[Depends(verify_access)])
def notify_daily_report(demo: bool = False):
    rep = get_daily_report(demo=demo)
    secrets = _read_secrets()
    topic = secrets.get("NTFY_TOPIC", "").strip()
    source = "ข้อมูลตัวอย่าง" if demo else ", ".join(rep["trade_sources"]) or "ยังไม่มีฐานข้อมูลการซื้อขาย"
    funding_label = "Funding (ค่าประเมิน ไม่ใช่ยอดรับจริง)" if rep["yield_income_is_estimate"] else "Funding (ตัวอย่าง)"
    win_rate = f"{rep['win_rate_pct']}%" if rep["win_rate_pct"] is not None else "ยังไม่มีรายการที่ปิด"
    net_label = f"${rep['net_pnl_usd']} (รวม Funding ที่ประเมิน)" if rep["has_trade_data"] else "ยังไม่มีข้อมูล"
    if demo:
        net_label = f"${rep['net_pnl_usd']} (ตัวอย่าง)"
    summary_text = (
        f"สรุปผลพอร์ต {rep['date']} (UTC)\n"
        f"แหล่งข้อมูล: {source}\n"
        f"กำไรจากรายการที่ปิด: ${rep['gross_profit_usd']}\n"
        f"{funding_label}: ${rep['yield_income_usd']}\n"
        f"ขาดทุนจากรายการที่ปิด: ${rep['gross_loss_usd']}\n"
        f"ผลสุทธิ: {net_label}\n"
        f"อัตราชนะ: {win_rate}"
    )
    if topic and SAFE_NTFY_RE.fullmatch(topic):
        try:
            import urllib.request
            req = urllib.request.Request(
                f"https://ntfy.sh/{topic}",
                data=summary_text.encode("utf-8"),
                headers={"Title": "Quant Dream Team - Daily PnL Report"},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=4)
            return {"status": "ok", "message": "📲 ส่งการ์ดสรุปรายงานกำไร/ขาดทุนวันนี้เข้ามือถือของคุณเรียบร้อยแล้ว!"}
        except Exception as e:
            return {"status": "error", "message": f"ส่งแจ้งเตือนไม่สำเร็จ: {e}"}
    return {"status": "ok", "message": "ยังไม่ได้ส่งรายงาน กรุณาตั้งค่าหัวข้อ ntfy ในเมนูการเชื่อมต่อ"}


DASHBOARD_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=DASHBOARD_DIR / "static"), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    return (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")


if __name__ == "__main__":
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    port = int(os.getenv("DASHBOARD_PORT", "8800"))
    uvicorn.run(app, host=host, port=port)
