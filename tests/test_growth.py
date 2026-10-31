"""Capital, accounting, lock and concurrency regressions; no broker/network I/O."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import math
import tempfile
import unittest
from pathlib import Path

from quant_core.growth import GrowthBook, live_increase_guard
from quant_core.state import SafetyError


class GrowthTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.now = datetime(2026, 10, 31, 12, tzinfo=timezone.utc).timestamp()
        self.book = GrowthBook(self.root, clock=lambda: self.now)
        self.book.initialize(1_000_000, "init")

    def tearDown(self):
        self.tmp.cleanup()

    def account(self, name="alpha", amount=500000, currency="THB", risk_limit=None, engine="paper_test"):
        return self.book.allocate(name, engine, currency, amount, "alloc-" + name, risk_limit=risk_limit)

    def report(self, equity, *, name="alpha", key="report", risk=0, stamp=None):
        return self.book.report(name, key, equity=equity, open_risk=risk, as_of=self.now if stamp is None else stamp,
                                source="offline_test_fixture", costs={"fees": None})

    def test_allocation_is_not_income_or_double_counted_capital(self):
        self.account()
        s = self.book.status()
        self.assertEqual((s["equity_thb"], s["net_pnl_thb"], s["unallocated_thb"]), (1e6, 0, 500000))
        self.account()
        self.assertEqual(self.book.status()["equity_thb"], 1e6)

    def test_deposit_and_withdrawal_preserve_return_and_drawdown(self):
        self.account()
        self.report(550000)
        s = self.book.cashflow(500000, "deposit")
        self.assertAlmostEqual(s["return_pct"], 5)
        self.assertEqual(s["net_pnl_thb"], 50000)
        s = self.book.cashflow(-300000, "withdraw")
        self.assertAlmostEqual(s["return_pct"], 5)
        self.assertAlmostEqual(s["drawdown_pct"], 0)

    def test_deposit_does_not_clear_drawdown_or_loss_locks(self):
        self.account()
        self.report(400000)
        s = self.book.cashflow(1000000, "deposit")
        self.assertAlmostEqual(s["drawdown_pct"], 10)
        self.assertIn("drawdown_lock", s["reasons"])

    def test_expenses_once_and_restart_persistence(self):
        self.book.expense(20000, "infrastructure", "fee")
        self.book.expense(20000, "infrastructure", "fee")
        fresh = GrowthBook(self.root, clock=lambda: self.now)
        s = fresh.status()
        self.assertEqual(s["net_pnl_thb"], -20000)
        self.assertIn("daily_loss_lock", s["reasons"])
        with self.assertRaises(SafetyError):
            fresh.initialize(1e6, "reset")

    def test_fx_explicit_revalues_each_currency_without_assumed_peg(self):
        with self.assertRaises(SafetyError):
            self.account(currency="USDT", amount=1000)
        self.book.set_fx("USDT", 35, "fx")
        self.account(currency="USDT", amount=1000)
        s = self.book.set_fx("USDT", 34, "fx-down")
        self.assertEqual(s["net_pnl_thb"], -1000)
        self.assertNotIn("USD", s["fx"])

    def test_fees_in_equity_are_not_subtracted_again(self):
        self.account()
        s = self.book.report("alpha", "fees-included", equity=499000, open_risk=0, as_of=self.now,
                             source="offline_test_fixture", costs={"fees": 1000}, realized=-1000)
        self.assertEqual(s["net_pnl_thb"], -1000)
        self.assertEqual(s["accounts"][0]["costs"]["fees"], 1000)

    def test_daily_lock_latches_after_recovery_and_requires_review(self):
        self.account()
        self.report(480000)
        s = self.report(510000, key="recovery")
        self.assertIn("daily_loss_lock", s["reasons"])
        s = self.book.resume("ตรวจสอบข้อมูลกับบัญชีจำลองแล้ว", "resume")
        self.assertEqual(s["status"], "ready")

    def test_overnight_loss_not_hidden_by_first_quote_of_day(self):
        self.account()
        self.report(500000)
        self.now += 86400
        s = self.report(470000, key="next-day")
        self.assertAlmostEqual(s["daily_return_pct"], -3)
        self.assertIn("daily_loss_lock", s["reasons"])

    def test_hard_lock_cannot_be_reset_by_restart_new_day_or_deposit(self):
        self.account()
        self.report(390000)
        self.now += 86400
        self.report(390000, key="next-day")
        with self.assertRaises(SafetyError):
            self.book.resume("investigated and reviewed", "resume")
        self.assertIn("drawdown_lock", GrowthBook(self.root, clock=lambda: self.now).status()["reasons"])

    def test_drawdown_halves_position_risk_budget(self):
        self.account()
        self.report(450000)
        self.assertEqual(self.book.status()["risk_multiplier"], .5)
        self.assertEqual(self.book.status()["per_trade_limit_thb"], 2375)

    def test_stale_account_blocks_every_other_engine(self):
        self.account()
        self.now += 121
        with self.assertRaises(SafetyError):
            self.account("hummingbot", amount=10000)
        self.assertIn("alpha: stale", self.book.status()["reasons"])

    def test_invalid_old_future_and_conflicting_reports_rejected(self):
        self.account()
        for n in (float("nan"), float("inf")):
            with self.assertRaises(SafetyError):
                self.report(n)
        for stamp in (self.now - 121, self.now + 6):
            with self.assertRaises(SafetyError):
                self.report(500000, stamp=stamp)
        self.report(500001)
        with self.assertRaises(SafetyError):
            self.report(600000)
        self.assertEqual(self.book.status()["net_pnl_thb"], 1)

    def test_total_allocations_cannot_exceed_capital(self):
        self.account(amount=700000)
        with self.assertRaises(SafetyError):
            self.account("other", amount=300001)

    def test_live_increases_always_blocked(self):
        with self.assertRaises(SafetyError):
            live_increase_guard("live")
        with self.assertRaises(SafetyError):
            self.book.assert_increase("live")

    def test_unprotected_and_oversized_intents_blocked(self):
        self.account()
        with self.assertRaises(SafetyError):
            self.book.reserve("alpha", "no-stop", "BTC", 1, 100, protective_stop=False)
        with self.assertRaises(SafetyError):
            self.book.reserve("alpha", "too-big", "BTC", 5001, 10000, protective_stop=True)

    def test_concurrent_reservations_cannot_overspend_total_risk(self):
        self.account()
        def attempt(n):
            try:
                self.book.reserve("alpha", "order-" + str(n), "BTC", 5000, 10000, protective_stop=True)
                return True
            except SafetyError:
                return False
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(attempt, range(8)))
        self.assertEqual(sum(results), 4)
        self.assertEqual(self.book.status()["open_risk_thb"], 20000)

    def test_unknown_order_holds_survive_restart_and_never_auto_expire(self):
        self.account()
        self.book.reserve("alpha", "pending", "BTC", 5000, 10000, protective_stop=True)
        with self.assertRaises(SafetyError):
            self.book.reserve("alpha", "pending", "BTC", 5000, 10000, protective_stop=True)
        self.now += 121
        self.report(500000)
        s = self.book.status()
        self.assertEqual(s["open_risk_thb"], 5000)
        self.assertIn("pending: unresolved_order", s["reasons"])
        s = self.book.report("alpha", "reconciled", equity=500000, open_risk=4000, as_of=self.now,
                             source="offline_test_fixture", settled_intents=["pending"])
        self.assertEqual(s["open_risk_thb"], 4000)
        self.assertEqual(s["status"], "ready")

    def test_halt_blocks_increases_and_does_not_erase_account(self):
        self.account()
        (self.root / "HALT_ALL_TRADING.lock").touch()
        with self.assertRaises(SafetyError):
            self.book.reserve("alpha", "halted", "BTC", 10, 100, protective_stop=True)
        self.assertEqual(self.book.status()["equity_thb"], 1e6)

    def test_paper_gap_losses_exceed_the_planned_stop_and_are_accounted(self):
        self.account("research", 100000, engine="day_trader")
        self.book.paper_order("research", "ticket", "TSLA", 100, 100, 95, 110)
        s = self.book.paper_marks("research", "gap", {"TSLA": 50})
        a = s["accounts"][0]
        self.assertEqual(a["positions"], [])
        self.assertLess(a["realized_native"], -5000)
        self.assertAlmostEqual(s["net_pnl_thb"], a["realized_native"], delta=.01)

    def test_paper_stop_rejected_if_missing_or_inverted(self):
        self.account("research", 100000, engine="day_trader")
        for stop in (None, 0, 101):
            with self.assertRaises(SafetyError):
                self.book.paper_order("research", "bad-ticket", "TSLA", 100, 100, stop, 110)

    def test_paper_exit_works_while_paused(self):
        self.account("research", 100000, engine="day_trader")
        self.book.paper_order("research", "ticket", "TSLA", 100, 100, 95, 110)
        self.book.pause("pause")
        s = self.book.paper_marks("research", "target", {"TSLA": 120})
        self.assertEqual(s["accounts"][0]["positions"], [])
        self.assertIn("manual_pause", s["reasons"])

    def test_closed_paper_desk_releases_cash_once_without_inventing_income(self):
        self.account('desk', 100000, engine='day_trader')
        self.book.close_paper_desk('desk', 'close')
        s = self.book.close_paper_desk('desk', 'close')
        self.assertEqual((s['unallocated_thb'], s['net_pnl_thb']), (1e6, 0))
        with self.assertRaises(SafetyError):
            self.book.close_paper_desk('desk', 'another-close')
        with self.assertRaises(SafetyError):
            self.book.paper_order('desk', 'closed-order', 'TSLA', 1, 100, 95, 110)
        with self.assertRaises(SafetyError):
            self.book.paper_marks('desk', 'closed-mark', {})

    def test_retry_scenario_fill_and_exit_cannot_duplicate_cash_or_positions(self):
        self.account('desk', 100000, engine='day_trader')
        first = self.book.paper_order('desk', 'entry', 'TSLA', 100, 100, 95, 110)
        retry = self.book.paper_order('desk', 'entry', 'TSLA', 100, 100, 95, 110)
        self.assertEqual(first['equity_thb'], retry['equity_thb'])
        self.assertEqual(len(retry['accounts'][0]['positions']), 1)
        first = self.book.paper_marks('desk', 'exit', {'TSLA': 50})
        retry = self.book.paper_marks('desk', 'exit', {'TSLA': 50})
        self.assertEqual(first['equity_thb'], retry['equity_thb'])
        self.assertEqual(retry['accounts'][0]['positions'], [])

    def test_equity_drop_below_existing_risk_budget_blocks_lease_and_new_risk(self):
        self.account()
        self.report(499000, risk=20000)
        self.assertIn('open_risk_limit', self.book.status()['reasons'])
        with self.assertRaises(SafetyError):
            self.book.assert_increase()


if __name__ == "__main__":
    unittest.main()
