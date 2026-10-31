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
import sys
import sqlite3
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

for _root in (
    Path(__file__).resolve().parent.parent,
    Path.home() / ".vibe-trading" / "lib",
):
    if (_root / "quant_core").is_dir():
        sys.path.insert(0, str(_root))
from quant_core.state import (
    Journal,
    SafetyError,
    atomic_json,
    atomic_text,
    file_lock,
    read_json,
    state_dir,
    update_json,
    utc_now,
)
from quant_core.accounting import closed_summary, reference_capital
from quant_core.crypto import ALLOWED_EXCHANGES

app = FastAPI(title="Quant Dream Team Master Dashboard")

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
VT_HOME = state_dir()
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


def verify_access(
    request: Request, x_dashboard_key: Optional[str] = Header(default=None)
):
    expected = _get_expected_token()
    if not expected and os.getenv("DASHBOARD_ALLOW_UNAUTH_TEST") == "1":
        return True

    client_ip = request.client.host if request.client else "unknown"
    now = time.time()

    # ล้างรายการ IP ที่หมดเวลาล็อกแล้วหากตารางใหญ่เกินกำหนด (ป้องกัน Memory Exhaustion)
    if len(_FAILED_PIN_ATTEMPTS) >= MAX_TRACKED_IPS:
        expired_ips = [
            ip
            for ip, ts_list in _FAILED_PIN_ATTEMPTS.items()
            if not any(now - t < LOCKOUT_SECONDS for t in ts_list)
        ]
        for ip in expired_ips:
            _FAILED_PIN_ATTEMPTS.pop(ip, None)

    recent_fails = [
        t for t in _FAILED_PIN_ATTEMPTS.get(client_ip, []) if now - t < LOCKOUT_SECONDS
    ]
    _FAILED_PIN_ATTEMPTS[client_ip] = recent_fails

    if len(recent_fails) >= MAX_PIN_FAILURES:
        raise HTTPException(
            status_code=429,
            detail="ใส่รหัสผิดเกิน 5 ครั้ง ระบบล็อกชั่วคราว 15 นาทีเพื่อความปลอดภัย",
        )

    provided = (x_dashboard_key or "").strip()
    if not provided or not hmac.compare_digest(provided, expected):
        _FAILED_PIN_ATTEMPTS.setdefault(client_ip, []).append(now)
        raise HTTPException(
            status_code=401, detail="รหัสผ่านเข้า Dashboard ไม่ถูกต้อง กรุณาใส่รหัสผ่านที่มุมขวาบน"
        )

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
    yield_passphrase: Optional[str] = None
    alpha_passphrase: Optional[str] = None
    alpaca_base_url: Optional[str] = None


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
    request_id: Optional[str] = None


class AlphaSignalsPayload(BaseModel):
    signals: dict
    valid_for_minutes: int = Field(default=120, ge=1, le=1440)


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
    request_id: str = Field(min_length=8, max_length=80)
    total_budget_usd: float = Field(default=1000.0, gt=0.0, le=100000.0)
    dry_run: bool = True


class CrossArbPayload(BaseModel):
    request_id: str = Field(min_length=8, max_length=80)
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
        "current_daily_pnl_pct": None,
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
    try:
        config = read_json(FT_DIR / "user_data" / "config.json")
        mode = "paper" if config.get("dry_run", True) else "live"
        runtime = read_json(SIGNALS_DIR / ("alpha_risk_" + mode + ".json"))
        if (
            runtime
            and runtime.get("date") == datetime.now(timezone.utc).date().isoformat()
        ):
            age = (
                datetime.now(timezone.utc)
                - datetime.fromisoformat(runtime["updated_at"])
            ).total_seconds()
            if 0 <= age <= 120:
                default_gov.update(
                    current_daily_pnl_pct=runtime.get("current_daily_pnl_pct"),
                    risk_data_status="fresh",
                )
    except Exception:
        default_gov["risk_data_status"] = "unavailable"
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
        "BTC/USDT:USDT": {"bias": "neutral", "reason": "ยังไม่มีสัญญาณที่ยืนยัน"},
        "ETH/USDT:USDT": {"bias": "neutral", "reason": "ยังไม่มีสัญญาณที่ยืนยัน"},
        "SOL/USDT:USDT": {"bias": "neutral", "reason": "ยังไม่มีสัญญาณที่ยืนยัน"},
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
            "configured_exchanges": sorted(
                read_json(VT_HOME / "exchange_credentials.json")
            ),
            "alpaca_base_url": secrets.get(
                "ALPACA_BASE_URL", "https://paper-api.alpaca.markets"
            ),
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
            "freqtrade_installed": (
                FT_DIR / "user_data" / "strategies" / "AlphaRocketPyramiding.py"
            ).exists(),
            "memory_files_count": memory_count,
        },
        "yield_config": yield_cfg,
        "yield_logs": logs,
        "alpha_signals": alpha_signals,
        "risk_governor": _load_risk_gov(),
        "skill_content": skill_text,
    }


def _worker_module():
    for directory in (Path(__file__).resolve().parent.parent / "executors", HB_DIR):
        if (directory / "job_worker.py").exists():
            sys.path.insert(0, str(directory))
            import job_worker

            job_worker.VT_HOME = VT_HOME
            return job_worker
    raise HTTPException(
        status_code=503,
        detail="Job worker is not installed; update executors and quant_core",
    )


@app.exception_handler(SafetyError)
async def safety_error(request, exc):
    return JSONResponse(status_code=409, content={"detail": str(exc)})


def enqueue(kind, values, request_id):
    if not request_id:
        raise HTTPException(
            status_code=422,
            detail="request_id is required when submitting an execution",
        )
    worker = _worker_module()
    payload = worker.prepare_payload(kind, values)
    journal = Journal(VT_HOME)
    job = journal.create(kind, payload, request_id)
    if job["status"] != "queued":
        return job["result"] or {
            "status": job["status"],
            "job_id": job["id"],
            "message": "คำสั่งเดิมอยู่ระหว่างดำเนินการ",
        }
    with file_lock("dispatch:" + job["id"], VT_HOME):
        current = journal.get(job["id"])
        if current["status"] != "queued" or journal.context(job["id"]).get(
            "dispatched"
        ):
            return current["result"] or {
                "status": current["status"],
                "job_id": job["id"],
                "message": "คำสั่งเดิมถูกส่งให้ worker แล้ว",
            }
        journal.context(job["id"], {"dispatched": True})
        script = Path(worker.__file__)
        interpreter = VT_DIR / ".venv" / "bin" / "python"
        env = {**os.environ, "QUANT_STATE_DIR": str(VT_HOME)}
        try:
            subprocess.Popen(
                [
                    str(interpreter) if interpreter.exists() else sys.executable,
                    str(script),
                    job["id"],
                ],
                env=env,
                start_new_session=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            return journal.finish(
                job["id"],
                "blocked",
                message="Worker could not start; no broker request was sent",
            )
    return {
        "status": "queued",
        "job_id": job["id"],
        "message": "รับงานแล้ว — ดูผลยืนยันและเหตุผลในทะเบียนคำสั่ง",
    }


@app.get("/api/jobs", dependencies=[Depends(verify_access)])
def jobs():
    journal = Journal(VT_HOME)
    return {
        "jobs": [
            {**job, "orders": journal.orders(job["id"])} for job in journal.recent()
        ]
    }


@app.post("/api/jobs/{job_id}/reconcile", dependencies=[Depends(verify_access)])
def reconcile_job(job_id: str):
    return _worker_module().reconcile(job_id)


@app.get("/api/portfolio", dependencies=[Depends(verify_access)])
def portfolio(mode: str = "paper", scope: str = "alpha"):
    if mode not in {"paper", "live"} or scope not in {"alpha", "etf", "yield"}:
        raise HTTPException(status_code=422, detail="Invalid portfolio")
    history = Journal(VT_HOME).history(mode, scope)
    latest = history[-1] if history else None
    fresh = False
    if latest:
        fresh = (
            0
            <= (
                datetime.now(timezone.utc)
                - datetime.fromisoformat(latest["updated_at"])
            ).total_seconds()
            <= 120
        )
    return {
        "mode": mode,
        "scope": scope,
        "history": history,
        "latest": latest,
        "data_status": "fresh" if fresh else "stale" if latest else "unavailable",
        "coverage": "Observed snapshots only; no reconstructed history",
    }


@app.get("/api/funding-rates", dependencies=[Depends(verify_access)])
def get_live_funding_rates():
    _worker_module()
    from yield_auto_guard_daemon import funding_quote

    results = []
    for symbol in ("BTC/USDT:USDT", "ETH/USDT:USDT", "SOL/USDT:USDT", "BNB/USDT:USDT"):
        try:
            quote = funding_quote("binance", symbol)
            hours = quote["interval_hours"]
            daily = quote["rate_pct"] * 24 / hours if hours else None
            results.append(
                {
                    "symbol": symbol.replace(":USDT", ""),
                    "mark_price": None,
                    "rate_8h_pct": quote["rate_pct"] if hours == 8 else None,
                    "rate_pct": quote["rate_pct"],
                    "interval_hours": hours,
                    "daily_pct": daily,
                    "apy_pct": daily * 365 if daily is not None else None,
                    "breakeven_days": None,
                    "verdict": "อัตราคาดการณ์ก่อนค่าธรรมเนียม"
                    if hours
                    else "ไม่ทราบช่วง Funding",
                    "updated_at": quote["observed_at"],
                }
            )
        except Exception as exc:
            results.append(
                {"symbol": symbol, "error": "ข้อมูลไม่พร้อม: " + type(exc).__name__}
            )
    return {"status": "ok", "rates": results}


@app.post("/api/keys", dependencies=[Depends(verify_access)])
def save_keys(payload: KeysPayload):
    exchange = payload.exchange.strip().lower()
    if exchange not in ALLOWED_EXCHANGES:
        raise HTTPException(status_code=400, detail="Unsupported exchange")
    with file_lock("broker-credentials", VT_HOME):
        with Journal(VT_HOME).db() as db:
            if db.execute(
                "SELECT 1 FROM holds UNION ALL SELECT 1 FROM jobs WHERE status IN ('queued','running','needs_reconciliation','awaiting_fills') LIMIT 1"
            ).fetchone():
                raise HTTPException(
                    status_code=409,
                    detail="Reconcile active jobs before changing credentials",
                )
        current = _read_secrets()
        mapping = read_json(VT_HOME / "exchange_credentials.json")
        saved = mapping.get(exchange, {})
        for field, key in (
            ("yield_api_key", "api_key"),
            ("yield_api_secret", "api_secret"),
            ("yield_passphrase", "password"),
        ):
            value = getattr(payload, field)
            if value:
                saved[key] = _sanitize_secret_val(value, field)
        if bool(saved.get("api_key")) != bool(saved.get("api_secret")):
            raise HTTPException(
                status_code=422, detail="Enter both key and secret for this exchange"
            )
        if (
            saved.get("api_key")
            and exchange in {"okx", "bitget", "kucoin"}
            and not saved.get("password")
        ):
            raise HTTPException(
                status_code=422, detail="This exchange requires an API passphrase"
            )
        if saved:
            mapping[exchange] = saved
        # Alpha credentials are independent: never copy a Yield key into Alpha.
        if bool(payload.alpha_api_key) != bool(payload.alpha_api_secret):
            raise HTTPException(
                status_code=422, detail="Enter both Alpha key and secret"
            )
        for field, key in (
            ("alpaca_api_key", "ALPACA_API_KEY"),
            ("alpaca_api_secret", "ALPACA_API_SECRET"),
            ("ntfy_topic", "NTFY_TOPIC"),
        ):
            value = getattr(payload, field)
            if value is not None and (value or field == "ntfy_topic"):
                current[key] = _sanitize_secret_val(value, field)
        topic = current.get("NTFY_TOPIC", "")
        if topic and not SAFE_NTFY_RE.fullmatch(topic):
            raise HTTPException(status_code=400, detail="Invalid ntfy topic")
        if payload.alpaca_base_url:
            if payload.alpaca_base_url not in {
                "https://paper-api.alpaca.markets",
                "https://api.alpaca.markets",
            }:
                raise HTTPException(status_code=422, detail="Invalid Alpaca endpoint")
            current["ALPACA_BASE_URL"] = payload.alpaca_base_url
        if payload.alpha_api_key:
            if exchange in {"okx", "bitget", "kucoin"} and not payload.alpha_passphrase:
                raise HTTPException(
                    status_code=422, detail="Alpha API passphrase is required"
                )
            if payload.alpha_api_key == saved.get("api_key"):
                raise HTTPException(
                    status_code=422,
                    detail="Use a separate account/key for Alpha and Yield",
                )
            current.update(
                ALPHA_API_KEY=_sanitize_secret_val(payload.alpha_api_key),
                ALPHA_API_SECRET=_sanitize_secret_val(payload.alpha_api_secret),
                ALPHA_EXCHANGE=exchange,
                ALPHA_PASSPHRASE=_sanitize_secret_val(payload.alpha_passphrase or ""),
            )
            path = FT_DIR / "user_data" / "config.json"
            if path.exists():
                with file_lock(str(path), VT_HOME):
                    cfg = read_json(path)
                    cfg.setdefault("exchange", {}).update(
                        name=exchange,
                        key=current["ALPHA_API_KEY"],
                        secret=current["ALPHA_API_SECRET"],
                        password=current["ALPHA_PASSPHRASE"],
                    )
                    atomic_json(path, cfg)
        current.update(
            BROKER_EXCHANGE=exchange,
            YIELD_API_KEY=saved.get("api_key", ""),
            YIELD_API_SECRET=saved.get("api_secret", ""),
        )
        atomic_json(VT_HOME / "exchange_credentials.json", mapping)
        atomic_text(
            SECRETS_FILE,
            "".join(
                f'export {key}="{_sanitize_secret_val(str(value), key)}"\n'
                for key, value in current.items()
            ),
        )
    return {
        "status": "ok",
        "message": "บันทึก credentials แยกตาม exchange แล้ว; Alpha ใช้ค่าใหม่เมื่อ restart Freqtrade",
    }


@app.post("/api/yield-config", dependencies=[Depends(verify_access)])
def update_yield_config(payload: YieldConfigPayload):
    exchange = payload.exchange.strip().lower()
    if exchange not in ALLOWED_EXCHANGES:
        raise HTTPException(status_code=400, detail=f"ไม่รองรับกระดานเทรด '{exchange}'")

    if HALT_FILE.exists() and not payload.dry_run and payload.action == "open":
        raise HTTPException(
            status_code=400,
            detail="ระบบติดสถานะ HALT (หยุดฉุกเฉิน) กรุณาปลดล็อกก่อนรันโหมดเงินจริง",
        )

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
    if payload.action not in {"open", "close"}:
        raise HTTPException(status_code=422, detail="Invalid action")
    atomic_json(YIELD_TARGET_FILE, cfg)

    if payload.run_now:
        return enqueue(
            "delta",
            dict(
                exchange_id=exchange,
                symbol_spot=payload.symbol_spot,
                symbol_perp=payload.symbol_perp,
                total_notional_usdt=payload.total_notional_usdt,
                slices=payload.twap_slices,
                interval_sec=payload.interval_sec,
                dry_run=payload.dry_run,
                action=payload.action,
            ),
            payload.request_id,
        )
    return {"status": "ok", "message": "บันทึกการตั้งค่า Yield แล้ว"}


@app.post("/api/alpha-signals", dependencies=[Depends(verify_access)])
def update_alpha_signals(payload: AlphaSignalsPayload):
    expiry = (
        datetime.now(timezone.utc) + timedelta(minutes=payload.valid_for_minutes)
    ).isoformat()
    signals = {}
    for pair, value in payload.signals.items():
        if not isinstance(value, dict) or value.get("bias") not in {
            "long",
            "short",
            "neutral",
        }:
            raise HTTPException(status_code=422, detail="Invalid signal")
        signals[pair] = {**value, "updated_at": utc_now(), "valid_until": expiry}
    atomic_json(ALPHA_SIGNAL_FILE, signals)
    return {
        "status": "ok",
        "message": "อัปเดตสัญญาณเป้าหมายให้ Freqtrade (Alpha-Rocket) เรียบร้อยแล้ว!",
    }


@app.post("/api/skill", dependencies=[Depends(verify_access)])
def update_skill(payload: SkillUpdatePayload):
    SKILL_FILE.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(SKILL_FILE, payload.content)
    return {"status": "ok", "message": "บันทึกคัมภีร์กฎ Barbell Master Policy เรียบร้อยแล้ว!"}


@app.post("/api/risk-governor", dependencies=[Depends(verify_access)])
def update_risk_governor(payload: RiskGovernorPayload):
    if payload.port1_ratio_pct + payload.port2_ratio_pct != 100:
        raise HTTPException(
            status_code=422, detail="Portfolio allocations must total 100%"
        )
    if payload.risk_mode not in {
        "conservative",
        "balanced",
        "aggressive",
        "custom",
    } or payload.on_target_reached not in {"house_money_trailing", "lock_and_rest"}:
        raise HTTPException(status_code=422, detail="Invalid risk policy")
    if payload.auto_breakeven_lock_pct >= payload.auto_breakeven_trigger_pct:
        raise HTTPException(
            status_code=422, detail="Profit lock must be below its trigger"
        )
    update_json(RISK_GOV_FILE, {**payload.model_dump(), "updated_at": utc_now()})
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
def get_yield_guard_status():
    data = read_json(SIGNALS_DIR / "yield_guard_state.json")
    return {
        "status": "ok",
        "data": data
        or {
            "data_status": "unavailable",
            "guard_status": "ยังไม่มีข้อมูลจาก daemon",
            "current_rate_8h_pct": None,
            "cross_exchange_arb": [],
            "defi_lp_pools": [],
        },
    }


@app.post("/api/yield-guard/refresh", dependencies=[Depends(verify_access)])
def refresh_yield_guard():
    _worker_module()
    from yield_auto_guard_daemon import run_guard_cycle

    return {"status": "ok", "data": run_guard_cycle(allow_execution=False)}


@app.post("/api/cross-exchange-arb", dependencies=[Depends(verify_access)])
def trigger_cross_exchange_arb(payload: CrossArbPayload):
    return enqueue(
        "cross",
        {**payload.model_dump(exclude={"request_id"}), "interval_sec": 1},
        payload.request_id,
    )


@app.post("/api/etf-rebalance", dependencies=[Depends(verify_access)])
def run_etf_rebalance(payload: ETFRebalancePayload):
    return enqueue(
        "etf", payload.model_dump(exclude={"request_id"}), payload.request_id
    )


@app.post("/api/halt", dependencies=[Depends(verify_access)])
def toggle_halt(enable: bool = True):
    if enable:
        atomic_text(HALT_FILE, utc_now())
        return {
            "status": "halted",
            "message": "หยุดเปิดและเพิ่มสถานะใหม่; งานสองขาที่เริ่มแล้วจะจัดการ hedge และยังอนุญาตคำสั่งปิด — ไม่ได้ยืนยันว่าพอร์ตปิดหมด",
        }
    HALT_FILE.unlink(missing_ok=True)
    return {
        "status": "resumed",
        "message": "ปลด HALT แล้ว; งานที่ต้องตรวจสอบและ daily risk lock ยังอยู่",
    }


@app.get("/api/daily-report", dependencies=[Depends(verify_access)])
def get_daily_report(demo: bool = False, mode: Optional[str] = None):
    config = read_json(FT_DIR / "user_data" / "config.json")
    mode = mode or ("paper" if config.get("dry_run", True) else "live")
    if mode not in {"paper", "live"}:
        raise HTTPException(status_code=422, detail="mode must be paper or live")
    policy = _load_risk_gov()
    today = datetime.now(timezone.utc).date().isoformat()
    rows = []
    sources = []
    errors = []
    capital = None
    try:
        # The other mode must not borrow the active account's capital.
        active = "paper" if config.get("dry_run", True) else "live"
        if active == mode:
            capital = reference_capital(config)
    except (SafetyError, TypeError, ValueError):
        pass
    name = "tradesv3.dryrun.sqlite" if mode == "paper" else "tradesv3.sqlite"
    candidates = [FT_DIR / "user_data" / name, FT_DIR / name]
    db_path = next((path for path in candidates if path.exists()), None)
    if db_path:
        try:
            with sqlite3.connect(db_path.as_uri() + "?mode=ro", uri=True) as db:
                rows = [
                    row[0]
                    for row in db.execute(
                        "SELECT close_profit_abs FROM trades WHERE is_open=0 AND date(close_date)=?",
                        (today,),
                    )
                ]
                # Validate before claiming the data source is usable.
                closed_summary(rows, capital)
            sources = [mode]
        except Exception:
            rows = []
            errors = ["อ่านรายการปิดจากฐานข้อมูลไม่สำเร็จ"]
    if demo:
        rows = [48.6, -8.2, 4.1]
        capital = 2000
        sources = ["demo"]
        errors = []
    result = closed_summary(rows, capital)
    target = policy["daily_profit_target_pct"]
    progress = (
        min(150, max(0, result["net_pnl_pct"] / target * 100))
        if result["net_pnl_pct"] is not None
        else None
    )
    return {
        **result,
        "date": today,
        "mode": mode,
        "scope": "alpha",
        "is_demo": demo,
        "trade_sources": sources,
        "has_trade_data": bool(sources),
        "yield_income_usd": None,
        "yield_income_pct": None,
        "yield_income_is_estimate": False,
        "funding_status": "Yield funding receipts are not connected; excluded from realized P&L",
        "report_errors": errors,
        "target_pct": target,
        "max_loss_pct": policy["daily_max_loss_pct"],
        "target_progress_pct": progress,
        "breakeven_saved_count": None,
        "fees_basis": "Freqtrade close_profit_abs includes its recorded fees and funding; no extra estimated funding added",
    }


@app.post("/api/daily-report/notify", dependencies=[Depends(verify_access)])
def notify_daily_report(demo: bool = False):
    rep = get_daily_report(demo=demo)
    secrets = _read_secrets()
    topic = secrets.get("NTFY_TOPIC", "").strip()
    source = (
        "ข้อมูลตัวอย่าง"
        if demo
        else ", ".join(rep["trade_sources"]) or "ยังไม่มีฐานข้อมูลการซื้อขาย"
    )
    win_rate = (
        f"{rep['win_rate_pct']:.1f}%"
        if rep["win_rate_pct"] is not None
        else "ยังไม่มีรายการที่ปิด"
    )
    net_label = f"${rep['net_pnl_usd']}" if rep["has_trade_data"] else "ยังไม่มีข้อมูล"
    summary_text = f"สรุป Alpha {rep['date']} UTC ({source})\nกำไรจากรายการปิด: ${rep['gross_profit_usd']}\nขาดทุนจากรายการปิด: ${rep['gross_loss_usd']}\nผลสุทธิ: {net_label}\nอัตราชนะ: {win_rate}\nYield funding: ยังไม่มีรายการรับจริง — ไม่รวมใน P&L"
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
            return {
                "status": "ok",
                "message": "📲 ส่งการ์ดสรุปรายงานกำไร/ขาดทุนวันนี้เข้ามือถือของคุณเรียบร้อยแล้ว!",
            }
        except Exception as e:
            return {"status": "error", "message": f"ส่งแจ้งเตือนไม่สำเร็จ: {e}"}
    return {
        "status": "ok",
        "message": "ยังไม่ได้ส่งรายงาน กรุณาตั้งค่าหัวข้อ ntfy ในเมนูการเชื่อมต่อ",
    }


DASHBOARD_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(DASHBOARD_DIR))
from hummingbot_routes import install as install_hummingbot_routes
install_hummingbot_routes(app, lambda: VT_HOME, verify_access)
from growth_routes import install as install_growth_routes
install_growth_routes(app, lambda: VT_HOME, verify_access)
from day_trader_routes import install as install_day_trader_routes
install_day_trader_routes(app, lambda: VT_HOME, verify_access)
app.mount("/static", StaticFiles(directory=DASHBOARD_DIR / "static"), name="static")


@app.get("/", response_class=HTMLResponse)
def index():
    return (DASHBOARD_DIR / "index.html").read_text(encoding="utf-8")


if __name__ == "__main__":
    host = os.getenv("DASHBOARD_HOST", "127.0.0.1")
    port = int(os.getenv("DASHBOARD_PORT", "8800"))
    uvicorn.run(app, host=host, port=port)
