"""Paper-only spot market maker using Hummingbot's real market feed and simulator.

Based on Hummingbot's Apache-2.0 simple_pmm pattern; this script refuses live connectors.
"""
from decimal import Decimal
import time
from typing import List
from pydantic import Field, field_validator
from hummingbot.client.hummingbot_application import HummingbotApplication
from hummingbot.core.data_type.common import MarketDict, OrderType, PriceType, TradeType
from hummingbot.core.data_type.order_candidate import OrderCandidate
from hummingbot.strategy.strategy_v2_base import StrategyV2Base, StrategyV2ConfigBase
from scripts import qdt_guard


class QDTPaperMMConfig(StrategyV2ConfigBase):
    script_file_name: str = 'qdt_paper_mm.py'
    controllers_config: List[str] = []
    exchange: str = 'binance_paper_trade'
    trading_pair: str = 'ETH-USDT'
    budget_quote: Decimal = Field(Decimal('1000'), gt=0, le=1000000)
    spread: Decimal = Field(Decimal('0.005'), gt=0, le=Decimal('0.1'))
    loss_limit_quote: Decimal = Field(Decimal('20'), gt=0)
    order_refresh_time: int = Field(30, ge=10)

    @field_validator('exchange')
    @classmethod
    def paper_only(cls, value):
        if value not in {'binance_paper_trade', 'kucoin_paper_trade', 'kraken_paper_trade', 'gate_io_paper_trade'}:
            raise ValueError('This strategy only accepts paper trading connectors')
        return value

    def update_markets(self, markets: MarketDict) -> MarketDict:
        markets[self.exchange] = markets.get(self.exchange, set()) | {self.trading_pair}
        return markets


class QDTPaperMM(qdt_guard.GuardedTicks, StrategyV2Base):
    def __init__(self, connectors, config: QDTPaperMMConfig):
        super().__init__(connectors, config)
        self.config = config
        self._seeded = False
        self._next_quote = 0
        self._peak = config.budget_quote
        self._last_report = 0

    def on_tick(self):
        if not qdt_guard.check(self):
            return
        connector = self.connectors[self.config.exchange]
        price = connector.get_price_by_type(self.config.trading_pair, PriceType.MidPrice)
        if not price.is_finite() or price <= 0:
            return
        base, quote = self.config.trading_pair.split('-')
        if not self._seeded:
            connector.set_balance(base, self.config.budget_quote / 2 / price)
            connector.set_balance(quote, self.config.budget_quote / 2)
            self._seeded = True
        equity = connector.get_balance(quote) + connector.get_balance(base) * price
        self._peak = max(self._peak, equity)
        if self._pub and self.current_timestamp - self._last_report >= 5:
            self._pub({'qdt-paper': {'performance': {
                'global_pnl_quote': float(equity - self.config.budget_quote),
                'equity_quote': float(equity),
                'drawdown_quote': float(self._peak - equity),
            }, 'custom_info': {'mode': 'paper', 'qdt_state': 'running', 'qdt_updated_at': time.time(),
                              'basis': 'mark-to-market; simulator balances include trading fees'}}})
            self._last_report = self.current_timestamp
        if self._peak - equity >= self.config.loss_limit_quote:
            self._qdt_stopped = True
            HummingbotApplication.main_application().stop()
            return
        if self.current_timestamp < self._next_quote:
            return
        for order in self.get_active_orders(self.config.exchange):
            self.cancel(self.config.exchange, order.trading_pair, order.client_order_id)
        # Let cancellations settle before allocating the next pair of orders.
        if self.get_active_orders(self.config.exchange):
            self._next_quote = self.current_timestamp + 2
            return
        amount = self.config.budget_quote * Decimal('0.05') / price
        orders = [OrderCandidate(
            trading_pair=self.config.trading_pair, is_maker=True, order_type=OrderType.LIMIT,
            order_side=side, amount=amount, price=price * (1 + direction * self.config.spread)
        ) for side, direction in ((TradeType.BUY, -1), (TradeType.SELL, 1))]
        for order in connector.budget_checker.adjust_candidates(orders, all_or_none=True):
            if order.amount <= 0:
                continue
            method = self.buy if order.order_side == TradeType.BUY else self.sell
            method(self.config.exchange, self.config.trading_pair, order.amount, order.order_type, order.price)
        self._next_quote = self.current_timestamp + self.config.order_refresh_time

    async def on_stop(self):
        publisher = self._pub
        await super().on_stop()
        qdt_guard.report_state(publisher, 'stopped')
