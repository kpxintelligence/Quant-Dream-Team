"""Reconciled CCXT market orders. Unknown outcomes never trigger blind retries."""

from contextlib import ExitStack
from hashlib import sha256
import os
import time

import ccxt
from .growth import live_increase_guard

from .state import (
    utc_now,
    Journal,
    SafetyError,
    file_lock,
    halted,
    number,
    read_json,
    state_dir,
)

ALLOWED_EXCHANGES = {"binance", "okx", "bybit", "bitget", "gate", "kucoin"}
TERMINAL_ORDERS = {"closed", "canceled", "cancelled", "rejected", "expired"}


class UnknownOrder(SafetyError):
    pass


def secrets_values(root=None):
    path = (root or state_dir()) / ".broker_secrets.env"
    values = {}
    if path.exists():
        for line in path.read_text().splitlines():
            if line.startswith("export ") and "=" in line:
                name, value = line[7:].split("=", 1)
                values[name.strip()] = value.strip().strip('"')
    return values


def credentials(exchange, dry_run, root=None):
    if dry_run:
        return {}
    root = root or state_dir()
    saved = read_json(root / "exchange_credentials.json")
    record = saved.get(exchange, {})
    if record:
        result = {
            "apiKey": record.get("api_key", ""),
            "secret": record.get("api_secret", ""),
            "password": record.get("password", ""),
        }
    else:
        env = secrets_values(root)
        # Legacy credentials may only be used for their explicitly named exchange.
        configured = os.getenv("BROKER_EXCHANGE", env.get("BROKER_EXCHANGE", ""))
        if configured != exchange:
            raise SafetyError(f"No credentials configured for {exchange}")
        result = {
            "apiKey": os.getenv("YIELD_API_KEY", env.get("YIELD_API_KEY", "")),
            "secret": os.getenv("YIELD_API_SECRET", env.get("YIELD_API_SECRET", "")),
            "password": os.getenv(
                "YIELD_API_PASSWORD", env.get("YIELD_API_PASSWORD", "")
            ),
        }
    if not result["apiKey"] or not result["secret"]:
        raise SafetyError(f"Missing credentials for {exchange}")
    if exchange in {"okx", "bitget", "kucoin"} and not result["password"]:
        raise SafetyError(f"{exchange} requires an API passphrase")
    return result


class Leg:
    def __init__(self, exchange, symbol, derivative, dry_run, root):
        if exchange not in ALLOWED_EXCHANGES:
            raise SafetyError("Unsupported exchange adapter")
        self.exchange_id, self.symbol, self.derivative = exchange, symbol, derivative
        auth = credentials(exchange, dry_run, root)
        identity = sha256(auth.get("apiKey", "public-preview").encode()).hexdigest()[
            :16
        ]
        self.resource = f"crypto:{exchange}:{identity}"
        self.client = getattr(ccxt, exchange)(
            {
                **auth,
                "enableRateLimit": True,
                "options": {"defaultType": "swap" if derivative else "spot"},
            }
        )
        self.client.load_markets()
        self.market = self.client.market(symbol)
        if self.market.get("active") is False:
            raise SafetyError("Market is inactive")
        if derivative:
            if (
                not self.market.get("swap")
                or not self.market.get("linear")
                or self.market.get("settle") != "USDT"
            ):
                raise SafetyError("Only linear USDT perpetual contracts are supported")
            self.contract = number(self.market.get("contractSize"), minimum=1e-15)
        else:
            if not self.market.get("spot") or self.market.get("quote") != "USDT":
                raise SafetyError("Expected a USDT spot market")
            self.contract = 1.0
        self.refresh_quote()

    def refresh_quote(self):
        ticker = self.client.fetch_ticker(self.symbol)
        self.price = number(ticker.get("last"), minimum=1e-15)
        stamp = number(ticker.get("timestamp"), minimum=1)
        if not -10 <= time.time() - stamp / 1000 <= 120:
            raise SafetyError("Market quote is stale")

    def units(self, base):
        amount = number(
            self.client.amount_to_precision(self.symbol, base / self.contract),
            minimum=0,
        )
        if amount == 0:
            return 0.0
        limits = self.market.get("limits") or {}
        minimum = (limits.get("amount") or {}).get("min")
        cost_min = (limits.get("cost") or {}).get("min")
        if minimum and amount < float(minimum):
            raise SafetyError("Order is below the market minimum amount")
        if cost_min and amount * self.contract * self.price < float(cost_min):
            raise SafetyError("Order is below the market minimum notional")
        return amount

    def position(self, side):
        if not self.derivative:
            balances = self.client.fetch_balance()
            entry = balances.get(self.market["base"], {})
            return number(entry.get("free"), minimum=0)
        positions = self.client.fetch_positions([self.symbol])
        total = 0.0
        for position in positions:
            if position.get("symbol") != self.symbol:
                continue
            contracts = number(position.get("contracts"), minimum=0)
            if contracts and position.get("side") != side:
                raise SafetyError(
                    "Opposite or ambiguous position exists; reconcile before execution"
                )
            if contracts:
                size = number(
                    position.get("contractSize", self.contract), minimum=1e-15
                )
                total += contracts * size
        return total

    def exposure(self):
        if not self.derivative:
            return 0
        total = 0.0
        for position in self.client.fetch_positions():
            if number(position.get("contracts", 0), minimum=0):
                total += abs(number(position.get("notional")))
        return total

    def _lookup(self, client_id):
        candidates = []
        for method, capability in (
            ("fetch_orders", "fetchOrders"),
            ("fetch_open_orders", "fetchOpenOrders"),
            ("fetch_closed_orders", "fetchClosedOrders"),
        ):
            if self.client.has.get(capability):
                try:
                    candidates.extend(
                        getattr(self.client, method)(self.symbol, limit=100)
                    )
                except Exception:
                    continue
        return next(
            (order for order in candidates if order.get("clientOrderId") == client_id),
            None,
        )

    def fill(self, side, base, journal, job_id, label, reduce_only=False):
        amount = self.units(base)
        if amount <= 0:
            raise SafetyError("Quantity rounds to zero")
        cid = "qdt" + sha256(f"{job_id}:{label}".encode()).hexdigest()[:26]
        venue = self.exchange_id + (":swap" if self.derivative else ":spot")
        journal.order(job_id, cid, venue, self.symbol, side, amount, "submitting", {})
        params = {"clientOrderId": cid}
        if self.derivative and reduce_only:
            params["reduceOnly"] = True
        try:
            order = self.client.create_order(
                self.symbol, "market", side, amount, None, params
            )
        except (
            ccxt.InvalidOrder,
            ccxt.InsufficientFunds,
            ccxt.AuthenticationError,
            ccxt.PermissionDenied,
        ) as exc:
            journal.order(
                job_id,
                cid,
                venue,
                self.symbol,
                side,
                amount,
                "rejected",
                {"status": "rejected", "filled": 0, "error": type(exc).__name__},
            )
            return 0.0
        except Exception as exc:
            order = self._lookup(cid)
            if order is None:
                journal.order(
                    job_id,
                    cid,
                    venue,
                    self.symbol,
                    side,
                    amount,
                    "unknown",
                    {"error": type(exc).__name__},
                )
                raise UnknownOrder(
                    f"Uncertain order outcome: {cid}; reconciliation required"
                ) from exc
        if not order or not order.get("id"):
            raise UnknownOrder(f"Missing order identifier: {cid}")
        for _ in range(3):
            if order.get("status") in TERMINAL_ORDERS:
                break
            journal.order(
                job_id, cid, venue, self.symbol, side, amount, "pending", order
            )
            try:
                order = self.client.fetch_order(order["id"], self.symbol)
            except Exception as exc:
                raise UnknownOrder(f"Cannot verify order {cid}") from exc
            if order.get("status") not in TERMINAL_ORDERS:
                time.sleep(0.2)
        if order.get("status") not in TERMINAL_ORDERS:
            try:
                self.client.cancel_order(order["id"], self.symbol)
                order = self.client.fetch_order(order["id"], self.symbol)
            except Exception as exc:
                raise UnknownOrder(f"Cannot confirm cancellation: {cid}") from exc
        return self.record_fill(order, side, amount, journal, job_id, cid, venue)

    def record_fill(self, order, side, amount, journal, job_id, cid, venue):
        if order.get("status") not in TERMINAL_ORDERS or order.get("filled") is None:
            raise UnknownOrder(f"Order is not terminal: {cid}")
        filled = number(order["filled"], minimum=0)
        if filled > amount + 1e-10:
            raise UnknownOrder("Filled quantity exceeds the submitted quantity")
        base_filled = filled * self.contract
        if not self.derivative and filled:
            fees = order.get("fees") or ([order["fee"]] if order.get("fee") else [])
            if not fees:
                try:
                    trades = self.client.fetch_my_trades(self.symbol, limit=100)
                    matched = [
                        trade
                        for trade in trades
                        if str(trade.get("order")) == str(order["id"])
                    ]
                    if (
                        abs(
                            sum(number(trade["amount"], minimum=0) for trade in matched)
                            - filled
                        )
                        > 1e-8
                    ):
                        raise ValueError("Incomplete fee/fill history")
                    fees = [
                        fee
                        for trade in matched
                        for fee in (
                            trade.get("fees")
                            or ([trade["fee"]] if trade.get("fee") else [])
                        )
                    ]
                    if not fees:
                        raise ValueError("Missing fees")
                except Exception as exc:
                    raise UnknownOrder(
                        "Spot fees unavailable; cannot establish the net hedge quantity"
                    ) from exc
            base_fee = sum(
                number(fee.get("cost"), minimum=0)
                for fee in fees
                if fee.get("currency") == self.market["base"]
            )
            base_filled += -base_fee if side == "buy" else base_fee
        order["base_filled"] = base_filled
        journal.order(job_id, cid, venue, self.symbol, side, amount, "terminal", order)
        return base_filled


def _matched_base(first, second, desired):
    base = min(
        first.units(desired) * first.contract, second.units(desired) * second.contract
    )
    for _ in range(4):
        left, right = (
            first.units(base) * first.contract,
            second.units(base) * second.contract,
        )
        if abs(left - right) <= max(1e-10, base * 1e-8):
            if left <= 0:
                raise SafetyError("Matched quantity is below market precision")
            return min(left, right)
        base = min(left, right)
    raise SafetyError("Cannot match the precision of the two markets")


def execute_pair(payload, kind="delta", request_id=None, root=None, logger=None):
    journal = Journal(root)
    job = journal.create(kind, payload, request_id)
    try:
        with file_lock("job:" + job["id"], root):
            return _execute_pair(payload, kind, job["id"], root, logger)
    except SafetyError:
        current = journal.get(job["id"])
        return current["result"] or {
            "status": current["status"],
            "job_id": job["id"],
            "message": "Job is already being processed",
        }


def _execute_pair(payload, kind="delta", request_id=None, root=None, logger=None):
    root = root or state_dir()
    journal = Journal(root)
    job = journal.create(kind, payload, request_id)
    job_id = job["id"]
    if job["status"] != "queued":
        return job["result"] or {
            "status": job["status"],
            "job_id": job_id,
            "message": "Previously submitted job; no new orders sent",
        }
    dry = bool(payload.get("dry_run", True))
    action = payload.get("action", "open")
    claimed = False
    try:
        if action not in {"open", "close"}:
            raise SafetyError("Invalid action")
        if not dry and action == "open":
            live_increase_guard("live")
        if not dry and action == "open" and halted(root):
            raise SafetyError("HALT blocks new exposure")
        budget = number(payload.get("total_notional_usdt", 1000), minimum=0.01)
        cap = number(payload.get("max_notional_cap_usdt", 5000), minimum=0.01)
        if action == "open" and budget > cap:
            raise SafetyError("Notional exceeds the risk cap")
        slices = int(payload.get("slices", 5))
        interval = number(payload.get("interval_sec", 1), minimum=0)
        if not 1 <= slices <= 50 or interval > 300:
            raise SafetyError("Invalid TWAP configuration")
        if kind == "delta":
            first = Leg(
                payload["exchange_id"], payload["symbol_spot"], False, dry, root
            )
            second = Leg(
                payload["exchange_id"], payload["symbol_perp"], True, dry, root
            )
        else:
            if payload["long_exchange_id"] == payload["short_exchange_id"]:
                raise SafetyError("Cross-exchange execution requires different venues")
            first = Leg(
                payload["long_exchange_id"], payload["symbol_perp"], True, dry, root
            )
            second = Leg(
                payload["short_exchange_id"], payload["symbol_perp"], True, dry, root
            )
        if first.market["base"] != second.market["base"]:
            raise SafetyError("Hedge markets have different base assets")
        resources = sorted({first.resource, second.resource})
        with ExitStack() as stack:
            for resource in resources:
                stack.enter_context(file_lock(resource, root))
            journal.claim(job_id, resources)
            claimed = True
            if dry:
                # Closing cannot use a budget as a substitute for a real position.
                preview = (
                    None
                    if action == "close"
                    else _matched_base(first, second, budget / slices / first.price)
                )
                result = journal.finish(
                    job_id,
                    "dry_run",
                    message="Simulation only; close quantity is read from broker positions at execution",
                    action=action,
                    base_per_slice=preview,
                    slices=slices,
                )
                journal.release(job_id)
                return result
            for leg in (first, second):
                if leg.client.fetch_open_orders(leg.symbol):
                    raise SafetyError(
                        "Open orders exist for this market; reconcile before execution"
                    )
            first_before = first.position("long")
            second_before = second.position("short")
            tolerance = max(1e-8, second_before * 1e-7)
            if first_before + tolerance < second_before or (
                first.derivative and abs(first_before - second_before) > tolerance
            ):
                raise SafetyError(
                    "Existing hedge is unbalanced; reconcile before execution"
                )
            if action == "open":
                for leg in (first, second):
                    if leg.derivative:
                        if leg.exposure() + budget > cap:
                            raise SafetyError(
                                "Existing account exposure plus this order exceeds the cap"
                            )
                        leg.client.set_leverage(1, leg.symbol)
                total = _matched_base(first, second, budget / first.price)
            else:
                total = second_before
                if total <= tolerance:
                    result = journal.finish(
                        job_id, "noop", message="No matching perpetual position remains"
                    )
                    journal.release(job_id)
                    return result
            journal.context(
                job_id,
                {
                    "first_before": first_before,
                    "second_before": second_before,
                    "resources": resources,
                },
            )
            done = 0.0
            status = "completed"
            for index in range(slices):
                if action == "open" and halted(root):
                    status = "halted"
                    break
                first.refresh_quote()
                second.refresh_quote()
                quantity = _matched_base(
                    first, second, (total - done) / (slices - index)
                )
                if action == "open":
                    for leg in (first, second):
                        if (
                            leg.derivative
                            and leg.exposure() + quantity * leg.price > cap
                        ):
                            status = "partial" if done else "blocked"
                            break
                    if status != "completed":
                        break
                first_side, second_side = (
                    ("buy", "sell") if action == "open" else ("sell", "buy")
                )
                first_fill = first.fill(
                    first_side,
                    quantity,
                    journal,
                    job_id,
                    f"{index}:first",
                    action == "close",
                )
                if first_fill <= 0:
                    status = "failed" if done == 0 else "partial"
                    break
                # Complete the hedge even if HALT was requested after the first fill.
                second_quantity = second.units(first_fill) * second.contract
                second_fill = (
                    second.fill(
                        second_side,
                        second_quantity,
                        journal,
                        job_id,
                        f"{index}:second",
                        action == "close",
                    )
                    if second_quantity
                    else 0
                )
                residual = first_fill - second_fill
                if residual < -max(1e-8, first_fill * 1e-7):
                    raise UnknownOrder("Hedge fill exceeds the first leg")
                if residual > max(1e-8, first_fill * 1e-7):
                    rollback = first.fill(
                        "sell" if first_side == "buy" else "buy",
                        residual,
                        journal,
                        job_id,
                        f"{index}:compensation",
                        action == "open" and first.derivative,
                    )
                    if abs(rollback - residual) > max(1e-8, residual * 1e-7):
                        raise UnknownOrder("Compensation was not completely filled")
                    status = "partial" if second_fill or done else "failed"
                done += second_fill
                if first_fill < quantity - tolerance:
                    status = "partial"
                if status != "completed":
                    break
                if index + 1 < slices:
                    time.sleep(interval)
            # Compare broker positions with pre-execution holdings, not a USD budget.
            first_after, second_after = first.position("long"), second.position("short")
            sign = 1 if action == "open" else -1
            if abs((first_after - first_before) - sign * done) > max(
                tolerance, done * 1e-6
            ) or abs((second_after - second_before) - sign * done) > max(
                tolerance, done * 1e-6
            ):
                raise UnknownOrder(
                    "Broker holdings do not reconcile with the recorded fills"
                )
            journal.snapshot(
                "live",
                "yield",
                {
                    "updated_at": utc_now(),
                    "equity_usd": None,
                    "source": "CCXT positions at job completion; prices are last fetched quotes",
                    "pair": second.symbol,
                    "net_exposure_usd": first_after * first.price
                    - second_after * second.price,
                    "positions": [
                        {
                            "symbol": first.exchange_id + " " + first.symbol,
                            "side": "long",
                            "notional_usd": first_after * first.price,
                            "base": first_after,
                        },
                        {
                            "symbol": second.exchange_id + " " + second.symbol,
                            "side": "short",
                            "notional_usd": second_after * second.price,
                            "base": second_after,
                        },
                    ],
                },
            )
            result = journal.finish(
                job_id,
                status,
                message="Broker fills and positions reconciled",
                filled_base=done,
                remaining_base=second_after,
                orders=journal.orders(job_id),
            )
            journal.release(job_id)
    except Exception as exc:
        has_orders = bool(journal.orders(job_id))
        uncertain = isinstance(exc, UnknownOrder) or (claimed and has_orders)
        status = "needs_reconciliation" if uncertain else "blocked"
        message = (
            str(exc)
            if isinstance(exc, SafetyError)
            else f"Execution stopped ({type(exc).__name__})"
        )
        result = journal.finish(
            job_id, status, message=message, orders=journal.orders(job_id)
        )
        if claimed and not uncertain:
            journal.release(job_id)
    if logger:
        logger(
            {
                "status": result["status"].upper(),
                "job_id": job_id,
                "message": result["message"],
            }
        )
    return result
