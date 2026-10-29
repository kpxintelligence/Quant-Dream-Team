"""Two-venue spot paper arbitrage; never accepts a live or DEX connector.

Uses the two paper connectors' public order books directly. Upstream's generic
arbitrage rate loader cannot import the *_paper_trade aliases as exchange modules.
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


class QDTPaperArbConfig(StrategyV2ConfigBase):
    script_file_name: str = 'qdt_paper_arb.py'
    controllers_config: List[str] = []
    exchange: str = 'binance_paper_trade'
    exchange_2: str = 'kucoin_paper_trade'
    trading_pair: str = 'ETH-USDT'
    budget_quote: Decimal = Field(Decimal('1000'), gt=0, le=1000000)
    min_profitability: Decimal = Field(Decimal('0.005'), gt=0, le=Decimal('0.1'))
    loss_limit_quote: Decimal = Field(Decimal('20'), gt=0)

    @field_validator('exchange', 'exchange_2')
    @classmethod
    def paper_only(cls, value):
        if value not in {'binance_paper_trade', 'kucoin_paper_trade', 'kraken_paper_trade', 'gate_io_paper_trade'}:
            raise ValueError('Paper connector required')
        return value

    def update_markets(self, markets: MarketDict) -> MarketDict:
        for name in (self.exchange, self.exchange_2):
            markets[name] = markets.get(name, set()) | {self.trading_pair}
        return markets


class QDTPaperArb(qdt_guard.GuardedTicks, StrategyV2Base):
    def __init__(self, connectors, config: QDTPaperArbConfig):
        super().__init__(connectors, config)
        self.config = config
        self._seeded = False
        self._peak = config.budget_quote
        self._pending = set()
        self._next_trade = 0
        self._last_report = 0

    def on_tick(self):
        if not qdt_guard.check(self):
            return
        names = (self.config.exchange, self.config.exchange_2)
        base, quote = self.config.trading_pair.split('-')
        prices = {name: self.connectors[name].get_price_by_type(self.config.trading_pair, PriceType.MidPrice) for name in names}
        if any(not value.is_finite() or value <= 0 for value in prices.values()):
            return
        if not self._seeded:
            for name in names:
                self.connectors[name].set_balance(quote, self.config.budget_quote / 4)
                self.connectors[name].set_balance(base, self.config.budget_quote / 4 / prices[name])
            self._seeded = True
        equity = sum(self.connectors[name].get_balance(quote) + self.connectors[name].get_balance(base) * prices[name] for name in names)
        self._peak = max(self._peak, equity)
        if self._pub and self.current_timestamp - self._last_report >= 5:
            self._pub({'qdt-paper': {'performance': {'global_pnl_quote': float(equity - self.config.budget_quote),
                       'equity_quote': float(equity), 'drawdown_quote': float(self._peak - equity)},
                       'custom_info': {'mode': 'paper', 'qdt_state': 'running', 'qdt_updated_at': time.time(),
                                       'basis': 'two paper wallets; mark-to-market including simulated fees'}}})
            self._last_report = self.current_timestamp
        if self._peak - equity >= self.config.loss_limit_quote:
            self._qdt_stopped = True
            HummingbotApplication.main_application().stop()
            return
        if self._pending or self.current_timestamp < self._next_trade:
            return
        for buy_name, sell_name in (names, names[::-1]):
            buy, sell = self.connectors[buy_name], self.connectors[sell_name]
            ask, bid = buy.get_price(self.config.trading_pair, True), sell.get_price(self.config.trading_pair, False)
            if not ask.is_finite() or not bid.is_finite() or min(ask, bid) <= 0:
                continue
            amount = self.config.budget_quote * Decimal('0.05') / ask
            candidates = [OrderCandidate(trading_pair=self.config.trading_pair, is_maker=False,
                          order_type=OrderType.MARKET, order_side=side, amount=amount, price=price)
                          for side, price in ((TradeType.BUY, ask), (TradeType.SELL, bid))]
            candidates = [connector.budget_checker.adjust_candidate(candidate, all_or_none=True)
                          for connector, candidate in zip((buy, sell), candidates)]
            amount = min(candidate.amount for candidate in candidates)
            if amount <= 0:
                continue
            fees = [connector.get_fee(base, quote, OrderType.MARKET, side, amount, price, is_maker=False)
                    for connector, side, price in ((buy, TradeType.BUY, ask), (sell, TradeType.SELL, bid))]
            if any(fee.flat_fees for fee in fees):
                continue  # Unknown flat-fee conversion is not assumed to be zero.
            net_edge = bid * (1 - fees[1].percent) / (ask * (1 + fees[0].percent)) - 1
            if net_edge < self.config.min_profitability + Decimal('0.002'):
                continue  # Extra 0.2% slippage assumption, not a guaranteed execution price.
            self._pending.add(self.buy(buy_name, self.config.trading_pair, amount, OrderType.MARKET))
            self._pending.add(self.sell(sell_name, self.config.trading_pair, amount, OrderType.MARKET))
            self._next_trade = self.current_timestamp + 60
            break

    def did_complete_buy_order(self, event):
        self._pending.discard(event.order_id)

    def did_complete_sell_order(self, event):
        self._pending.discard(event.order_id)

    def did_fail_order(self, event):
        self._qdt_stopped = True
        self.logger().warning('Paper arbitrage leg failed; stopping for reconciliation')
        HummingbotApplication.main_application().stop()

    async def on_stop(self):
        publisher = self._pub
        await super().on_stop()
        qdt_guard.report_state(publisher, 'stopped')
