#!/usr/bin/env python3
"""ETF analysis and holdings-based Alpaca rebalance with persistent order IDs."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from delta_neutral_executor import VT_HOME
from quant_core.crypto import secrets_values
from quant_core.state import (
    Journal,
    SafetyError,
    atomic_json,
    file_lock,
    halted,
    number,
    utc_now,
)

SIGNALS_DIR = VT_HOME / "signals"
ETF_STATE_FILE = SIGNALS_DIR / "etf_portfolio_state.json"
HALT_FILE = VT_HOME / "HALT_ALL_TRADING.lock"
ALLOWED_ALPACA_BASES = {
    "https://paper-api.alpaca.markets",
    "https://api.alpaca.markets",
}
MANAGED = {"SPY", "QQQ", "GLD", "SGOV", "TQQQ", "SOXL", "IBIT"}
TERMINAL = {"filled", "canceled", "expired", "rejected", "replaced"}


def fetch_yahoo_chart(symbol, range_str="1y", interval="1d"):
    if (
        not re.fullmatch(r"[A-Za-z0-9^.%=-]{1,16}", symbol)
        or range_str not in {"1mo", "3mo", "6mo", "1y", "2y"}
        or interval != "1d"
    ):
        raise SafetyError("Invalid market query")
    request = urllib.request.Request(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?range={range_str}&interval={interval}",
        headers={"User-Agent": "QuantDreamTeam/1"},
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        result = json.load(response)["chart"]["result"][0]
    quotes = result["indicators"]["quote"][0]
    rows = [
        (stamp, close, high, volume)
        for stamp, close, high, volume in zip(
            result["timestamp"], quotes["close"], quotes["high"], quotes["volume"]
        )
        if all(value is not None for value in (stamp, close, high, volume))
    ]
    if not rows or not -3600 <= time.time() - rows[-1][0] <= 5 * 86400:
        raise SafetyError("Daily market data is unavailable or stale")
    return {
        "closes": [number(row[1], minimum=0.000001) for row in rows],
        "highs": [number(row[2], minimum=0.000001) for row in rows],
        "volumes": [number(row[3], minimum=0) for row in rows],
        "updated_at": datetime.fromtimestamp(rows[-1][0], timezone.utc).isoformat(),
    }


def analyze_etf_barbell(cost_basis_map=None):
    cost_basis_map = cost_basis_map or {}
    quotes, errors = {}, {}
    for symbol in ("%5EVIX", "SPY", "QQQ", "GLD", "SGOV", "IBIT", "TQQQ", "SOXL"):
        try:
            chart = fetch_yahoo_chart(symbol, range_str="1y")
            if len(chart["closes"]) < (1 if symbol == "%5EVIX" else 200):
                raise SafetyError("Insufficient history for SMA200")
            quotes[symbol] = chart
        except Exception as exc:
            errors[symbol] = type(exc).__name__
    vix = quotes.get("%5EVIX", {}).get("closes", [None])[-1]
    core = []
    for symbol in ("SPY", "QQQ", "GLD", "SGOV", "IBIT"):
        if symbol not in quotes:
            core.append({"symbol": symbol, "error": errors[symbol]})
            continue
        chart = quotes[symbol]
        price = chart["closes"][-1]
        sma200, sma50 = (
            sum(chart["closes"][-200:]) / 200,
            sum(chart["closes"][-50:]) / 50,
        )
        core.append(
            {
                "symbol": symbol,
                "price": price,
                "sma50": sma50,
                "sma200": sma200,
                "trend": "เหนือ SMA200" if price >= sma200 else "ต่ำกว่า SMA200",
                "safe_call_strike": None,
                "est_monthly_yield_pct": None,
                "updated_at": chart["updated_at"],
            }
        )
    required = {"%5EVIX", "SPY", "GLD", "SGOV", "TQQQ"}
    ready = required <= quotes.keys()
    allocation = None
    regime = "ข้อมูลตลาดไม่พร้อม — ระงับการปรับพอร์ต"
    if ready:
        spy = quotes["SPY"]["closes"]
        above = spy[-1] >= sum(spy[-200:]) / 200
        if above and vix < 22:
            regime, allocation = (
                "Growth & Income",
                {"SPY_QQQ": 55, "GLD": 20, "SGOV_CASH_SHIELD": 15, "ALPHA_ETF": 10},
            )
        elif above and vix < 28:
            regime, allocation = (
                "Caution",
                {"SPY_QQQ": 35, "GLD": 25, "SGOV_CASH_SHIELD": 35, "ALPHA_ETF": 5},
            )
        else:
            regime, allocation = (
                "Fortress",
                {"SPY_QQQ": 0, "GLD": 30, "SGOV_CASH_SHIELD": 70, "ALPHA_ETF": 0},
            )
    alpha = []
    for symbol in ("TQQQ", "SOXL", "IBIT"):
        if symbol not in quotes or vix is None:
            alpha.append({"symbol": symbol, "error": "Market data unavailable"})
            continue
        chart = quotes[symbol]
        price = chart["closes"][-1]
        high20, sma20 = max(chart["highs"][-21:-1]), sum(chart["closes"][-20:]) / 20
        alpha.append(
            {
                "symbol": symbol,
                "price": price,
                "high_20d": high20,
                "signal": "BREAKOUT"
                if price > high20 and price > sma20 and vix < 26
                else "WAIT",
                "stop_loss_2pct": price * 0.98,
                "breakeven_trigger": price * 1.015,
            }
        )
    result = {
        "updated_at": utc_now(),
        "data_status": "fresh" if ready else "unavailable",
        "vix": vix,
        "macro_regime": regime,
        "recommended_allocation_pct": allocation,
        "core_etfs": core,
        "alpha_etfs": alpha,
        "errors": errors,
        "source": "Yahoo Finance daily candles",
    }
    atomic_json(ETF_STATE_FILE, result)
    return result


class Alpaca:
    def __init__(self):
        saved = secrets_values(VT_HOME)
        self.key = os.getenv("ALPACA_API_KEY", saved.get("ALPACA_API_KEY", ""))
        self.secret = os.getenv("ALPACA_API_SECRET", saved.get("ALPACA_API_SECRET", ""))
        self.base = os.getenv(
            "ALPACA_BASE_URL",
            saved.get("ALPACA_BASE_URL", "https://paper-api.alpaca.markets"),
        ).rstrip("/")
        if self.base not in ALLOWED_ALPACA_BASES:
            raise SafetyError("Unsupported Alpaca endpoint")
        self.mode = "paper" if "paper-api" in self.base else "live"
        self.resource = (
            "alpaca:" + self.mode + ":" + sha256(self.key.encode()).hexdigest()[:16]
        )

    def request(self, path, payload=None):
        if not self.key or not self.secret:
            raise SafetyError("Alpaca credentials are missing")
        request = urllib.request.Request(
            self.base + path,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={
                "APCA-API-KEY-ID": self.key,
                "APCA-API-SECRET-KEY": self.secret,
                "Content-Type": "application/json",
            },
            method="POST" if payload is not None else "GET",
        )
        with urllib.request.urlopen(request, timeout=8) as response:
            return json.load(response)


def holdings(client):
    account = client.request("/v2/account")
    if account.get("status") != "ACTIVE" or account.get("trading_blocked"):
        raise SafetyError("Alpaca account cannot trade")
    positions = {}
    for position in client.request("/v2/positions"):
        if position["symbol"] not in MANAGED:
            continue
        if position.get("side") != "long":
            raise SafetyError("Managed ETF basket contains a short position")
        positions[position["symbol"]] = {
            "qty": number(position["qty"], minimum=0),
            "value": number(position["market_value"], minimum=0),
            "price": number(position["current_price"], minimum=0.000001),
        }
    if any(
        order.get("symbol") in MANAGED
        for order in client.request("/v2/orders?status=open&limit=500")
    ):
        raise SafetyError(
            "Open ETF orders exist; wait for fills or reconcile before rebalancing"
        )
    return account, positions


def record_snapshot(journal, client, account, positions):
    journal.snapshot(
        client.mode,
        "etf",
        {
            "updated_at": utc_now(),
            "equity_usd": number(account["equity"], minimum=0),
            "cash_usd": number(account["cash"]),
            "positions": positions,
            "source": "Alpaca account",
            "mode": client.mode,
        },
    )


def rebalance_plan(alloc, budget, positions):
    targets = {
        "SPY": alloc["SPY_QQQ"],
        "GLD": alloc["GLD"],
        "SGOV": alloc["SGOV_CASH_SHIELD"],
        "TQQQ": alloc["ALPHA_ETF"],
    }
    plan = []
    for symbol in sorted(MANAGED):
        target = round(budget * targets.get(symbol, 0) / 100, 2)
        owned = positions.get(symbol, {"qty": 0, "value": 0})
        difference = target - owned["value"]
        if abs(difference) < 5 and not (target == 0 and owned["qty"] > 0):
            continue
        order = {
            "symbol": symbol,
            "side": "buy" if difference > 0 else "sell",
            "usd": round(abs(difference), 2),
            "current_usd": owned["value"],
            "target_usd": target,
            "pct": targets.get(symbol, 0),
        }
        if difference < 0:
            quantity = (
                owned["qty"]
                if target == 0
                else min(owned["qty"], abs(difference) / owned["price"])
            )
            order["qty"] = str(int(quantity * 1e9) / 1e9)
        plan.append(order)
    return sorted(plan, key=lambda order: order["side"] != "sell")


def submit_order(client, journal, job_id, item):
    cid = (
        "qdt-"
        + sha256(f"{job_id}:{item['symbol']}:{item['side']}".encode()).hexdigest()[:32]
    )
    payload = {
        "symbol": item["symbol"],
        "side": item["side"],
        "type": "market",
        "time_in_force": "day",
        "client_order_id": cid,
    }
    payload.update(
        {"qty": item["qty"]}
        if item["side"] == "sell"
        else {"notional": str(item["usd"])}
    )
    journal.order(
        job_id,
        cid,
        client.resource,
        item["symbol"],
        item["side"],
        item["usd"],
        "submitting",
        {},
    )
    try:
        order = client.request("/v2/orders", payload)
    except urllib.error.HTTPError as exc:
        if 400 <= exc.code < 500 and exc.code not in {408, 409, 429}:
            order = {"id": None, "status": "rejected", "filled_qty": "0"}
        else:
            order = None
    except Exception:
        order = None
    if order is None:
        try:
            order = client.request(
                "/v2/orders:by_client_order_id?client_order_id="
                + urllib.parse.quote(cid)
            )
        except Exception:
            journal.order(
                job_id,
                cid,
                client.resource,
                item["symbol"],
                item["side"],
                item["usd"],
                "unknown",
                {},
            )
            raise SafetyError(
                "Uncertain Alpaca response; reconcile by client_order_id before retrying"
            )
    for _ in range(3):
        if order.get("status") in TERMINAL:
            break
        if not order.get("id"):
            raise SafetyError("Missing Alpaca order identifier")
        time.sleep(0.2)
        order = client.request("/v2/orders/" + order["id"])
    normalized = {
        "id": order.get("id"),
        "clientOrderId": cid,
        "status": order.get("status"),
        "filled": number(order.get("filled_qty", 0), minimum=0),
        "average": float(order["filled_avg_price"])
        if order.get("filled_avg_price")
        else None,
    }
    journal.order(
        job_id,
        cid,
        client.resource,
        item["symbol"],
        item["side"],
        item["usd"],
        "terminal" if order.get("status") in TERMINAL else "pending",
        normalized,
    )
    return {
        **item,
        "order_id": order.get("id"),
        "client_order_id": cid,
        "status": order.get("status"),
        "filled_qty": normalized["filled"],
    }


def execute_alpaca_etf_rebalance(
    total_budget_usd=1000.0, dry_run=True, request_id=None
):
    journal = Journal(VT_HOME)
    job = journal.create(
        "etf", {"total_budget_usd": total_budget_usd, "dry_run": dry_run}, request_id
    )
    try:
        with file_lock("job:" + job["id"], VT_HOME):
            return _execute_rebalance(total_budget_usd, dry_run, job["id"])
    except SafetyError:
        current = journal.get(job["id"])
        return current["result"] or {
            "status": current["status"],
            "job_id": job["id"],
            "message": "Job is already being processed",
        }


def _execute_rebalance(total_budget_usd=1000.0, dry_run=True, request_id=None):
    from quant_core.growth import GrowthBook, live_increase_guard
    journal = Journal(VT_HOME)
    job = journal.create(
        "etf", {"total_budget_usd": total_budget_usd, "dry_run": dry_run}, request_id
    )
    job_id = job["id"]
    if job["status"] != "queued":
        return job["result"] or {
            "status": job["status"],
            "job_id": job_id,
            "message": "Previously submitted job",
        }
    claimed = False
    try:
        budget = number(total_budget_usd, minimum=5)
        if budget > 100000:
            raise SafetyError("ETF target exceeds $100,000")
        state = analyze_etf_barbell()
        if state.get("data_status") != "fresh":
            raise SafetyError("Market analysis unavailable; no orders submitted")
        client = Alpaca()
        with file_lock(client.resource, VT_HOME):
            journal.claim(job_id, [client.resource])
            claimed = True
            if dry_run and (not client.key or not client.secret):
                result = journal.finish(
                    job_id,
                    "dry_run",
                    message="Hypothetical empty portfolio; no broker credentials or orders",
                    plan_source="hypothetical_empty_portfolio",
                    orders=rebalance_plan(
                        state["recommended_allocation_pct"], budget, {}
                    ),
                    regime=state["macro_regime"],
                )
                journal.release(job_id)
                return result
            account, positions = holdings(client)
            plan = rebalance_plan(
                state["recommended_allocation_pct"], budget, positions
            )
            journal.context(
                job_id,
                {
                    "resources": [client.resource],
                    "positions": positions,
                    "plan": plan,
                    "account_mode": client.mode,
                },
            )
            record_snapshot(journal, client, account, positions)
            if dry_run:
                result = journal.finish(
                    job_id,
                    "dry_run",
                    message="Plan calculated from broker holdings; no orders sent",
                    plan_source="broker_positions",
                    account_mode=client.mode,
                    orders=plan,
                    regime=state["macro_regime"],
                )
                journal.release(job_id)
                return result
            # The legacy rebalance has no protective orders or unified fill/fee
            # adapter. Preview remains available; it cannot increase exposure.
            if any(item["side"] == "buy" for item in plan):
                live_increase_guard(client.mode)
                if GrowthBook(VT_HOME).configured:
                    raise SafetyError("Growth: ETF rebalance is preview-only until its protective-order adapter is validated")
            if not client.request("/v2/clock").get("is_open"):
                raise SafetyError(
                    "Market is closed; no queued market orders will be submitted"
                )
            executed = []
            status = "completed" if plan else "noop"
            for item in plan:
                if item["side"] == "buy":
                    if halted(VT_HOME):
                        status = "halted"
                        break
                    # Sale proceeds must be confirmed available, not anticipated.
                    cash = number(client.request("/v2/account").get("cash"), minimum=0)
                    if item["usd"] > cash:
                        status = "partial" if executed else "blocked"
                        break
                outcome = submit_order(client, journal, job_id, item)
                executed.append(outcome)
                if outcome["status"] not in TERMINAL:
                    return journal.finish(
                        job_id,
                        "awaiting_fills",
                        message="Order accepted; wait for confirmed fills before another rebalance",
                        orders=executed,
                        account_mode=client.mode,
                    )
                if outcome["status"] != "filled" or outcome["filled_qty"] <= 0:
                    status = (
                        "partial"
                        if any(order["filled_qty"] > 0 for order in executed)
                        else "failed"
                    )
                    break
            account, positions = holdings(client)
            record_snapshot(journal, client, account, positions)
            result = journal.finish(
                job_id,
                status,
                message="Rebalance result recorded from broker order statuses",
                orders=executed,
                account_mode=client.mode,
                regime=state["macro_regime"],
                target_budget_usd=budget,
            )
            journal.release(job_id)
            return result
    except Exception as exc:
        uncertain = claimed and bool(journal.orders(job_id))
        result = journal.finish(
            job_id,
            "needs_reconciliation" if uncertain else "blocked",
            message=str(exc)
            if isinstance(exc, SafetyError)
            else f"ETF operation stopped ({type(exc).__name__})",
            orders=journal.orders(job_id),
        )
        if claimed and not uncertain:
            journal.release(job_id)
        return result


if __name__ == "__main__":
    print(json.dumps(analyze_etf_barbell(), ensure_ascii=False, indent=2))
