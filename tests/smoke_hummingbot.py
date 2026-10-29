"""Run inside the pinned Hummingbot image with --network none; no trading engine starts.

Exercises decision/failure paths against the installed native Hummingbot types.
Connectors, order submission, MQTT and application stop are synthetic test doubles.
"""
from decimal import Decimal as D
from types import SimpleNamespace
from unittest.mock import Mock, patch
import sys
import unittest

sys.path.insert(0, '/home/hummingbot')
from scripts.qdt_paper_arb import QDTPaperArb, QDTPaperArbConfig
from scripts.qdt_paper_mm import QDTPaperMMConfig


def strategy(bid2='103', flat_fee=False):
    connectors = {}
    for name, ask, bid in [('binance_paper_trade', '100', '99'), ('kucoin_paper_trade', '104', bid2)]:
        c = Mock()
        c.get_price_by_type.return_value = D('100')
        c.get_price.side_effect = lambda pair, is_buy, ask=ask, bid=bid: D(ask if is_buy else bid)
        c.get_balance.return_value = D('5')
        c.budget_checker.adjust_candidate.side_effect = lambda candidate, **kw: candidate
        c.get_fee.return_value = SimpleNamespace(percent=D('.001'), flat_fees=[1] if flat_fee else [])
        connectors[name] = c
    return SimpleNamespace(config=QDTPaperArbConfig(), connectors=connectors,
        _seeded=False, _peak=D('1000'), _pending=set(), _next_trade=0, _last_report=0,
        _pub=Mock(), current_timestamp=100, buy=Mock(return_value='buy-1'), sell=Mock(return_value='sell-1'))


class RuntimeContracts(unittest.TestCase):
    def test_paper_configs_reject_live_connectors(self):
        for cls in (QDTPaperArbConfig, QDTPaperMMConfig):
            with self.assertRaises(ValueError):
                cls(exchange='binance')

    @patch('scripts.qdt_paper_arb.qdt_guard.check', return_value=True)
    def test_profitable_pair_submits_equal_legs_then_waits(self, guard):
        bot = strategy()
        QDTPaperArb.on_tick(bot)
        self.assertEqual(bot.buy.call_count, 1)
        self.assertEqual(bot.sell.call_count, 1)
        self.assertEqual(bot.buy.call_args.args[2], bot.sell.call_args.args[2])
        self.assertEqual(bot._pending, {'buy-1', 'sell-1'})
        bot.current_timestamp += 120
        QDTPaperArb.on_tick(bot)
        self.assertEqual(bot.buy.call_count, 1)
        QDTPaperArb.did_complete_buy_order(bot, SimpleNamespace(order_id='buy-1'))
        self.assertEqual(bot._pending, {'sell-1'})

    @patch('scripts.qdt_paper_arb.qdt_guard.check', return_value=True)
    def test_no_edge_or_unconvertible_fee_never_orders(self, guard):
        for bot in (strategy('100'), strategy(flat_fee=True)):
            QDTPaperArb.on_tick(bot)
            bot.buy.assert_not_called(); bot.sell.assert_not_called()

    def test_failure_requests_stop_instead_of_replacing_failed_leg(self):
        bot = strategy(); bot.logger = Mock(return_value=Mock())
        with patch('scripts.qdt_paper_arb.HummingbotApplication.main_application') as app:
            QDTPaperArb.did_fail_order(bot, SimpleNamespace(order_id='sell-1'))
            app.return_value.stop.assert_called_once()
        self.assertTrue(bot._qdt_stopped)
        bot.buy.assert_not_called(); bot.sell.assert_not_called()


if __name__ == '__main__':
    unittest.main(verbosity=2)
