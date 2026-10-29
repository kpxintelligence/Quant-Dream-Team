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
                except Exception:
                    pass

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
    win_rate = round((win_count / total_trades) * 100.0, 1) if total_trades > 0 else 100.0
    target_progress_pct = round(min(max((net_pnl_pct / max(target_pct, 0.1)) * 100.0, 0.0), 150.0), 1)

    return {
        "date": today_str,
        "is_demo": demo,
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
    summary_text = (
        f"📅 สรุปผลพอร์ตประจำวันที่ {rep['date']}\n"
        f"💰 กำไรรวม (Gross Win): +${rep['gross_profit_usd']} (+{rep['gross_profit_pct']}%)\n"
        f"🛡️ ดอกเบี้ยพอร์ตเก็บค่าเช่า: +${rep['yield_income_usd']} (+{rep['yield_income_pct']}%)\n"
        f"✂️ ขาดทุนที่ตัดไว (Gross Loss): ${rep['gross_loss_usd']} ({rep['gross_loss_pct']}%)\n"
        f"🏆 กำไรสุทธิเข้ากระเป๋า (Net PnL): ${rep['net_pnl_usd']} ({rep['net_pnl_pct']}%)\n"
        f"🎯 ความคืบหน้าเป้าวันนี้: {rep['target_progress_pct']}% (Win Rate: {rep['win_rate_pct']}%)"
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
    return {"status": "ok", "message": f"สรุปผลวันนี้: สุทธิ ${rep['net_pnl_usd']} ({rep['net_pnl_pct']}%) — (ใส่ชื่อห้อง ntfy ในตู้เซฟเพื่อรับแจ้งเตือนเข้ามือถือ)"}


DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="th">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0" />
  <title>🏆 Quant Dream Team — ศูนย์บัญชาการรวมทั้งระบบ</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
  <script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
  <script type="text/javascript" src="https://s3.tradingview.com/tv.js"></script>
  <style>
    .tilt-card {
      transition: transform 0.2s ease, box-shadow 0.2s ease;
      transform-style: preserve-3d;
    }
    .tilt-card:hover {
      transform: perspective(800px) rotateX(4deg) rotateY(-4deg) translateY(-4px);
      box-shadow: 0 20px 40px -15px rgba(16, 185, 129, 0.25);
    }
  </style>
</head>
<body class="bg-slate-950 text-slate-100 min-h-screen font-sans">
  <!-- Auth Modal for Mobile / Remote Access -->
  <div id="authModal" class="hidden fixed inset-0 bg-black/80 z-50 flex items-center justify-center p-4">
    <div class="bg-slate-900 border border-slate-700 rounded-2xl p-6 max-w-md w-full shadow-2xl">
      <h2 class="text-xl font-bold text-white">🔐 ใส่รหัสผ่านเข้าศูนย์บัญชาการ</h2>
      <p class="text-xs text-slate-400 mt-1">เพื่อความปลอดภัยเวลาเปิดจากมือถือหรือคอมเครื่องอื่น กรุณาใส่รหัส DASHBOARD_PIN ที่ได้ตอนติดตั้ง</p>
      <input id="pinInput" type="password" placeholder="ใส่รหัสผ่านตรงนี้..." class="w-full mt-4 bg-slate-950 border border-slate-700 rounded-xl px-4 py-3 text-white" />
      <button onclick="savePin()" class="w-full mt-4 bg-emerald-600 hover:bg-emerald-500 text-white font-bold py-3 rounded-xl">
        เข้าสู่ระบบ (จำไว้ในมือถือเครื่องนี้)
      </button>
    </div>
  </div>

  <div class="max-w-7xl mx-auto px-4 py-6">
    <!-- Header -->
    <div class="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 border-b border-slate-800 pb-5">
      <div>
        <h1 class="text-2xl md:text-3xl font-bold text-white flex flex-wrap items-center gap-2">
          🏆 Quant Dream Team <span class="text-xs bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 px-2.5 py-1 rounded-full">Mobile & Desktop Ready</span>
        </h1>
        <p class="text-slate-400 text-sm mt-1">
          ศูนย์ควบคุมรวม 4 ระบบ: Vibe-Trading (วิจัย) + OpenSpace (พัฒนาตัวเอง) + Yield TWAP (พอร์ตเก็บค่าเช่า) + Freqtrade (พอร์ตล่าแจ็กพอต)
        </p>
      </div>
      <div class="flex flex-wrap items-center gap-2 w-full md:w-auto">
        <button onclick="triggerHalt(true)" class="flex-1 md:flex-none bg-red-600 hover:bg-red-500 text-white font-bold px-5 py-2.5 rounded-xl shadow-lg shadow-red-900/40 transition">
          🚨 หยุดฉุกเฉิน (KILL SWITCH)
        </button>
        <button id="resumeBtn" onclick="triggerHalt(false)" class="hidden bg-emerald-600 hover:bg-emerald-500 text-white font-semibold px-4 py-2.5 rounded-xl">
          ✅ ปลดล็อกระบบ
        </button>
        <button onclick="openPinModal()" class="bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs px-3 py-2.5 rounded-xl">
          🔑 รหัสผ่าน
        </button>
      </div>
    </div>

    <!-- Alert Banner -->
    <div id="toast" class="hidden mt-4 p-4 rounded-xl bg-emerald-900/60 border border-emerald-500 text-emerald-200 font-medium"></div>
    <div id="haltBanner" class="hidden mt-4 p-4 rounded-xl bg-red-950 border-2 border-red-500 text-red-200 font-bold">
      🚨 ขณะนี้ระบบอยู่ในสถานะ HALT (หยุดฉุกเฉิน) — ระบบเทรดจริงทั้งหมดถูกระงับชั่วคราว
    </div>

    <!-- 4-System Status Cards -->
    <div class="grid grid-cols-2 md:grid-cols-4 gap-3 md:gap-4 mt-6">
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4">
        <div class="text-xs text-slate-400">1. ฝ่ายวิจัย & คลังสมการ</div>
        <div class="text-base md:text-lg font-bold mt-1">🔬 Vibe-Trading</div>
        <div id="stVibe" class="text-xs text-emerald-400 mt-2">● 478 Alphas พร้อมใช้</div>
      </div>
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4">
        <div class="text-xs text-slate-400">2. พอร์ตที่ 1 (85-90%)</div>
        <div class="text-base md:text-lg font-bold mt-1">🛡️ Yield-Vault</div>
        <div id="stYieldMode" class="text-xs text-amber-300 mt-2">โหมด: กำลังโหลด...</div>
      </div>
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4">
        <div class="text-xs text-slate-400">3. พอร์ตที่ 2 (10-15%)</div>
        <div class="text-base md:text-lg font-bold mt-1">🚀 Alpha-Rocket</div>
        <div id="stFreq" class="text-xs text-emerald-400 mt-2">● Pyramiding 3 ชั้น</div>
      </div>
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-4">
        <div class="text-xs text-slate-400">4. สมองพัฒนาตัวเอง</div>
        <div class="text-base md:text-lg font-bold mt-1">🧬 Self-Evolving</div>
        <div id="stMem" class="text-xs text-sky-400 mt-2">บทเรียนสะสม: 0 ไฟล์</div>
      </div>
    </div>

    <!-- Capital Protection & Daily Profit Target Governor Panel -->
    <div class="bg-gradient-to-r from-slate-900 via-slate-900 to-indigo-950/60 border border-indigo-500/30 rounded-2xl p-5 mt-6 shadow-xl">
      <div class="flex flex-col md:flex-row justify-between items-start md:items-center gap-3">
        <div>
          <h2 class="text-lg font-bold text-white flex items-center gap-2">
            🛡️ ตั้งค่าระดับความเสี่ยง & เป้ากำไรรายวัน + กฎพิทักษ์เงินต้น (Capital Shield Governor)
          </h2>
          <p class="text-xs text-slate-400 mt-0.5">
            มนุษย์เป็นคนเลือกเกียร์ความเสี่ยงและเป้ากำไรรายวัน — บอทมีหน้าที่รักษาวินัย เลื่อน Stop Loss บังหน้าทุนอัตโนมัติ และสับเบรกเกอร์ทันทีเมื่อถึงเป้าหรือชนเพดาน
          </p>
        </div>
        <span id="govBadge" class="text-xs bg-indigo-500/20 text-indigo-300 border border-indigo-500/40 px-3 py-1.5 rounded-full font-semibold">
          โหมดปัจจุบัน: สมดุล (BALANCED)
        </span>
      </div>

      <!-- 4 Risk Mode Selector Buttons -->
      <div class="grid grid-cols-2 md:grid-cols-4 gap-3 mt-4">
        <button onclick="selectRiskPreset('conservative')" id="btnMode_conservative" class="risk-mode-btn text-left p-3 rounded-xl border border-slate-700 bg-slate-950 hover:border-emerald-500 transition">
          <div class="font-bold text-emerald-400 text-sm">🐢 1. รักษาเงินต้น 100%</div>
          <div class="text-xs text-slate-400 mt-1">พอร์ตเก็บค่าเช่า 95% : ซิ่ง 5% (ใช้เฉพาะดอกเบี้ยเทรด) | เป้า +0.5%/วัน | ห้ามลบเกิน -0.5%</div>
        </button>
        <button onclick="selectRiskPreset('balanced')" id="btnMode_balanced" class="risk-mode-btn text-left p-3 rounded-xl border border-slate-700 bg-slate-950 hover:border-sky-500 transition">
          <div class="font-bold text-sky-400 text-sm">⚖️ 2. สมดุล (แนะนำ)</div>
          <div class="text-xs text-slate-400 mt-1">พอร์ตเก็บค่าเช่า 85% : ซิ่ง 15% | เป้า +1.5%/วัน | ห้ามลบเกิน -1.5% | ทบไม้ 2 ชั้น</div>
        </button>
        <button onclick="selectRiskPreset('aggressive')" id="btnMode_aggressive" class="risk-mode-btn text-left p-3 rounded-xl border border-slate-700 bg-slate-950 hover:border-purple-500 transition">
          <div class="font-bold text-purple-400 text-sm">🚀 3. ล่าแจ็กพอต</div>
          <div class="text-xs text-slate-400 mt-1">พอร์ตเก็บค่าเช่า 75% : ซิ่ง 25% | เป้า +3.5%/วัน | ห้ามลบเกิน -3.0% | ทบไม้ 3 ชั้น</div>
        </button>
        <button onclick="selectRiskPreset('custom')" id="btnMode_custom" class="risk-mode-btn text-left p-3 rounded-xl border border-slate-700 bg-slate-950 hover:border-amber-500 transition">
          <div class="font-bold text-amber-400 text-sm">🎛️ 4. กำหนดเองตามใจฉัน</div>
          <div class="text-xs text-slate-400 mt-1">ระบุ % กำไรที่อยากได้วันนี้ และเพดานขาดทุนสูงสุดต่อวันด้วยตัวเอง</div>
        </button>
      </div>

      <!-- Custom Sliders / Inputs -->
      <div class="grid grid-cols-1 md:grid-cols-5 gap-3 mt-4 pt-4 border-t border-slate-800/80 text-sm">
        <div>
          <label class="block text-xs text-emerald-300 mb-1">🎯 เป้ากำไรที่ต้องการวันนี้ (%)</label>
          <input id="govTargetPct" type="number" step="0.1" value="1.5" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white font-bold" />
        </div>
        <div>
          <label class="block text-xs text-red-300 mb-1">🛑 ลิมิตห้ามขาดทุนเกินวันนี้ (%)</label>
          <input id="govMaxLossPct" type="number" step="0.1" value="1.5" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white font-bold" />
        </div>
        <div>
          <label class="block text-xs text-sky-300 mb-1">🛡️ บวกกี่ % ให้เลื่อน SL บังทุนทันที</label>
          <input id="govBreakevenPct" type="number" step="0.1" value="1.2" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-white" />
        </div>
        <div>
          <label class="block text-xs text-amber-300 mb-1">🏆 เมื่อถึงเป้ากำไรวันนี้แล้วให้ทำอย่างไร?</label>
          <select id="govOnTarget" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2 text-xs">
            <option value="house_money_trailing">🔥 ล็อกกำไร 80% เก็บเข้าพอร์ต + เอาเศษกำไร 20% ไปรันต่อฟรี</option>
            <option value="lock_and_rest">🔒 ล็อกกำไร 100% หยุดเปิดไม้ซิ่งใหม่วันนี้ทันที (พักผ่อน)</option>
          </select>
        </div>
        <div class="flex items-end">
          <button onclick="saveRiskGovernor()" class="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-bold py-2 rounded-xl shadow-lg shadow-indigo-900/40 transition">
            💾 บันทึกกฎความเสี่ยง & เป้ารายวัน
          </button>
        </div>
      </div>
    </div>

    <!-- ✨ 3D Interactive Daily PnL & Win/Loss Hologram Report Center -->
    <div class="bg-gradient-to-br from-slate-900 via-slate-950 to-emerald-950/40 border border-emerald-500/30 rounded-2xl p-5 mt-6 shadow-2xl">
      <div class="flex flex-col md:flex-row justify-between items-start md:items-center gap-3">
        <div>
          <h2 class="text-lg md:text-xl font-bold text-white flex items-center gap-2">
            ✨ รายงานผลกำไร / ขาดทุนรายวันแบบ 3D Interactive (Daily PnL Hologram Report)
          </h2>
          <p class="text-xs text-slate-400 mt-0.5">
            สรุปยอดกำไร (Gross Profit), ขาดทุนที่ตัดไว (Gross Loss), ดอกเบี้ยค่าเช่า และกำไรสุทธิเข้ากระเป๋าวันนี้ (ใช้นิ้วหรือเมาส์หมุนแท่น 3D ได้!)
          </p>
        </div>
        <div class="flex flex-wrap gap-2">
          <button onclick="loadDailyReport(false)" id="btnRepLive" class="text-xs bg-emerald-600 hover:bg-emerald-500 text-white font-bold px-3 py-1.5 rounded-xl">
            📡 ข้อมูลจริงวันนี้ (Live)
          </button>
          <button onclick="loadDailyReport(true)" id="btnRepDemo" class="text-xs bg-purple-600/80 hover:bg-purple-500 text-white font-bold px-3 py-1.5 rounded-xl">
            🎮 ทดลองดูโหมดจำลอง 3D (Demo)
          </button>
          <button onclick="sendReportToMobile()" class="text-xs bg-sky-600 hover:bg-sky-500 text-white font-bold px-3 py-1.5 rounded-xl">
            📲 ส่งสรุปเข้ามือถือ
          </button>
        </div>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mt-4 items-center">
        <!-- 3D WebGL Interactive Hologram Canvas -->
        <div class="relative bg-slate-950/90 border border-emerald-500/30 rounded-2xl overflow-hidden h-64 flex flex-col justify-between p-3">
          <div class="flex justify-between items-center z-10 pointer-events-none">
            <span class="text-[11px] bg-emerald-500/20 text-emerald-300 px-2.5 py-0.5 rounded-full border border-emerald-500/30">
              🧊 3D WebGL Hologram (แตะลากเพื่อหมุน)
            </span>
            <span id="repDateBadge" class="text-[11px] text-slate-400 font-mono">-</span>
          </div>
          <div id="threeReportContainer" class="absolute inset-0"></div>
          <div class="z-10 flex justify-around text-[11px] font-bold bg-slate-900/80 backdrop-blur px-2 py-1.5 rounded-lg border border-slate-800 pointer-events-none">
            <span class="text-emerald-400">🟢 กำไรรวม</span>
            <span class="text-red-400">🔴 ขาดทุนรวม</span>
            <span class="text-sky-400">💎 กำไรสุทธิ</span>
            <span class="text-purple-400">🎯 เป้าวันนี้</span>
          </div>
        </div>

        <!-- 4 Interactive 3D Tilt Report Cards -->
        <div class="lg:col-span-2 grid grid-cols-2 md:grid-cols-4 gap-3">
          <div class="tilt-card bg-slate-950/90 border border-emerald-500/40 rounded-2xl p-4">
            <div class="text-xs text-emerald-300 font-semibold">💰 กำไรที่ได้วันนี้ (Win)</div>
            <div id="repGrossWinPct" class="text-2xl font-extrabold text-emerald-400 mt-2">+0.00%</div>
            <div id="repGrossWinUsd" class="text-xs text-slate-300 font-mono mt-1">+$0.00 USD</div>
            <div id="repYieldInfo" class="text-[11px] text-emerald-300/80 mt-2 pt-2 border-t border-slate-800">
              🛡️ ดอกเบี้ยเช่า: +$0.00
            </div>
          </div>

          <div class="tilt-card bg-slate-950/90 border border-red-500/40 rounded-2xl p-4">
            <div class="text-xs text-red-300 font-semibold">✂️ ขาดทุนที่ตัดไป (Loss)</div>
            <div id="repGrossLossPct" class="text-2xl font-extrabold text-red-400 mt-2">0.00%</div>
            <div id="repGrossLossUsd" class="text-xs text-slate-300 font-mono mt-1">$0.00 USD</div>
            <div class="text-[11px] text-slate-400 mt-2 pt-2 border-t border-slate-800">
              🛑 จำกัดแผลเล็กไม่เกิน -2%
            </div>
          </div>

          <div class="tilt-card bg-slate-950/90 border border-sky-500/50 rounded-2xl p-4">
            <div class="text-xs text-sky-300 font-semibold">💎 กำไรสุทธิเข้ากระเป๋า</div>
            <div id="repNetPnlPct" class="text-2xl font-extrabold text-white mt-2">+0.00%</div>
            <div id="repNetPnlUsd" class="text-xs text-sky-300 font-mono mt-1">+$0.00 USD</div>
            <div class="mt-2 pt-2 border-t border-slate-800">
              <div class="flex justify-between text-[10px] text-slate-400 mb-1">
                <span>เทียบเป้าวันนี้</span>
                <span id="repProgressText" class="text-sky-300 font-bold">0%</span>
              </div>
              <div class="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                <div id="repProgressBar" class="bg-gradient-to-r from-emerald-400 to-sky-400 h-full transition-all duration-500" style="width: 0%"></div>
              </div>
            </div>
          </div>

          <div class="tilt-card bg-slate-950/90 border border-purple-500/40 rounded-2xl p-4">
            <div class="text-xs text-purple-300 font-semibold">🏆 อัตราชนะ &amp; เกราะบังทุน</div>
            <div id="repWinRate" class="text-2xl font-extrabold text-purple-400 mt-2">100%</div>
            <div id="repWinLossCount" class="text-xs text-slate-300 mt-1">ชนะ 0 ไม้ | แพ้ 0 ไม้</div>
            <div id="repBreakevenSaved" class="text-[11px] text-amber-300 mt-2 pt-2 border-t border-slate-800">
              🛡️ เลื่อน SL บังทุนสำเร็จ: 0 ไม้
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Live Interactive Charts Section (TradingView + Daily Target Progress & Allocation Chart) -->
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mt-6">
      <!-- Left 2 Cols: TradingView Live Candlestick Chart -->
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-5 lg:col-span-2">
        <div class="flex flex-col md:flex-row justify-between items-start md:items-center gap-3 mb-3">
          <div>
            <h2 class="text-lg font-bold text-white flex items-center gap-2">
              📈 กราฟแท่งเทียนสด & อินดิเคเตอร์ (Live TradingView Chart)
            </h2>
            <p class="text-xs text-slate-400">กดสลับดูกราฟได้ทั้งฝั่ง Crypto และฝั่ง US ETF / ทองคำ พร้อมเส้นค่าเฉลี่ยอัตโนมัติ</p>
          </div>
          <div class="flex flex-wrap gap-1.5 text-xs">
            <button onclick="loadTVChart('BINANCE:BTCUSDT')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-emerald-600 text-white font-semibold">BTC</button>
            <button onclick="loadTVChart('BINANCE:ETHUSDT')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-emerald-600 text-white font-semibold">ETH</button>
            <button onclick="loadTVChart('BINANCE:SOLUSDT')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-emerald-600 text-white font-semibold">SOL</button>
            <button onclick="loadTVChart('AMEX:SPY')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-amber-600 text-amber-300 font-semibold">SPY</button>
            <button onclick="loadTVChart('NASDAQ:QQQ')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-amber-600 text-amber-300 font-semibold">QQQ</button>
            <button onclick="loadTVChart('AMEX:GLD')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-amber-600 text-amber-300 font-semibold">GLD (ทอง)</button>
            <button onclick="loadTVChart('AMEX:SGOV')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-sky-600 text-sky-300 font-semibold">SGOV (พันธบัตร)</button>
            <button onclick="loadTVChart('NASDAQ:TQQQ')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-purple-600 text-purple-300 font-semibold">TQQQ (3x)</button>
            <button onclick="loadTVChart('AMEX:SOXL')" class="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-purple-600 text-purple-300 font-semibold">SOXL (3x)</button>
          </div>
        </div>
        <div id="tv_chart_container" class="w-full h-[380px] rounded-xl overflow-hidden border border-slate-800 bg-slate-950"></div>
      </div>

      <!-- Right 1 Col: Daily Profit vs Target / Max Loss Chart + Barbell Allocation -->
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-5 flex flex-col justify-between">
        <div>
          <h2 class="text-base font-bold text-white">📊 กราฟเป้ากำไรรายวัน vs เพดานพิทักษ์ทุน</h2>
          <p class="text-xs text-slate-400 mt-0.5">เปรียบเทียบกำไรวันนี้กับเส้นเป้าหมายและจุดตัดเบรกเกอร์</p>
          <div class="mt-3 h-44 bg-slate-950 border border-slate-800 rounded-xl p-2">
            <canvas id="dailyTargetChart"></canvas>
          </div>
        </div>

        <div class="mt-4 pt-3 border-t border-slate-800">
          <h3 class="text-sm font-bold text-slate-200 mb-2">⚖️ สัดส่วนพอร์ตตามเกียร์ความเสี่ยงปัจจุบัน</h3>
          <div class="h-36 flex items-center justify-center">
            <canvas id="allocationChart"></canvas>
          </div>
        </div>
      </div>
    </div>

    <!-- Main Grid -->
    <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mt-6">
      <!-- Column 1: Safe API Key Vault -->
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <h2 class="text-lg font-bold text-white flex items-center gap-2">
          🔐 ตู้เซฟตั้งค่า API Key โบรกเกอร์
        </h2>
        <p class="text-xs text-slate-400 mt-1">
          กรอกผ่านมือถือหรือคอมได้ทันที ระบบซ่อนรหัสและล็อกสิทธิ์ไฟล์ <code class="text-amber-300">chmod 600</code> อัตโนมัติ
        </p>

        <div class="mt-4 space-y-3 text-sm">
          <div>
            <label class="block text-slate-300 mb-1">เลือกกระดานเทรดคริปโต (Crypto Exchange)</label>
            <select id="keyExchange" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2">
              <option value="binance">Binance (แนะนำ - สภาพคล่องสูงสุด)</option>
              <option value="okx">OKX (Unified Account ถัวหลักประกันได้)</option>
              <option value="bybit">Bybit (Unified Trading Account)</option>
              <option value="bitget">Bitget</option>
              <option value="gate">Gate.io</option>
              <option value="kucoin">KuCoin</option>
              <option value="hyperliquid">Hyperliquid (DEX บนเชน ไม่ต้อง KYC)</option>
            </select>
          </div>
          <div class="p-3 bg-slate-950 rounded-xl border border-slate-800">
            <div class="font-semibold text-emerald-400 mb-2">🛡️ พอร์ตที่ 1: Yield-Vault (เก็บค่าเช่า)</div>
            <div class="text-xs text-slate-400 mb-2">สถานะปัจจุบัน: <span id="maskedYieldKey" class="text-white font-mono">-</span></div>
            <input id="yieldKey" type="password" placeholder="วาง API Key พอร์ตที่ 1" class="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 mb-2" />
            <input id="yieldSecret" type="password" placeholder="วาง Secret Key พอร์ตที่ 1" class="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2" />
          </div>

          <div class="p-3 bg-slate-950 rounded-xl border border-slate-800">
            <div class="font-semibold text-purple-400 mb-2">🚀 พอร์ตที่ 2: Alpha-Rocket (พอร์ตซิ่ง)</div>
            <div class="text-xs text-slate-400 mb-2">สถานะปัจจุบัน: <span id="maskedAlphaKey" class="text-white font-mono">-</span></div>
            <input id="alphaKey" type="password" placeholder="วาง API Key พอร์ตที่ 2 (เว้นว่างได้)" class="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 mb-2" />
            <input id="alphaSecret" type="password" placeholder="วาง Secret Key พอร์ตที่ 2" class="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2" />
          </div>

          <div class="p-3 bg-slate-950 rounded-xl border border-slate-800">
            <div class="font-semibold text-amber-400 mb-2">🏛️ พอร์ต ETF สหรัฐฯ (Alpaca Markets API)</div>
            <div class="text-xs text-slate-400 mb-2">สถานะปัจจุบัน: <span id="maskedAlpacaKey" class="text-white font-mono">-</span></div>
            <input id="alpacaKey" type="password" placeholder="วาง Alpaca API Key (เทรด SPY, SGOV, GLD, TQQQ)" class="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 mb-2 text-xs" />
            <input id="alpacaSecret" type="password" placeholder="วาง Alpaca Secret Key" class="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs" />
          </div>

          <div class="p-3 bg-slate-950 rounded-xl border border-slate-800">
            <div class="font-semibold text-sky-400 mb-1">📲 แจ้งเตือนเข้ามือถือฟรี (แอป ntfy)</div>
            <input id="ntfyTopic" type="text" placeholder="ตั้งชื่อหัวข้อส่วนตัว เช่น ball-quant-alert-99" class="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-2 text-xs" />
          </div>

          <button onclick="saveKeys()" class="w-full bg-indigo-600 hover:bg-indigo-500 text-white font-semibold py-2.5 rounded-xl transition">
            🔒 บันทึก API Key เข้าตู้เซฟ
          </button>
        </div>
      </div>

      <!-- Column 2: Port 1 Yield-Vault (Funding Rate + TWAP) -->
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-5 lg:col-span-2">
        <div class="flex justify-between items-center">
          <div>
            <h2 class="text-lg font-bold text-emerald-400">🛡️ พอร์ตที่ 1: เก็บค่าเช่า Funding Rate (Delta-Neutral + TWAP)</h2>
            <p class="text-xs text-slate-400">ซื้อ Spot + เปิด Short Perp 1x มูลค่าเท่ากัน ล็อกราคาขึ้น-ลงเป็นศูนย์เพื่อเก็บดอกเบี้ยทุก 8 ชั่วโมง</p>
          </div>
          <button onclick="loadFundingRates()" class="text-xs bg-slate-800 hover:bg-slate-700 px-3 py-1.5 rounded-lg">
            🔄 เช็คเรตสด
          </button>
        </div>

        <!-- Live Funding Table -->
        <div class="overflow-x-auto mt-3">
          <table class="w-full text-left text-xs border-collapse">
            <thead>
              <tr class="border-b border-slate-800 text-slate-400">
                <th class="py-2">เหรียญ</th>
                <th class="py-2">ราคาล่าสุด</th>
                <th class="py-2">เรต / 8 ชม.</th>
                <th class="py-2">% ต่อปี (APY)</th>
                <th class="py-2">วันคืนทุนค่าคอมฯ</th>
                <th class="py-2">คำแนะนำ</th>
              </tr>
            </thead>
            <tbody id="fundingTableBody" class="divide-y divide-slate-800/60">
              <tr><td colspan="6" class="py-3 text-slate-500">กำลังดึงข้อมูล Funding Rate สดจากกระดาน...</td></tr>
            </tbody>
          </table>
        </div>

        <!-- TWAP Control Form -->
        <div class="grid grid-cols-1 md:grid-cols-4 gap-3 mt-4 pt-4 border-t border-slate-800 text-sm">
          <div>
            <label class="block text-xs text-slate-400 mb-1">คู่เหรียญ (Spot / Perp)</label>
            <select id="ySymbol" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2">
              <option value="BTC/USDT|BTC/USDT:USDT">BTC/USDT</option>
              <option value="ETH/USDT|ETH/USDT:USDT">ETH/USDT</option>
              <option value="SOL/USDT|SOL/USDT:USDT">SOL/USDT</option>
            </select>
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">วงเงินรวม (USDT)</label>
            <input id="yNotional" type="number" value="1000" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2" />
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">จำนวนไม้ซอย (TWAP Slices)</label>
            <input id="ySlices" type="number" value="5" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2" />
          </div>
          <div>
            <label class="block text-xs text-slate-400 mb-1">โหมดการทำงาน</label>
            <select id="yDryRun" class="w-full bg-slate-950 border border-slate-700 rounded-lg px-3 py-2">
              <option value="true">🛡️ โหมดจำลอง (Dry-Run)</option>
              <option value="false">🔥 เทรดเงินจริง (Live)</option>
            </select>
          </div>
        </div>
        <div class="flex flex-wrap gap-3 mt-3">
          <button onclick="saveYieldConfig(false, 'open')" class="bg-slate-800 hover:bg-slate-700 text-white px-4 py-2 rounded-xl text-sm font-medium">
            💾 บันทึกค่าตั้งต้น
          </button>
          <button onclick="saveYieldConfig(true, 'open')" class="bg-emerald-600 hover:bg-emerald-500 text-white px-5 py-2 rounded-xl text-sm font-bold">
            ▶️ สั่งเปิดซอยไม้ TWAP (Buy Spot + Short Perp)
          </button>
          <button onclick="saveYieldConfig(true, 'close')" class="bg-amber-600 hover:bg-amber-500 text-white px-4 py-2 rounded-xl text-sm font-bold">
            🔄 สั่งปิดรวบ 2 ขา (Unwind กลับเป็น USDT)
          </button>
        </div>

        <!-- Execution Logs -->
        <div class="mt-4">
          <div class="text-xs text-slate-400 mb-1">ประวัติการซอยไม้ล่าสุด (TWAP Execution Log):</div>
          <div id="yieldLogsBox" class="bg-slate-950 border border-slate-800 rounded-xl p-3 h-36 overflow-y-auto font-mono text-xs text-slate-300 space-y-1">
            ยังไม่มีประวัติการรัน
          </div>
        </div>
      </div>
    </div>

    <!-- 24/7 Yield Auto-Guard + Cross-Exchange Arbitrage & DeFi LP Section -->
    <div class="bg-slate-900 border border-emerald-500/30 rounded-2xl p-5 mt-6">
      <div class="flex flex-col md:flex-row justify-between items-start md:items-center gap-3">
        <div>
          <h2 class="text-lg font-bold text-emerald-400 flex items-center gap-2">
            🤖 ระบบเฝ้ายามพอร์ตที่ 1 อัตโนมัติ 24 ชม. + สแกน Cross-Exchange Arbitrage &amp; DeFi LP
          </h2>
          <p class="text-xs text-slate-400 mt-0.5">
            ตรวจเรตติดลบทุก 15 นาที (สั่ง Auto-Unwind ปิดรวบ 2 ขาอัตโนมัติเมื่อเรตติดลบครบ 3 รอบ) + เทียบส่วนต่างดอกเบี้ยข้ามกระดาน (Binance vs OKX vs Bybit) และพูล DeFi
          </p>
        </div>
        <div class="flex items-center gap-2">
          <span id="guardStatusBadge" class="text-xs bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 px-3 py-1.5 rounded-full font-bold">
            🛡️ 24/7 Auto-Guard: กำลังตรวจสอบ...
          </span>
          <button onclick="loadYieldGuard(true)" class="text-xs bg-slate-800 hover:bg-slate-700 px-3 py-1.5 rounded-lg">
            🔄 สแกนข้ามกระดานสด
          </button>
        </div>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-2 gap-5 mt-4">
        <div class="overflow-x-auto bg-slate-950 border border-slate-800 rounded-xl p-3">
          <div class="text-xs font-bold text-sky-300 mb-2">💱 1. ตารางส่วนต่าง Funding Rate ข้ามกระดาน (Cross-Exchange Arbitrage: เปิด Long เว็บถูก + Short เว็บแพง)</div>
          <table class="w-full text-left text-xs border-collapse">
            <thead>
              <tr class="border-b border-slate-800 text-slate-400">
                <th class="py-1.5">เหรียญ</th>
                <th class="py-1.5">เปิด Long ที่</th>
                <th class="py-1.5">เปิด Short ที่</th>
                <th class="py-1.5">APY ข้ามกระดาน</th>
                <th class="py-1.5">คำแนะนำกลยุทธ์</th>
              </tr>
            </thead>
            <tbody id="crossArbBody" class="divide-y divide-slate-800/60">
              <tr><td colspan="5" class="py-3 text-slate-500">กำลังเทียบเรต Binance vs OKX vs Bybit...</td></tr>
            </tbody>
          </table>
        </div>

        <div class="overflow-x-auto bg-slate-950 border border-slate-800 rounded-xl p-3">
          <div class="text-xs font-bold text-amber-300 mb-2">🌐 2. สระสภาพคล่อง DeFi Gateway (Delta-Neutral LP คู่กับ Short Perp ล็อกเงินต้น)</div>
          <table class="w-full text-left text-xs border-collapse">
            <thead>
              <tr class="border-b border-slate-800 text-slate-400">
                <th class="py-1.5">เชน / โปรโตคอล</th>
                <th class="py-1.5">คู่เหรียญ LP</th>
                <th class="py-1.5">ผลตอบแทนสุทธิ (Hedged APY)</th>
                <th class="py-1.5">วิธีล็อกเงินต้น (Delta-Neutral)</th>
              </tr>
            </thead>
            <tbody id="defiPoolsBody" class="divide-y divide-slate-800/60">
              <tr><td colspan="4" class="py-3 text-slate-500">กำลังโหลดข้อมูลสระสภาพคล่อง DeFi...</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>

    <!-- Bottom Row: Port 2 Alpha-Rocket + Self-Evolving Skill Editor -->
    <div class="grid grid-cols-1 lg:grid-cols-2 gap-6 mt-6">
      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <h2 class="text-lg font-bold text-purple-400">🚀 พอร์ตที่ 2: ล่าแจ็กพอต (Freqtrade Pyramiding)</h2>
        <p class="text-xs text-slate-400 mt-1">
          ตัดขาดทุนไว -2% | เลื่อน Stop Loss บังหน้าทุนอัตโนมัติ | ทบไม้ขาขึ้นด้วยกำไรลอยตัวที่ +3%, +6%, +10%
        </p>
        <div id="alphaSignalsContainer" class="mt-4 space-y-3 text-sm"></div>
        <button onclick="saveAlphaSignals()" class="mt-4 bg-purple-600 hover:bg-purple-500 text-white font-semibold px-5 py-2.5 rounded-xl text-sm">
          💾 อัปเดตสัญญาณให้ Freqtrade
        </button>
      </div>

      <div class="bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <h2 class="text-lg font-bold text-sky-400">🧬 คัมภีร์สมอง AI (Self-Evolving Barbell Policy)</h2>
        <p class="text-xs text-slate-400 mt-1">
          กฎเหล็กที่ Grokbot ใช้บริหารทั้ง 2 พอร์ต และเขียนอัปเกรดตัวเองทุกเที่ยงคืน
        </p>
        <textarea id="skillContent" rows="9" class="w-full mt-3 bg-slate-950 border border-slate-800 rounded-xl p-3 font-mono text-xs text-slate-200"></textarea>
        <button onclick="saveSkill()" class="mt-3 bg-sky-600 hover:bg-sky-500 text-white font-semibold px-5 py-2 rounded-xl text-sm">
          💾 บันทึกกฎสมอง AI
        </button>
      </div>
    </div>

    <!-- US ETF Barbell & Covered Call + Macro Shield Section -->
    <div class="bg-slate-900 border border-amber-500/30 rounded-2xl p-5 mt-6">
      <div class="flex flex-col md:flex-row justify-between items-start md:items-center gap-3">
        <div>
          <h2 class="text-lg font-bold text-amber-400 flex items-center gap-2">
            🏛️ พอร์ต ETF สหรัฐฯ & ทองคำ (US ETF Shield + Covered Call + ETF 3x Breakout)
          </h2>
          <p class="text-xs text-slate-400 mt-0.5">
            ปกป้องเงินต้นด้วยระบบสลับสินทรัพย์อัตโนมัติ (SPY / QQQ / ทองคำ GLD / พันธบัตรสหรัฐฯ SGOV กินดอก ~5%/ปี) + คำนวณราคาขาย Covered Call ปลอดภัย + ดักสัญญาณซิ่ง TQQQ/SOXL
          </p>
        </div>
        <div class="flex items-center gap-2">
          <span id="etfRegimeBadge" class="text-xs bg-amber-500/20 text-amber-300 border border-amber-500/40 px-3 py-1.5 rounded-full font-bold">
            กำลังเช็คสภาวะตลาดโลก (VIX & SMA200)...
          </span>
          <button onclick="loadETFBarbell()" class="text-xs bg-slate-800 hover:bg-slate-700 px-3 py-1.5 rounded-lg">
            🔄 สแกน ETF สด
          </button>
        </div>
      </div>

      <div class="grid grid-cols-1 lg:grid-cols-3 gap-5 mt-4">
        <div class="lg:col-span-2 overflow-x-auto">
          <div class="text-xs font-semibold text-emerald-300 mb-2">🛡️ ฝั่งที่ 1: ETF เกราะรักษาเงินต้น + เก็บค่าเช่า Covered Call & ดอกเบี้ยพันธบัตร</div>
          <table class="w-full text-left text-xs border-collapse">
            <thead>
              <tr class="border-b border-slate-800 text-slate-400">
                <th class="py-2">ETF</th>
                <th class="py-2">ราคาล่าสุด</th>
                <th class="py-2">เส้น SMA200</th>
                <th class="py-2">เทรนด์ใหญ่</th>
                <th class="py-2">Strike ขาย Call ปลอดภัย</th>
                <th class="py-2">คำแนะนำพิทักษ์ทุน</th>
              </tr>
            </thead>
            <tbody id="etfCoreBody" class="divide-y divide-slate-800/60">
              <tr><td colspan="6" class="py-3 text-slate-500">กำลังดึงข้อมูล ETF สหรัฐฯ สดจากตลาด...</td></tr>
            </tbody>
          </table>
        </div>

        <div class="bg-slate-950 border border-slate-800 rounded-xl p-4">
          <div class="text-xs font-semibold text-purple-300 mb-2">🚀 ฝั่งที่ 2: ETF ล่าแจ็กพอต (3x Leveraged Breakout)</div>
          <div id="etfAlphaBox" class="space-y-2 text-xs text-slate-300">กำลังสแกน TQQQ / SOXL / IBIT...</div>

          <div class="mt-4 pt-3 border-t border-slate-800">
            <label class="block text-xs text-slate-400 mb-1">งบจัดพอร์ต ETF รวม (USD)</label>
            <div class="flex gap-2">
              <input id="etfBudget" type="number" value="1000" class="w-full bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-sm" />
              <button onclick="rebalanceETF(true)" class="bg-amber-600 hover:bg-amber-500 text-white font-bold px-3 py-1.5 rounded-lg text-xs whitespace-nowrap">
                ⚖️ คำนวณ/จัดพอร์ต ETF
              </button>
            </div>
            <div id="etfAllocResult" class="mt-2 text-xs text-emerald-300 font-mono"></div>
          </div>
        </div>
      </div>
    </div>
  </div>

  <script>
    let currentAlphaSignals = {};

    function escapeHtml(val) {
      return String(val == null ? '' : val)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
    }

    function getHeaders() {
      const pin = localStorage.getItem('quant_dashboard_pin') || '';
      return {
        'Content-Type': 'application/json',
        'X-Dashboard-Key': pin
      };
    }

    function openPinModal() {
      document.getElementById('pinInput').value = localStorage.getItem('quant_dashboard_pin') || '';
      document.getElementById('authModal').classList.remove('hidden');
    }

    function savePin() {
      const val = document.getElementById('pinInput').value.trim();
      localStorage.setItem('quant_dashboard_pin', val);
      document.getElementById('authModal').classList.add('hidden');
      loadOverview();
      loadFundingRates();
    }

    async function apiFetch(url, options = {}) {
      options.headers = Object.assign({}, getHeaders(), options.headers || {});
      const res = await fetch(url, options);
      if (res.status === 401) {
        openPinModal();
        throw new Error('Unauthorized');
      }
      return res;
    }

    function showToast(msg) {
      const el = document.getElementById('toast');
      el.textContent = msg;
      el.classList.remove('hidden');
      setTimeout(() => el.classList.add('hidden'), 4000);
    }

    async function loadOverview() {
      try {
        const res = await apiFetch('/api/overview');
        const data = await res.json();

        document.getElementById('haltBanner').classList.toggle('hidden', !data.halted);
        document.getElementById('resumeBtn').classList.toggle('hidden', !data.halted);

        document.getElementById('keyExchange').value = data.keys_status.exchange || 'binance';
        document.getElementById('maskedYieldKey').textContent = data.keys_status.yield_key_masked;
        document.getElementById('maskedAlphaKey').textContent = data.keys_status.alpha_key_masked;
        if (document.getElementById('maskedAlpacaKey')) {
          document.getElementById('maskedAlpacaKey').textContent = data.keys_status.alpaca_key_masked || 'ยังไม่ได้ตั้งค่า';
        }
        if (data.keys_status.ntfy_topic && !document.getElementById('ntfyTopic').value) {
          document.getElementById('ntfyTopic').value = data.keys_status.ntfy_topic;
        }

        const yc = data.yield_config;
        document.getElementById('stYieldMode').textContent = yc.dry_run
          ? '🛡️ โหมดจำลอง (Dry-Run)'
          : '🔥 โหมดเงินจริง (LIVE)';
        document.getElementById('yNotional').value = yc.total_notional_usdt || 1000;
        document.getElementById('ySlices').value = yc.twap_slices || 5;
        document.getElementById('yDryRun').value = String(yc.dry_run);

        document.getElementById('stMem').textContent = `บทเรียนสะสม: ${data.components.memory_files_count} ไฟล์`;

        const logBox = document.getElementById('yieldLogsBox');
        if (data.yield_logs && data.yield_logs.length > 0) {
          logBox.innerHTML = data.yield_logs.map(l =>
            `<div><span class="text-slate-500">[${escapeHtml((l.timestamp || '').slice(11, 19))}]</span> <span class="text-emerald-400">${escapeHtml(l.status)}</span>: ${escapeHtml(l.message)}</div>`
          ).join('');
        }

        currentAlphaSignals = data.alpha_signals || {};
        const container = document.getElementById('alphaSignalsContainer');
        container.innerHTML = Object.entries(currentAlphaSignals).map(([pair, info]) => `
          <div class="flex items-center justify-between bg-slate-950 border border-slate-800 rounded-xl px-4 py-2.5">
            <div>
              <div class="font-bold text-white">${escapeHtml(pair)}</div>
              <div class="text-xs text-slate-400">${escapeHtml(info.reason || '')}</div>
            </div>
            <select data-pair="${escapeHtml(pair)}" class="alpha-bias-select bg-slate-900 border border-slate-700 rounded-lg px-3 py-1.5 text-xs">
              <option value="long" ${info.bias === 'long' ? 'selected' : ''}>🟢 Long (ล่าขาขึ้น)</option>
              <option value="short" ${info.bias === 'short' ? 'selected' : ''}>🔴 Short (ล่าขาลง)</option>
              <option value="neutral" ${info.bias === 'neutral' ? 'selected' : ''}>⚪ Neutral (ชะลอ)</option>
            </select>
          </div>
        `).join('');

        document.getElementById('skillContent').value = data.skill_content || '';

        if (data.risk_governor) {
          const rg = data.risk_governor;
          currentRiskGov = rg;
          document.getElementById('govTargetPct').value = rg.daily_profit_target_pct ?? 1.5;
          document.getElementById('govMaxLossPct').value = rg.daily_max_loss_pct ?? 1.5;
          document.getElementById('govBreakevenPct').value = rg.auto_breakeven_trigger_pct ?? 1.2;
          document.getElementById('govOnTarget').value = rg.on_target_reached || 'house_money_trailing';
          highlightRiskMode(rg.risk_mode || 'balanced');
          updateDashboardCharts(rg);
        }
      } catch (e) {}
    }

    let currentRiskGov = {
      risk_mode: 'balanced',
      port1_ratio_pct: 85,
      port2_ratio_pct: 15,
      max_pyramiding_levels: 2,
      stake_multiplier: 1.0,
      principal_protection_house_money_only: false
    };

    function highlightRiskMode(mode) {
      currentRiskGov.risk_mode = mode;
      const names = {
        conservative: '🐢 รักษาเงินต้น 100% (CONSERVATIVE)',
        balanced: '⚖️ สมดุล (BALANCED)',
        aggressive: '🚀 ล่าแจ็กพอต (AGGRESSIVE)',
        custom: '🎛️ กำหนดเอง (CUSTOM)'
      };
      document.getElementById('govBadge').textContent = 'โหมดปัจจุบัน: ' + (names[mode] || mode);
      document.querySelectorAll('.risk-mode-btn').forEach(btn => {
        btn.classList.remove('ring-2', 'ring-indigo-400', 'bg-indigo-950/40');
      });
      const activeBtn = document.getElementById('btnMode_' + mode);
      if (activeBtn) {
        activeBtn.classList.add('ring-2', 'ring-indigo-400', 'bg-indigo-950/40');
      }
    }

    function selectRiskPreset(mode) {
      highlightRiskMode(mode);
      if (mode === 'conservative') {
        document.getElementById('govTargetPct').value = 0.6;
        document.getElementById('govMaxLossPct').value = 0.5;
        document.getElementById('govBreakevenPct').value = 0.8;
        document.getElementById('govOnTarget').value = 'lock_and_rest';
        currentRiskGov = Object.assign(currentRiskGov, {
          risk_mode: 'conservative',
          port1_ratio_pct: 95,
          port2_ratio_pct: 5,
          max_pyramiding_levels: 1,
          stake_multiplier: 0.5,
          principal_protection_house_money_only: true
        });
      } else if (mode === 'balanced') {
        document.getElementById('govTargetPct').value = 1.5;
        document.getElementById('govMaxLossPct').value = 1.5;
        document.getElementById('govBreakevenPct').value = 1.2;
        document.getElementById('govOnTarget').value = 'house_money_trailing';
        currentRiskGov = Object.assign(currentRiskGov, {
          risk_mode: 'balanced',
          port1_ratio_pct: 85,
          port2_ratio_pct: 15,
          max_pyramiding_levels: 2,
          stake_multiplier: 1.0,
          principal_protection_house_money_only: false
        });
      } else if (mode === 'aggressive') {
        document.getElementById('govTargetPct').value = 3.5;
        document.getElementById('govMaxLossPct').value = 3.0;
        document.getElementById('govBreakevenPct').value = 1.5;
        document.getElementById('govOnTarget').value = 'house_money_trailing';
        currentRiskGov = Object.assign(currentRiskGov, {
          risk_mode: 'aggressive',
          port1_ratio_pct: 75,
          port2_ratio_pct: 25,
          max_pyramiding_levels: 3,
          stake_multiplier: 1.5,
          principal_protection_house_money_only: false
        });
      }
      updateDashboardCharts(Object.assign({}, currentRiskGov, {
        daily_profit_target_pct: parseFloat(document.getElementById('govTargetPct').value || '1.5'),
        daily_max_loss_pct: parseFloat(document.getElementById('govMaxLossPct').value || '1.5'),
        auto_breakeven_trigger_pct: parseFloat(document.getElementById('govBreakevenPct').value || '1.2'),
      }));
    }

    async function saveRiskGovernor() {
      const payload = Object.assign({}, currentRiskGov, {
        daily_profit_target_pct: parseFloat(document.getElementById('govTargetPct').value || '1.5'),
        daily_max_loss_pct: parseFloat(document.getElementById('govMaxLossPct').value || '1.5'),
        auto_breakeven_trigger_pct: parseFloat(document.getElementById('govBreakevenPct').value || '1.2'),
        on_target_reached: document.getElementById('govOnTarget').value
      });
      const res = await apiFetch('/api/risk-governor', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
      const out = await res.json();
      showToast(out.message);
      loadOverview();
    }

    async function loadFundingRates() {
      try {
        const tbody = document.getElementById('fundingTableBody');
        tbody.innerHTML = '<tr><td colspan="6" class="py-3 text-slate-400">กำลังดึงเรต Funding Rate ล่าสุด...</td></tr>';
        const res = await apiFetch('/api/funding-rates');
        const data = await res.json();
        if (!data.rates || data.rates.length === 0) {
          tbody.innerHTML = '<tr><td colspan="6" class="py-3 text-amber-400">ไม่สามารถดึงข้อมูลได้ชั่วคราว</td></tr>';
          return;
        }
        tbody.innerHTML = data.rates.map(r => {
          if (r.error) return `<tr><td class="py-2">${r.symbol}</td><td colspan="5" class="text-red-400">${r.error}</td></tr>`;
          return `
            <tr>
              <td class="py-2 font-bold text-white">${r.symbol}</td>
              <td class="py-2">$${r.mark_price}</td>
              <td class="py-2 ${r.rate_8h_pct >= 0 ? 'text-emerald-400' : 'text-red-400'}">${r.rate_8h_pct}%</td>
              <td class="py-2 font-bold ${r.apy_pct >= 10 ? 'text-emerald-300' : 'text-slate-200'}">${r.apy_pct}% / ปี</td>
              <td class="py-2">${r.breakeven_days ? r.breakeven_days + ' วัน' : '-'}</td>
              <td class="py-2">${r.verdict}</td>
            </tr>
          `;
        }).join('');
      } catch (e) {}
    }

    async function saveKeys() {
      const payload = {
        exchange: document.getElementById('keyExchange').value,
        yield_api_key: document.getElementById('yieldKey').value,
        yield_api_secret: document.getElementById('yieldSecret').value,
        alpha_api_key: document.getElementById('alphaKey').value,
        alpha_api_secret: document.getElementById('alphaSecret').value,
        alpaca_api_key: document.getElementById('alpacaKey') ? document.getElementById('alpacaKey').value : '',
        alpaca_api_secret: document.getElementById('alpacaSecret') ? document.getElementById('alpacaSecret').value : '',
        ntfy_topic: document.getElementById('ntfyTopic').value,
      };
      const res = await apiFetch('/api/keys', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
      const out = await res.json();
      document.getElementById('yieldKey').value = '';
      document.getElementById('yieldSecret').value = '';
      document.getElementById('alphaKey').value = '';
      document.getElementById('alphaSecret').value = '';
      if (document.getElementById('alpacaKey')) document.getElementById('alpacaKey').value = '';
      if (document.getElementById('alpacaSecret')) document.getElementById('alpacaSecret').value = '';
      showToast(out.message);
      loadOverview();
    }

    async function saveYieldConfig(runNow, actionType = 'open') {
      const [spot, perp] = document.getElementById('ySymbol').value.split('|');
      const payload = {
        exchange: document.getElementById('keyExchange').value,
        action: actionType,
        symbol_spot: spot,
        symbol_perp: perp,
        total_notional_usdt: parseFloat(document.getElementById('yNotional').value || '1000'),
        twap_slices: parseInt(document.getElementById('ySlices').value || '5'),
        interval_sec: 5,
        dry_run: document.getElementById('yDryRun').value === 'true',
        run_now: runNow
      };
      const res = await apiFetch('/api/yield-config', {
        method: 'POST',
        body: JSON.stringify(payload)
      });
      const out = await res.json();
      showToast(out.message || out.detail);
      setTimeout(loadOverview, 1500);
    }

    async function saveAlphaSignals() {
      document.querySelectorAll('.alpha-bias-select').forEach(sel => {
        const pair = sel.getAttribute('data-pair');
        if (currentAlphaSignals[pair]) {
          currentAlphaSignals[pair].bias = sel.value;
          currentAlphaSignals[pair].reason = 'Updated via Master Dashboard';
        }
      });
      const res = await apiFetch('/api/alpha-signals', {
        method: 'POST',
        body: JSON.stringify({signals: currentAlphaSignals})
      });
      const out = await res.json();
      showToast(out.message);
    }

    async function saveSkill() {
      const content = document.getElementById('skillContent').value;
      const res = await apiFetch('/api/skill', {
        method: 'POST',
        body: JSON.stringify({content})
      });
      const out = await res.json();
      showToast(out.message);
    }

    async function triggerHalt(enable) {
      const res = await apiFetch(`/api/halt?enable=${enable}`, {method: 'POST'});
      const out = await res.json();
      showToast(out.message);
      loadOverview();
    }

    async function loadETFBarbell() {
      try {
        const res = await apiFetch('/api/etf-barbell');
        const out = await res.json();
        if (out.status !== 'ok' || !out.data) return;
        const d = out.data;
        document.getElementById('etfRegimeBadge').textContent = `${d.macro_regime} | VIX: ${d.vix}`;
        const tbody = document.getElementById('etfCoreBody');
        tbody.innerHTML = (d.core_etfs || []).map(c => {
          if (c.error) return `<tr><td class="py-2 font-bold">${c.symbol}</td><td colspan="5" class="text-red-400">${c.error}</td></tr>`;
          return `
            <tr>
              <td class="py-2 font-bold text-white">${c.symbol}</td>
              <td class="py-2">$${c.price}</td>
              <td class="py-2 text-slate-400">$${c.sma200}</td>
              <td class="py-2">${c.trend}</td>
              <td class="py-2 font-mono text-amber-300">${c.safe_call_strike ? '$' + c.safe_call_strike : '-'}</td>
              <td class="py-2">${c.verdict}</td>
            </tr>
          `;
        }).join('');

        const alphaBox = document.getElementById('etfAlphaBox');
        alphaBox.innerHTML = (d.alpha_etfs || []).map(a => {
          if (a.error) return `<div>${a.symbol}: ${a.error}</div>`;
          return `
            <div class="p-2.5 bg-slate-900 rounded-lg border border-slate-800 flex justify-between items-center">
              <div>
                <span class="font-bold text-white">${a.symbol}</span> <span class="text-slate-400">$${a.price}</span>
                <div class="text-[11px] text-slate-400">SL -2%: $${a.stop_loss_2pct} | เลื่อนบังทุน: $${a.breakeven_trigger}</div>
              </div>
              <span class="font-semibold">${a.signal}</span>
            </div>
          `;
        }).join('');
      } catch (e) {}
    }

    async function rebalanceETF(dryRun) {
      const budget = parseFloat(document.getElementById('etfBudget').value || '1000');
      const res = await apiFetch('/api/etf-rebalance', {
        method: 'POST',
        body: JSON.stringify({total_budget_usd: budget, dry_run: dryRun})
      });
      const out = await res.json();
      showToast(out.message || 'คำนวณสัดส่วน ETF สำเร็จ');
      if (out.orders) {
        document.getElementById('etfAllocResult').innerHTML = out.orders
          .map(o => `${o.symbol}: $${o.usd} (${o.pct || ''}%)`)
          .join(' | ');
      }
    }

    let dailyChartInstance = null;
    let allocChartInstance = null;

    function loadTVChart(symbol = 'BINANCE:BTCUSDT') {
      const container = document.getElementById('tv_chart_container');
      if (!container || typeof TradingView === 'undefined') return;
      container.innerHTML = '';
      new TradingView.widget({
        autosize: true,
        symbol: symbol,
        interval: '15',
        timezone: 'Asia/Bangkok',
        theme: 'dark',
        style: '1',
        locale: 'th_TH',
        enable_publishing: false,
        hide_top_toolbar: false,
        save_image: false,
        container_id: 'tv_chart_container',
        studies: ['MASimple@tv-basicstudies', 'Volume@tv-basicstudies']
      });
    }

    function updateDashboardCharts(rg) {
      if (typeof Chart === 'undefined') return;
      const targetPct = parseFloat(rg.daily_profit_target_pct ?? 1.5);
      const maxLossPct = -Math.abs(parseFloat(rg.daily_max_loss_pct ?? 1.5));
      const currentPnl = parseFloat(rg.current_daily_pnl_pct ?? 0.0);
      const breakevenPct = parseFloat(rg.auto_breakeven_trigger_pct ?? 1.2);

      const ctxDaily = document.getElementById('dailyTargetChart');
      if (ctxDaily) {
        if (dailyChartInstance) dailyChartInstance.destroy();
        dailyChartInstance = new Chart(ctxDaily, {
          type: 'bar',
          data: {
            labels: ['🛑 ลิมิตห้ามลบเกิน', '📈 กำไรวันนี้', '🛡️ จุดเลื่อน SL บังทุน', '🎯 เป้ากำไรวันนี้'],
            datasets: [{
              label: '% รายวัน',
              data: [maxLossPct, currentPnl, breakevenPct, targetPct],
              backgroundColor: ['#ef4444', currentPnl >= 0 ? '#10b981' : '#f97316', '#38bdf8', '#a855f7'],
              borderRadius: 6
            }]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
              y: { ticks: { color: '#94a3b8' }, grid: { color: '#1e293b' } },
              x: { ticks: { color: '#cbd5e1', font: { size: 10 } }, grid: { display: false } }
            }
          }
        });
      }

      const ctxAlloc = document.getElementById('allocationChart');
      if (ctxAlloc) {
        const p1 = parseInt(rg.port1_ratio_pct ?? 85);
        const p2 = parseInt(rg.port2_ratio_pct ?? 15);
        if (allocChartInstance) allocChartInstance.destroy();
        allocChartInstance = new Chart(ctxAlloc, {
          type: 'doughnut',
          data: {
            labels: [`🛡️ พอร์ตที่ 1 เก็บค่าเช่า (${p1}%)`, `🚀 พอร์ตที่ 2 ล่าแจ็กพอต (${p2}%)`],
            datasets: [{
              data: [p1, p2],
              backgroundColor: ['#10b981', '#a855f7'],
              borderColor: '#0f172a',
              borderWidth: 2
            }]
          },
          options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
              legend: { position: 'right', labels: { color: '#e2e8f0', font: { size: 11 } } }
            }
          }
        });
      }
    }

    let currentDemoMode = true;
    let threeScene = null, threeCamera = null, threeRenderer = null, threeGroup = null, threeBars = [];

    function initThreeHologram() {
      const container = document.getElementById('threeReportContainer');
      if (!container || typeof THREE === 'undefined' || threeRenderer) return;
      const w = container.clientWidth || 320;
      const h = container.clientHeight || 240;

      threeScene = new THREE.Scene();
      threeCamera = new THREE.PerspectiveCamera(42, w / h, 0.1, 1000);
      threeCamera.position.set(0, 3.2, 6.8);
      threeCamera.lookAt(0, 0.6, 0);

      threeRenderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
      threeRenderer.setSize(w, h);
      threeRenderer.setPixelRatio(window.devicePixelRatio || 1);
      container.appendChild(threeRenderer.domElement);

      const ambient = new THREE.AmbientLight(0xffffff, 0.7);
      threeScene.add(ambient);
      const dirLight = new THREE.DirectionalLight(0x38bdf8, 1.4);
      dirLight.position.set(5, 8, 6);
      threeScene.add(dirLight);

      threeGroup = new THREE.Group();
      threeScene.add(threeGroup);

      // แท่นฐานโฮโลแกรมเรืองแสง
      const baseGeo = new THREE.CylinderGeometry(2.6, 2.8, 0.18, 36);
      const baseMat = new THREE.MeshPhongMaterial({ color: 0x0f172a, emissive: 0x064e3b, shininess: 90 });
      const baseMesh = new THREE.Mesh(baseGeo, baseMat);
      baseMesh.position.y = -0.6;
      threeGroup.add(baseMesh);

      const ringGeo = new THREE.TorusGeometry(2.7, 0.04, 16, 64);
      const ringMat = new THREE.MeshBasicMaterial({ color: 0x10b981 });
      const ringMesh = new THREE.Mesh(ringGeo, ringMat);
      ringMesh.rotation.x = Math.PI / 2;
      ringMesh.position.y = -0.5;
      threeGroup.add(ringMesh);

      // เสา 3 มิติ 4 ต้น: [กำไรรวม, ขาดทุนรวม, กำไรสุทธิ, เป้ารายวัน]
      const colors = [0x10b981, 0xef4444, 0x38bdf8, 0xa855f7];
      const xs = [-1.5, -0.5, 0.5, 1.5];
      threeBars = colors.map((col, idx) => {
        const geo = new THREE.BoxGeometry(0.55, 1.0, 0.55);
        const mat = new THREE.MeshPhongMaterial({ color: col, emissive: col, emissiveIntensity: 0.28, shininess: 100 });
        const mesh = new THREE.Mesh(geo, mat);
        mesh.position.set(xs[idx], 0, 0);
        threeGroup.add(mesh);
        return mesh;
      });

      // หมุนด้วยเมาส์หรือนิ้วบนมือถือได้
      let isDragging = false, prevX = 0;
      container.addEventListener('pointerdown', e => { isDragging = true; prevX = e.clientX; });
      window.addEventListener('pointerup', () => { isDragging = false; });
      window.addEventListener('pointermove', e => {
        if (!isDragging) return;
        const dx = e.clientX - prevX;
        prevX = e.clientX;
        threeGroup.rotation.y += dx * 0.012;
      });

      function animate() {
        requestAnimationFrame(animate);
        if (!isDragging && threeGroup) {
          threeGroup.rotation.y += 0.0045;
        }
        threeRenderer.render(threeScene, threeCamera);
      }
      animate();
    }

    function updateThreeHologramHeights(rep) {
      initThreeHologram();
      if (!threeBars || threeBars.length < 4) return;
      const vals = [
        Math.max(Math.abs(rep.gross_profit_pct || 0.2) + Math.abs(rep.yield_income_pct || 0), 0.15),
        Math.max(Math.abs(rep.gross_loss_pct || 0.1), 0.15),
        Math.max(Math.abs(rep.net_pnl_pct || 0.2), 0.15),
        Math.max(Math.abs(rep.target_pct || 1.5), 0.15)
      ];
      const maxVal = Math.max(...vals, 2.0);
      vals.forEach((v, i) => {
        const h = Math.max((v / maxVal) * 2.4, 0.2);
        threeBars[i].scale.y = h;
        threeBars[i].position.y = -0.5 + h / 2;
      });
    }

    async function loadDailyReport(demo = currentDemoMode) {
      currentDemoMode = demo;
      try {
        const res = await apiFetch(`/api/daily-report?demo=${demo}`);
        const rep = await res.json();
        document.getElementById('repDateBadge').textContent = `${rep.date} ${rep.is_demo ? '(โหมดตัวอย่าง 3D)' : '(พอร์ตจริง)'}`;
        document.getElementById('repGrossWinPct').textContent = `+${(rep.gross_profit_pct + rep.yield_income_pct).toFixed(2)}%`;
        document.getElementById('repGrossWinUsd').textContent = `+$${(rep.gross_profit_usd + rep.yield_income_usd).toFixed(2)} USD`;
        document.getElementById('repYieldInfo').textContent = `🛡️ ดอกเบี้ยเช่าพอร์ต 1: +$${rep.yield_income_usd} (+${rep.yield_income_pct}%)`;

        document.getElementById('repGrossLossPct').textContent = `${rep.gross_loss_pct.toFixed(2)}%`;
        document.getElementById('repGrossLossUsd').textContent = `$${rep.gross_loss_usd.toFixed(2)} USD`;

        const sign = rep.net_pnl_pct >= 0 ? '+' : '';
        document.getElementById('repNetPnlPct').textContent = `${sign}${rep.net_pnl_pct.toFixed(2)}%`;
        document.getElementById('repNetPnlUsd').textContent = `${sign}$${rep.net_pnl_usd.toFixed(2)} USD`;
        document.getElementById('repProgressText').textContent = `${rep.target_progress_pct}%`;
        document.getElementById('repProgressBar').style.width = `${Math.min(rep.target_progress_pct, 100)}%`;

        document.getElementById('repWinRate').textContent = `${rep.win_rate_pct}%`;
        document.getElementById('repWinLossCount').textContent = `ชนะ ${rep.win_count} ไม้ | แพ้ ${rep.loss_count} ไม้`;
        document.getElementById('repBreakevenSaved').textContent = `🛡️ เลื่อน SL บังทุนสำเร็จ: ${rep.breakeven_saved_count} ไม้`;

        updateThreeHologramHeights(rep);
      } catch (e) {}
    }

    async function sendReportToMobile() {
      const res = await apiFetch(`/api/daily-report/notify?demo=${currentDemoMode}`, { method: 'POST' });
      const out = await res.json();
      showToast(out.message);
    }

    async function loadYieldGuard(refresh = false) {
      try {
        const res = await apiFetch(`/api/yield-guard?refresh=${refresh}`);
        const out = await res.json();
        if (out.status !== 'ok' || !out.data) return;
        const d = out.data;
        document.getElementById('guardStatusBadge').textContent = `🛡️ 24/7 Auto-Guard (${d.active_pair}): ${d.guard_status}`;

        const arbBody = document.getElementById('crossArbBody');
        arbBody.innerHTML = (d.cross_exchange_arb || []).map(item => `
          <tr>
            <td class="py-2 font-bold text-white">${item.symbol}</td>
            <td class="py-2 text-emerald-400 font-semibold">${item.long_exchange}</td>
            <td class="py-2 text-purple-400 font-semibold">${item.short_exchange}</td>
            <td class="py-2 font-bold text-amber-300">${item.cross_arb_apy_pct}% / ปี</td>
            <td class="py-2 text-slate-300 flex items-center justify-between gap-2">
              <span>${item.strategy_hint}</span>
              <button onclick="runCrossArb('${item.long_exchange}', '${item.short_exchange}', '${item.symbol}:USDT')" class="bg-sky-600 hover:bg-sky-500 text-white px-2.5 py-1 rounded-lg font-bold whitespace-nowrap">
                ⚡ ยิงคู่ Arbitrage
              </button>
            </td>
          </tr>
        `).join('');

        const defiBody = document.getElementById('defiPoolsBody');
        defiBody.innerHTML = (d.defi_lp_pools || []).map(p => `
          <tr>
            <td class="py-2 font-semibold text-white">${p.chain} — <span class="text-sky-300">${p.protocol}</span></td>
            <td class="py-2 font-bold text-amber-300">${p.pool}</td>
            <td class="py-2 font-extrabold text-emerald-400">+${p.net_hedged_apy_pct}% / ปี</td>
            <td class="py-2 text-slate-300">${p.hedge_action}</td>
          </tr>
        `).join('');
      } catch (e) {}
    }

    async function runCrossArb(longEx, shortEx, symPerp) {
      const notional = parseFloat(document.getElementById('yNotional').value || '1000');
      const dryRun = document.getElementById('yDryRun').value === 'true';
      const res = await apiFetch('/api/cross-exchange-arb', {
        method: 'POST',
        body: JSON.stringify({
          long_exchange_id: longEx.toLowerCase(),
          short_exchange_id: shortEx.toLowerCase(),
          symbol_perp: symPerp,
          total_notional_usdt: notional,
          slices: 3,
          dry_run: dryRun,
          action: 'open'
        })
      });
      const out = await res.json();
      showToast(out.message || 'ส่งคำสั่ง Cross-Exchange Arbitrage สำเร็จ!');
      setTimeout(loadOverview, 1000);
    }

    loadOverview();
    loadFundingRates();
    loadETFBarbell();
    loadYieldGuard(false);
    loadDailyReport(true);
    loadTVChart('BINANCE:BTCUSDT');
    setInterval(loadOverview, 8000);
  </script>
</body>
</html>
"""


@app.get("/", response_class=HTMLResponse)
def index():
    return DASHBOARD_HTML


if __name__ == "__main__":
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    port = int(os.getenv("DASHBOARD_PORT", "8800"))
    uvicorn.run(app, host=host, port=port)
