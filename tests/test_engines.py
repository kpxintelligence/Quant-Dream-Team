"""Offline broker and stale-data scenarios; no credentials or host services used."""

import importlib.util
import sys
import tempfile
import time
import types
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "executors"))
import etf_barbell_engine as etf
import yield_auto_guard_daemon as guard
import job_worker
from quant_core.accounting import closed_summary, risk_numbers
from quant_core.state import Journal, SafetyError, atomic_json, file_lock

ALLOC = {"SPY_QQQ": 55, "GLD": 20, "SGOV_CASH_SHIELD": 15, "ALPHA_ETF": 10}


class FakeAlpaca:
    key = secret = "mock-only"
    mode = "paper"
    resource = "alpaca:paper:fixture"

    def __init__(self):
        self.positions = {}
        self.cash = 10000
        self.orders = []
        self.plans = []
        self.open = True

    def request(self, path, payload=None):
        if path == "/v2/account":
            return {
                "status": "ACTIVE",
                "cash": str(self.cash),
                "equity": self.cash
                + sum(p["qty"] * 100 for p in self.positions.values()),
            }
        if path == "/v2/clock":
            return {"is_open": self.open}
        if path == "/v2/positions":
            return [
                {
                    "symbol": s,
                    "side": "long",
                    "qty": str(p["qty"]),
                    "market_value": str(p["qty"] * 100),
                    "current_price": "100",
                }
                for s, p in self.positions.items()
                if p["qty"]
            ]
        if path.startswith("/v2/orders?"):
            return [o for o in self.orders if o["status"] not in etf.TERMINAL]
        if path.startswith("/v2/orders:by_client_order_id"):
            return next(
                o for o in self.orders if o["client_order_id"] == path.split("=")[-1]
            )
        if path.startswith("/v2/orders/"):
            return next(o for o in self.orders if o["id"] == path.split("/")[-1])
        if path == "/v2/orders":
            plan = self.plans.pop(0) if self.plans else {}
            status = plan.get("status", "filled")
            qty = (
                float(payload.get("qty") or float(payload["notional"]) / 100)
                if status == "filled"
                else 0
            )
            order = {
                **payload,
                "id": str(len(self.orders) + 1),
                "status": status,
                "filled_qty": str(qty),
                "filled_avg_price": "100",
            }
            self.orders.append(order)
            sign = 1 if payload["side"] == "buy" else -1
            self.positions.setdefault(payload["symbol"], {"qty": 0})["qty"] += (
                sign * qty
            )
            self.cash -= sign * qty * 100
            if plan.get("timeout"):
                raise TimeoutError("Lost response")
            return order
        raise AssertionError(path)


class ETFTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.client = FakeAlpaca()
        self.patches = [
            patch.object(etf, "VT_HOME", self.root),
            patch.object(etf, "Alpaca", return_value=self.client),
            patch.object(
                etf,
                "analyze_etf_barbell",
                return_value={
                    "data_status": "fresh",
                    "recommended_allocation_pct": ALLOC,
                    "macro_regime": "Growth",
                },
            ),
            patch.object(etf.time, "sleep"),
        ]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.temp.cleanup()

    def execute(self, **kw):
        return etf.execute_alpaca_etf_rebalance(dry_run=False, **kw)

    def test_repeated_rebalance_uses_holdings_and_is_noop(self):
        self.assertEqual(self.execute()["status"], "completed")
        self.assertEqual(len(self.client.orders), 4)
        self.assertEqual(self.execute()["status"], "noop")
        self.assertEqual(len(self.client.orders), 4)

    def test_sells_overweight_before_buying_and_uses_delta(self):
        self.client.positions = {"SPY": {"qty": 8}}
        self.assertEqual(self.execute()["status"], "completed")
        self.assertEqual(
            (
                self.client.orders[0]["symbol"],
                self.client.orders[0]["side"],
                self.client.orders[0]["qty"],
            ),
            ("SPY", "sell", "2.5"),
        )
        self.assertEqual(self.client.positions["SPY"]["qty"], 5.5)

    def test_all_rejected_is_failed(self):
        self.client.plans = [{"status": "rejected"}]
        self.assertEqual(self.execute()["status"], "failed")

    def test_pending_holds_account_and_does_not_send_next_order(self):
        self.client.plans = [{"status": "new"}]
        result = self.execute()
        self.assertEqual(result["status"], "awaiting_fills")
        self.assertEqual(len(self.client.orders), 1)
        self.assertEqual(self.execute()["status"], "blocked")
        self.assertEqual(len(self.client.orders), 1)

    def test_timeout_looks_up_same_order(self):
        self.client.plans = [{"timeout": True}]
        self.assertEqual(self.execute()["status"], "completed")
        self.assertEqual(len(self.client.orders), 4)

    def test_halt_allows_sells_but_blocks_buys(self):
        (self.root / "HALT_ALL_TRADING.lock").touch()
        self.client.positions = {"SPY": {"qty": 8}}
        self.assertEqual(self.execute()["status"], "halted")
        self.assertEqual([o["side"] for o in self.client.orders], ["sell"])

    def test_closed_market_and_unavailable_analysis_send_nothing(self):
        self.client.open = False
        self.assertEqual(self.execute()["status"], "blocked")
        with patch.object(
            etf, "analyze_etf_barbell", return_value={"data_status": "unavailable"}
        ):
            self.assertEqual(self.execute()["status"], "blocked")
        self.assertFalse(self.client.orders)

    def test_no_optimistic_fallback_when_yahoo_fails(self):
        self.patches[2].stop()
        with (
            patch.object(etf, "fetch_yahoo_chart", side_effect=TimeoutError),
            patch.object(etf, "ETF_STATE_FILE", self.root / "etf.json"),
        ):
            result = etf.analyze_etf_barbell()
        self.assertIsNone(result["vix"])
        self.assertIsNone(result["recommended_allocation_pct"])

    def test_noop_and_completed_have_paper_snapshots(self):
        self.execute()
        history = Journal(self.root).history("paper", "etf")
        self.assertTrue(history)
        self.assertFalse(Journal(self.root).history("live", "etf"))

    def test_pending_reconciliation_never_submits_orders(self):
        self.client.plans = [{"status": "new"}]
        out = self.execute()
        n = len(self.client.orders)
        with (
            patch.object(job_worker, "VT_HOME", self.root),
            patch.object(job_worker, "Alpaca", return_value=self.client),
        ):
            self.assertEqual(
                job_worker.reconcile(out["job_id"])["status"], "awaiting_fills"
            )
            self.client.orders[0]["status"] = "canceled"
            self.assertEqual(job_worker.reconcile(out["job_id"])["status"], "partial")
        self.assertEqual(len(self.client.orders), n)


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.patches = [
            patch.object(guard, "VT_HOME", self.root),
            patch.object(guard, "GUARD_STATE_FILE", self.root / "guard.json"),
            patch.object(guard, "YIELD_TARGET_FILE", self.root / "target.json"),
            patch.object(guard, "scan_cross_exchange_arbitrage", return_value=[]),
            patch.object(guard, "send_mobile_alert"),
        ]
        for p in self.patches:
            p.start()
        atomic_json(
            guard.YIELD_TARGET_FILE,
            {
                "exchange": "binance",
                "symbol_spot": "BTC/USDT",
                "symbol_perp": "BTC/USDT:USDT",
                "dry_run": True,
            },
        )

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.temp.cleanup()

    def quote(self, period=1, rate=-0.01):
        return {
            "rate_pct": rate,
            "funding_timestamp": period,
            "interval_hours": 8,
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }

    def test_same_period_does_not_advance_streak(self):
        with patch.object(guard, "funding_quote", return_value=self.quote()):
            guard.run_guard_cycle(allow_execution=False)
            result = guard.run_guard_cycle(allow_execution=False)
        self.assertEqual(result["negative_funding_streak"], 1)

    def test_unavailable_quote_preserves_streak_and_never_unwinds(self):
        atomic_json(
            guard.GUARD_STATE_FILE,
            {"pair_key": "binance:BTC/USDT:USDT", "negative_funding_streak": 2},
        )
        with (
            patch.object(guard, "funding_quote", side_effect=TimeoutError),
            patch.object(guard, "execute_twap_delta_neutral") as execute,
        ):
            result = guard.run_guard_cycle()
        self.assertEqual(result["negative_funding_streak"], 2)
        self.assertIsNone(result["current_rate_8h_pct"])
        execute.assert_not_called()
        self.assertEqual(guard.scan_defi_delta_neutral_pools(), [])

    def test_observe_only_cannot_trade_and_close_intent_is_not_repeated(self):
        with (
            patch.object(guard, "funding_quote", return_value=self.quote(rate=-0.03)),
            patch.object(
                guard, "execute_twap_delta_neutral", return_value={"status": "dry_run"}
            ) as execute,
        ):
            guard.run_guard_cycle(allow_execution=False)
            execute.assert_not_called()
            guard.run_guard_cycle()
            guard.run_guard_cycle()
            self.assertEqual(execute.call_count, 1)

    def test_stale_funding_is_rejected(self):
        fake = types.SimpleNamespace(
            fetch_funding_rate=lambda symbol: {
                "fundingRate": 0.001,
                "timestamp": (time.time() - 3600) * 1000,
                "fundingTimestamp": time.time() * 1000,
                "interval": "8h",
            }
        )
        with (
            patch.object(guard.ccxt, "binance", return_value=fake),
            self.assertRaises(SafetyError),
        ):
            guard.funding_quote("binance", "BTC/USDT:USDT")


class AccountingAndStateTests(unittest.TestCase):
    def test_percentage_is_capital_weighted_not_sum_of_trade_ratios(self):
        # $100 stake +10%, $900 stake -5% = -$35, not +5%.
        result = closed_summary([10, -45], 1000)
        self.assertEqual(result["net_pnl_pct"], -3.5000000000000004)
        self.assertEqual(result["net_pnl_usd"], -35)
        self.assertIsNone(closed_summary([10])["net_pnl_pct"])

    def test_open_losses_reduce_budget_positive_open_gains_do_not(self):
        self.assertEqual(risk_numbers(10, -30, 1000)["current_daily_pnl_pct"], -2)
        self.assertEqual(risk_numbers(10, 90, 1000)["current_daily_pnl_pct"], 1)

    def test_resource_hold_persists_across_journal_restart(self):
        with tempfile.TemporaryDirectory() as root:
            journal = Journal(root)
            a = journal.create("test", {}, "request-0001")
            journal.claim(a["id"], ["account"])
            restarted = Journal(root)
            b = restarted.create("test", {}, "request-0002")
            with self.assertRaises(SafetyError):
                restarted.claim(b["id"], ["account"])
            with file_lock("test", root), self.assertRaises(SafetyError):
                with file_lock("test", root):
                    pass

    def test_terminal_result_and_hold_release_are_atomic(self):
        with tempfile.TemporaryDirectory() as root:
            journal = Journal(root)
            job = journal.create("test", {}, "atomic-finish-001")
            journal.claim(job["id"], ["account"])
            journal.finish(job["id"], "completed")
            restarted = Journal(root)
            next_job = restarted.create("test", {}, "atomic-finish-002")
            restarted.claim(next_job["id"], ["account"])

    def test_config_corruption_is_not_defaulted(self):
        from quant_core.state import read_json

        with tempfile.TemporaryDirectory() as root:
            p = Path(root) / "bad.json"
            p.write_text("{")
            with self.assertRaises(SafetyError):
                read_json(p)


class StrategyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trade = types.SimpleNamespace(get_trades_proxy=lambda **kw: [])
        cls.stop = unittest.mock.Mock(return_value=0.01)
        mods = {
            "freqtrade": types.ModuleType("freqtrade"),
            "freqtrade.persistence": types.SimpleNamespace(Trade=cls.trade),
            "freqtrade.strategy": types.SimpleNamespace(
                IStrategy=object, stoploss_from_open=cls.stop
            ),
        }
        spec = importlib.util.spec_from_file_location(
            "alpha_under_test", ROOT / "strategies/AlphaRocketPyramiding.py"
        )
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, mods):
            spec.loader.exec_module(module)
        cls.strategy_type = module.AlphaRocketPyramiding

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.now = datetime.now(timezone.utc)
        self.bot = self.strategy_type()
        self.bot._notify_mobile = unittest.mock.Mock()
        self.bot.VT_HOME = self.root
        self.bot.RISK_GOV_PATH = self.root / "risk.json"
        self.bot.HALT_FILE = self.root / "HALT_ALL_TRADING.lock"
        self.bot.SIGNAL_PATH = self.root / "signals.json"
        self.bot.config = {
            "dry_run": True,
            "dry_run_wallet": 1000,
            "stake_currency": "USDT",
        }
        self.policy = {
            "daily_max_loss_pct": 1.5,
            "daily_profit_target_pct": 1.5,
            "stake_multiplier": 1,
            "max_pyramiding_levels": 2,
            "on_target_reached": "lock_and_rest",
        }
        atomic_json(self.bot.RISK_GOV_PATH, self.policy)
        self.position = types.SimpleNamespace(
            nr_of_successful_entries=1,
            has_open_orders=False,
            stake_amount=100,
            is_short=False,
            leverage=2,
            open_date_utc=self.now - timedelta(hours=7),
            pair="BTC/USDT:USDT",
            amount=1,
            realized_profit=0,
            calc_profit=lambda price: -30,
        )
        self.trade.get_trades_proxy = lambda **kw: []

    def tearDown(self):
        self.temp.cleanup()

    def adjust(self):
        return self.bot.adjust_trade_position(
            self.position, self.now, 100, 0.04, 5, 100
        )

    def test_halt_blocks_entry_stake_and_adjustment_but_exit_survives(self):
        self.bot.HALT_FILE.touch()
        self.assertIsNone(self.adjust())
        self.assertIsNone(self.bot._increase_gate(self.now))
        self.assertEqual(
            self.bot.custom_stake_amount(
                "BTC", self.now, 100, 100, 5, 100, 1, None, "long"
            ),
            0,
        )
        self.assertEqual(
            self.bot.custom_exit("BTC", self.position, self.now, 100, 0),
            "triple_barrier_time_stop",
        )

    def test_growth_reserves_alpha_entry_and_blocks_duplicate_or_live(self):
        from quant_core.growth import GrowthBook
        book = GrowthBook(self.root)
        book.initialize(1e6, 'init')
        book.set_fx('USDT', 35, 'fx')
        book.allocate('alpha-paper', 'alpha', 'USDT', 1000, 'allocation')
        self.now = datetime.now(timezone.utc)
        self.assertTrue(self.bot.confirm_trade_entry('BTC/USDT', 'limit', 1, 100, 'gtc', self.now, None, 'long'))
        self.assertEqual(book.status()['open_risk_thb'], 77)
        self.assertFalse(self.bot.confirm_trade_entry('BTC/USDT', 'limit', 1, 100, 'gtc', self.now, None, 'long'))
        self.position.pair, self.position.stop_loss, self.position.leverage = 'BTC/USDT', 98, 1
        self.position.calc_profit = lambda price: -.2
        self.trade.get_trades_proxy = lambda **kw: [self.position] if kw['is_open'] else []
        self.bot.dp = types.SimpleNamespace(ticker=lambda pair: {'timestamp': self.now.timestamp() * 1000, 'bid':100})
        self.bot.order_filled('BTC/USDT', self.position, types.SimpleNamespace(ft_order_side='buy', remaining=.5), self.now)
        self.assertEqual(len(book.pending('alpha-paper')), 1)
        self.bot.order_filled('BTC/USDT', self.position, types.SimpleNamespace(ft_order_side='buy', remaining=0), self.now)
        self.assertEqual(book.pending('alpha-paper'), [])
        self.assertEqual(book.status()['open_risk_thb'], 77)
        self.bot.config['dry_run'] = False
        self.assertIsNone(self.bot._increase_gate(self.now))

    def test_loss_and_profit_limits_block_adjustments_and_latch_today(self):
        closed = types.SimpleNamespace(close_profit_abs=-20, close_date_utc=self.now)
        self.trade.get_trades_proxy = lambda **kw: [] if kw["is_open"] else [closed]
        self.assertIsNone(self.adjust())
        self.trade.get_trades_proxy = lambda **kw: []
        self.assertIsNone(self.adjust())
        self.now += timedelta(days=1)
        self.assertEqual(self.adjust(), 50)
        closed.close_profit_abs = 20
        closed.close_date_utc = self.now
        self.trade.get_trades_proxy = lambda **kw: [] if kw["is_open"] else [closed]
        self.assertIsNone(self.adjust())

    def test_corrupt_policy_and_stale_open_quote_block(self):
        self.bot.RISK_GOV_PATH.write_text("{")
        self.assertIsNone(self.adjust())
        atomic_json(self.bot.RISK_GOV_PATH, self.policy)
        self.trade.get_trades_proxy = (
            lambda **kw: [self.position] if kw["is_open"] else []
        )
        self.bot.dp = types.SimpleNamespace(
            ticker=lambda pair: {
                "timestamp": (self.now.timestamp() - 300) * 1000,
                "bid": 100,
            }
        )
        self.assertIsNone(self.adjust())

    def test_adjustment_respects_min_max_and_open_orders(self):
        self.assertEqual(
            self.bot.adjust_trade_position(self.position, self.now, 100, 0.04, 5, 20),
            20,
        )
        self.assertIsNone(
            self.bot.adjust_trade_position(self.position, self.now, 100, 0.04, 25, 20)
        )
        self.position.has_open_orders = True
        self.assertIsNone(self.adjust())

    def test_signal_expiry_and_stoploss_helper(self):
        atomic_json(
            self.bot.SIGNAL_PATH,
            {
                "BTC": {
                    "bias": "long",
                    "valid_until": (self.now - timedelta(minutes=1)).isoformat(),
                },
                "ETH": {"bias": "short"},
            },
        )
        self.assertEqual(self.bot._load_grokbot_signals(), {})
        self.bot.custom_stoploss("BTC", self.position, self.now, 100, 0.03, False)
        self.stop.assert_called_with(0.0025, 0.03, is_short=False, leverage=2)


if __name__ == "__main__":
    unittest.main()
