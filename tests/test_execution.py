"""Offline execution regressions: every exchange is an in-memory fake."""

import math
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import ccxt
from quant_core.crypto import execute_pair
from quant_core.state import Journal, SafetyError, atomic_json


class FakeExchange:
    def __init__(self, fixture, config):
        self.f = fixture
        self.derivative = config["options"]["defaultType"] == "swap"
        self.has = {"fetchOrders": fixture.get("lookup", True)}

    def load_markets(self):
        pass

    def market(self, symbol):
        return {
            "symbol": symbol,
            "base": "BTC",
            "quote": "USDT",
            "settle": "USDT",
            "active": True,
            "spot": not self.derivative,
            "swap": self.derivative,
            "linear": True,
            "contractSize": self.f.get("contract", 1),
            "limits": {},
        }

    def fetch_ticker(self, symbol):
        return {
            "last": self.f["price"],
            "timestamp": (time.time() - self.f.get("quote_age", 0)) * 1000,
        }

    def amount_to_precision(self, symbol, amount):
        return str(math.floor((amount + 1e-12) * 1e6) / 1e6)

    def fetch_balance(self):
        return {"BTC": {"free": self.f["spot"]}}

    def fetch_positions(self, symbols=None):
        return [
            {
                "symbol": "BTC/USDT:USDT",
                "side": side,
                "contracts": self.f[side] / self.f.get("contract", 1),
                "contractSize": self.f.get("contract", 1),
                "notional": self.f[side] * self.f["price"],
            }
            for side in ("long", "short")
            if self.f[side]
        ]

    def set_leverage(self, leverage, symbol):
        if self.f.get("leverage_error"):
            raise ccxt.ExchangeError("Rejected leverage")

    def create_order(self, symbol, order_type, side, amount, price, params):
        self.f["calls"].append(
            {
                "derivative": self.derivative,
                "side": side,
                "amount": amount,
                "params": params,
            }
        )
        plan = self.f["plans"].pop(0) if self.f["plans"] else {}
        if plan.get("reject"):
            raise ccxt.InvalidOrder("Rejected test order")
        filled = amount * plan.get("fraction", 1)
        base = filled * (self.f.get("contract", 1) if self.derivative else 1)
        if self.derivative:
            key = (
                ("short" if side == "buy" else "long")
                if params.get("reduceOnly")
                else ("long" if side == "buy" else "short")
            )
            self.f[key] += -base if params.get("reduceOnly") else base
        else:
            self.f["spot"] += base if side == "buy" else -base
        order = {
            "id": str(len(self.f["calls"])),
            "clientOrderId": params["clientOrderId"],
            "status": "open" if plan.get("pending") else "closed",
            "filled": filled,
            "remaining": amount - filled,
            "fee": {"currency": "USDT", "cost": 0},
            "average": self.f["price"],
        }
        self.f["orders"].append(order)
        if plan.get("halt"):
            (self.f["root"] / "HALT_ALL_TRADING.lock").touch()
        if plan.get("timeout"):
            raise ccxt.RequestTimeout("Simulated response loss after fill")
        return dict(order)

    def fetch_open_orders(self, symbol):
        return [dict(order) for order in self.f["orders"] if order["status"] == "open"]

    def fetch_orders(self, symbol, limit=100):
        return [dict(order) for order in self.f["orders"]]

    def fetch_order(self, order_id, symbol):
        return dict(next(o for o in self.f["orders"] if o["id"] == order_id))

    def cancel_order(self, order_id, symbol):
        next(o for o in self.f["orders"] if o["id"] == order_id)["status"] = "canceled"


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        atomic_json(
            self.root / "exchange_credentials.json",
            {"binance": {"api_key": "fixture-only", "api_secret": "fixture-only"}},
        )
        self.f = {
            "price": 100,
            "spot": 0,
            "long": 0,
            "short": 0,
            "calls": [],
            "orders": [],
            "plans": [],
            "root": self.root,
        }
        self.factory = patch(
            "quant_core.crypto.ccxt.binance",
            side_effect=lambda config: FakeExchange(self.f, config),
        )
        self.factory.start()
        # These legacy tests exercise CCXT reconciliation with an in-memory
        # exchange. Production Live entry is now locked by the growth gate.
        self.growth_gate = patch("quant_core.crypto.live_increase_guard")
        self.growth_gate.start()
        self.sleep = patch("quant_core.crypto.time.sleep")
        self.sleep.start()
        self.payload = {
            "exchange_id": "binance",
            "symbol_spot": "BTC/USDT",
            "symbol_perp": "BTC/USDT:USDT",
            "total_notional_usdt": 1000,
            "slices": 1,
            "interval_sec": 0,
            "dry_run": False,
            "action": "open",
        }

    def tearDown(self):
        self.growth_gate.stop()
        self.factory.stop()
        self.sleep.stop()
        self.temp.cleanup()

    def run_pair(self, **changes):
        return execute_pair({**self.payload, **changes}, root=self.root)

    def test_close_uses_actual_position_after_price_change(self):
        self.assertEqual(self.run_pair()["status"], "completed")
        self.f["price"] = 200
        result = self.run_pair(action="close")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["filled_base"], 10)
        self.assertEqual((self.f["spot"], self.f["short"]), (0, 0))

    def test_production_growth_live_guard_blocks_before_exchange_access(self):
        self.growth_gate.stop()
        result = self.run_pair()
        self.assertEqual(result['status'], 'blocked')
        self.assertIn('Live increases are locked', result['message'])
        self.assertEqual(self.f['calls'], [])

    def test_partial_first_fill_hedges_only_actual_filled_amount(self):
        self.f["plans"] = [{"fraction": 0.5, "pending": True}]
        result = self.run_pair()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(self.f["calls"][1]["amount"], 5)
        self.assertEqual((self.f["spot"], self.f["short"]), (5, 5))

    def test_partial_hedge_compensates_only_unmatched_quantity(self):
        self.f["plans"] = [{}, {"fraction": 0.5}]
        result = self.run_pair()
        self.assertEqual(result["status"], "partial")
        self.assertEqual(self.f["calls"][2]["amount"], 5)
        self.assertEqual((self.f["spot"], self.f["short"]), (5, 5))

    def test_timeout_after_fill_is_looked_up_without_resubmission(self):
        self.f["plans"] = [{"timeout": True}]
        self.assertEqual(self.run_pair()["status"], "completed")
        self.assertEqual(len(self.f["calls"]), 2)

    def test_unknown_outcome_holds_account_across_new_requests(self):
        self.f["lookup"] = False
        self.f["plans"] = [{}, {"timeout": True}]
        result = self.run_pair()
        self.assertEqual(result["status"], "needs_reconciliation")
        self.assertEqual(len(self.f["calls"]), 2)
        self.assertEqual(self.run_pair()["status"], "blocked")
        self.assertEqual(len(self.f["calls"]), 2)

    def test_compensation_failure_is_not_reported_as_rolled_back(self):
        self.f["plans"] = [{}, {"reject": True}, {"reject": True}]
        result = self.run_pair()
        self.assertEqual(result["status"], "needs_reconciliation")

    def test_same_request_id_does_not_place_duplicate_orders(self):
        result = execute_pair(self.payload, request_id="duplicate-123", root=self.root)
        again = execute_pair(self.payload, request_id="duplicate-123", root=self.root)
        self.assertEqual(result, again)
        self.assertEqual(len(self.f["calls"]), 2)
        with self.assertRaises(SafetyError):
            execute_pair(
                {**self.payload, "slices": 2},
                request_id="duplicate-123",
                root=self.root,
            )

    def test_contract_size_is_converted_to_contract_units(self):
        self.f["contract"] = 0.01
        self.assertEqual(self.run_pair()["status"], "completed")
        self.assertEqual(self.f["calls"][1]["amount"], 1000)
        self.assertEqual((self.f["spot"], self.f["short"]), (10, 10))

    def test_halt_between_legs_completes_hedge_then_stops(self):
        self.f["plans"] = [{"halt": True}]
        self.assertEqual(self.run_pair(slices=2)["status"], "halted")
        self.assertEqual(len(self.f["calls"]), 2)
        self.assertEqual(self.f["spot"], self.f["short"])

    def test_halt_allows_reducing_existing_exposure(self):
        self.f["spot"] = self.f["short"] = 10
        (self.root / "HALT_ALL_TRADING.lock").touch()
        self.assertEqual(self.run_pair()["status"], "blocked")
        self.assertEqual(self.run_pair(action="close")["status"], "completed")

    def test_stale_quotes_and_failed_leverage_block_orders(self):
        self.f["quote_age"] = 300
        self.assertEqual(self.run_pair()["status"], "blocked")
        self.f["quote_age"] = 0
        self.f["leverage_error"] = True
        self.assertEqual(self.run_pair()["status"], "blocked")
        self.assertFalse(self.f["calls"])

    def test_cap_includes_existing_account_exposure(self):
        self.f["spot"] = self.f["short"] = 45
        self.assertEqual(self.run_pair()["status"], "blocked")
        self.assertFalse(self.f["calls"])

    def test_dry_run_never_submits_orders(self):
        self.assertEqual(self.run_pair(dry_run=True)["status"], "dry_run")
        self.assertEqual(
            self.run_pair(action="close", dry_run=True)["base_per_slice"], None
        )
        self.assertFalse(self.f["calls"])

    def test_reconcile_lost_response_releases_only_balanced_verified_positions(self):
        import sys

        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "executors"))
        import job_worker

        self.f["lookup"] = False
        self.f["plans"] = [{}, {"timeout": True}]
        result = self.run_pair()
        self.assertEqual(result["status"], "needs_reconciliation")
        self.f["lookup"] = True
        with patch.object(job_worker, "VT_HOME", self.root):
            out = job_worker.reconcile(result["job_id"])
        self.assertEqual(out["status"], "partial")
        self.assertEqual(len(self.f["calls"]), 2)
        self.assertEqual(self.run_pair(action="close")["status"], "completed")

    def test_reconcile_does_not_unlock_unbalanced_exposure(self):
        import job_worker

        self.f["plans"] = [{}, {"reject": True}, {"reject": True}]
        result = self.run_pair()
        with (
            patch.object(job_worker, "VT_HOME", self.root),
            self.assertRaises(SafetyError),
        ):
            job_worker.reconcile(result["job_id"])
        self.assertEqual(self.run_pair()["status"], "blocked")

    def test_same_running_job_is_not_overwritten_by_duplicate_worker(self):
        from quant_core.state import file_lock

        journal = Journal(self.root)
        job = journal.create("delta", self.payload, "running-job-001")
        journal.claim(job["id"], ["account"])
        with file_lock("job:" + job["id"], self.root):
            out = execute_pair(self.payload, request_id=job["id"], root=self.root)
        self.assertEqual(out["status"], "running")
        self.assertEqual(journal.get(job["id"])["status"], "running")
        self.assertFalse(self.f["calls"])

    def test_cross_exchange_uses_separate_credentials_and_contracts(self):
        other = {**self.f, "calls": [], "orders": [], "plans": [], "contract": 0.01}
        atomic_json(
            self.root / "exchange_credentials.json",
            {
                "binance": {"api_key": "binance-mock", "api_secret": "mock"},
                "okx": {
                    "api_key": "okx-mock",
                    "api_secret": "mock",
                    "password": "mock-pass",
                },
            },
        )
        configs = []

        def factory(cfg):
            configs.append(cfg)
            return FakeExchange(other, cfg)

        payload = {
            "long_exchange_id": "okx",
            "short_exchange_id": "binance",
            "symbol_perp": "BTC/USDT:USDT",
            "total_notional_usdt": 1000,
            "slices": 1,
            "interval_sec": 0,
            "dry_run": False,
            "action": "open",
        }
        with patch("quant_core.crypto.ccxt.okx", side_effect=factory):
            self.assertEqual(
                execute_pair(payload, kind="cross", root=self.root)["status"],
                "completed",
            )
            self.assertEqual(other["long"], self.f["short"])
            self.assertEqual(
                execute_pair(
                    {**payload, "action": "close"}, kind="cross", root=self.root
                )["status"],
                "completed",
            )
        self.assertEqual(configs[0]["apiKey"], "okx-mock")
        self.assertEqual(configs[0]["password"], "mock-pass")
        self.assertEqual((other["long"], self.f["short"]), (0, 0))

    def test_existing_open_orders_block_new_orders(self):
        self.f["orders"] = [{"status": "open"}]
        self.assertEqual(self.run_pair()["status"], "blocked")
        self.assertFalse(self.f["calls"])

    def test_manual_flatten_can_release_hold_only_after_orders_are_terminal(self):
        import job_worker

        self.f["plans"] = [{}, {"reject": True}, {"reject": True}]
        result = self.run_pair()
        self.f["spot"] = 0  # Simulated operator flatten at broker, outside this engine.
        with patch.object(job_worker, "VT_HOME", self.root):
            self.assertEqual(job_worker.reconcile(result["job_id"])["status"], "failed")
        self.assertEqual(self.run_pair()["status"], "completed")


if __name__ == "__main__":
    unittest.main()
