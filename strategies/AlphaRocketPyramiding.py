"""Breakout strategy with one shared risk gate for entry and pyramiding.
Stops reduce risk but cannot guarantee prices, fills, or capital preservation.
"""

import os
import re
import sys
import urllib.request
import hashlib
import uuid
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from freqtrade.persistence import Trade
from freqtrade.strategy import IStrategy, stoploss_from_open
from pandas import DataFrame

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
    file_lock,
    number,
    read_json,
    state_dir,
)
from quant_core.accounting import reference_capital, risk_numbers, utc_day
from quant_core.growth import GrowthBook, live_increase_guard

SAFE_NTFY_RE = re.compile(r"^[A-Za-z0-9_-]{3,64}$")


class AlphaRocketPyramiding(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "15m"
    can_short = True

    stoploss = -0.02
    use_custom_stoploss = True
    trailing_stop = True
    trailing_stop_positive = 0.012
    trailing_stop_positive_offset = 0.020
    trailing_only_offset_is_reached = True

    # Exchange support, order type and stop execution must be verified per market.
    order_types = {
        "entry": "limit",
        "exit": "market",
        "emergency_exit": "market",
        "force_exit": "market",
        "force_entry": "market",
        "stoploss": "market",
        "stoploss_on_exchange": True,
        "stoploss_on_exchange_interval": 60,
    }

    position_adjustment_enable = True
    max_entry_position_adjustment = 3

    VT_HOME = state_dir()
    SIGNAL_PATH = VT_HOME / "signals" / "alpha_rocket_signals.json"
    RISK_GOV_PATH = VT_HOME / "signals" / "risk_governor.json"
    SECRETS_FILE = VT_HOME / ".broker_secrets.env"
    HALT_FILE = VT_HOME / "HALT_ALL_TRADING.lock"

    def _notify_mobile(self, title: str, message: str):
        topic = os.getenv("NTFY_TOPIC", "").strip()
        if not topic and (self.VT_HOME / ".broker_secrets.env").exists():
            for line in (
                (self.VT_HOME / ".broker_secrets.env")
                .read_text(encoding="utf-8")
                .splitlines()
            ):
                if "NTFY_TOPIC=" in line:
                    topic = line.split("NTFY_TOPIC=", 1)[1].strip().strip('"')
        if not topic or not SAFE_NTFY_RE.fullmatch(topic):
            return
        safe_title = title.replace("\r", " ").replace("\n", " ")[:120]
        try:
            req = urllib.request.Request(
                f"https://ntfy.sh/{topic}",
                data=message.encode("utf-8"),
                headers={"Title": safe_title},
                method="POST",
            )
            urllib.request.urlopen(req, timeout=3)
        except Exception:
            pass

    def _load_grokbot_signals(self) -> dict:
        try:
            signals = read_json(self.SIGNAL_PATH)
            now = datetime.now(timezone.utc)
            return {
                pair: value
                for pair, value in signals.items()
                if isinstance(value, dict)
                and value.get("valid_until")
                and datetime.fromisoformat(value["valid_until"]).astimezone(
                    timezone.utc
                )
                > now
            }
        except Exception:
            return {}

    def _load_risk_governor(self) -> dict:
        gov = read_json(self.RISK_GOV_PATH)
        # Missing or malformed policy cannot silently enable risk.
        for field in (
            "daily_max_loss_pct",
            "daily_profit_target_pct",
            "stake_multiplier",
        ):
            number(gov.get(field), minimum=0.001)
        return gov

    def _risk_state(self, current_time):
        gov = self._load_risk_governor()
        capital = reference_capital(self.config)
        today = utc_day(current_time)
        closed = Trade.get_trades_proxy(is_open=False)
        opened = Trade.get_trades_proxy(is_open=True)
        realized = sum(
            number(t.close_profit_abs)
            for t in closed
            if t.close_date_utc and utc_day(t.close_date_utc) == today
        )
        total_closed = sum(number(t.close_profit_abs) for t in closed)
        unrealized = 0.0
        positions = []
        portfolio_risk = 0.0
        for trade in opened:
            ticker = self.dp.ticker(trade.pair)
            stamp = number(ticker.get("timestamp"), minimum=1) / 1000
            if not -10 <= current_time.timestamp() - stamp <= 120:
                raise SafetyError("Open position quote is stale")
            price = number(
                ticker.get("bid" if not trade.is_short else "ask"), minimum=0.000001
            )
            pnl = number(trade.calc_profit(price))
            unrealized += pnl
            stop = number(getattr(trade, "stop_loss", 0) or 0, minimum=0)
            # Missing protection is charged as full exposure, never as zero risk.
            risk_per_unit = abs(price - stop) if stop else price
            portfolio_risk += number(trade.amount, minimum=0) * (risk_per_unit + price * .002)
            positions.append(
                {
                    "symbol": trade.pair,
                    "side": "short" if trade.is_short else "long",
                    "stake_usd": number(trade.stake_amount, minimum=0),
                    "unrealized_usd": pnl,
                    "notional_usd": number(trade.amount, minimum=0) * price,
                    "notional_native": number(trade.amount, minimum=0) * price,
                }
            )
        partial_realized = sum(number(getattr(t, "realized_profit", 0)) for t in opened)
        # Partial realized gains are excluded from today's spendable profit budget.
        numbers = risk_numbers(realized, unrealized + min(0, partial_realized), capital)
        mode = "paper" if self.config.get("dry_run", True) else "live"
        runtime_path = self.VT_HOME / "signals" / ("alpha_risk_" + mode + ".json")
        with file_lock(str(runtime_path), self.VT_HOME):
            previous = read_json(runtime_path)
            same_day = previous.get("date") == today
            loss_locked = (same_day and previous.get("loss_locked", False)) or numbers[
                "current_daily_pnl_pct"
            ] <= -number(gov["daily_max_loss_pct"], minimum=0.001)
            profit_locked = (same_day and previous.get("profit_locked", False)) or (
                gov.get("on_target_reached") == "lock_and_rest"
                and numbers["current_daily_pnl_pct"]
                >= number(gov["daily_profit_target_pct"], minimum=0.001)
            )
            runtime = {
                **numbers,
                "date": today,
                "mode": mode,
                "updated_at": current_time.isoformat(),
                "loss_locked": bool(loss_locked),
                "profit_locked": bool(profit_locked),
                "data_status": "fresh",
                "positions": positions,
                "equity_usd": capital + total_closed + partial_realized + unrealized,
                "source": "Freqtrade strategy ledger + fresh quotes (not broker account equity)",
            }
            just_locked_loss = bool(loss_locked) and not (
                same_day and previous.get("loss_locked")
            )
            just_locked_profit = bool(profit_locked) and not (
                same_day and previous.get("profit_locked")
            )
            atomic_json(runtime_path, runtime)
        if just_locked_loss or just_locked_profit:
            self._notify_mobile(
                "Quant Risk Gate",
                f"Alpha {mode}: {'daily loss limit' if just_locked_loss else 'profit target lock'}; new exposure blocked. Risk return {numbers['current_daily_pnl_pct']:.2f}%. Existing positions still require monitoring.",
            )
        # One observation per minute; history begins when this version is running.
        snapshot = {
            **runtime,
            "updated_at": current_time.replace(second=0, microsecond=0).isoformat(),
        }
        Journal(self.VT_HOME).snapshot(mode, "alpha", snapshot)
        self._growth_report(current_time, runtime, portfolio_risk)
        return gov, runtime

    def _growth_report(self, current_time, runtime, risk, settled=None):
        book = GrowthBook(self.VT_HOME)
        if not book.configured or not self.config.get("dry_run", True):
            return
        account_id = self.config.get("growth_account_id", "alpha-paper")
        accounts = {a['id']: a for a in book.status()['accounts']}
        account = accounts.get(account_id)
        if not account or account['engine'] != 'alpha' or account['currency'] != self.config.get('stake_currency', 'USDT'):
            raise SafetyError('Growth: allocate a dedicated Alpha paper account first')
        if abs(account['capital_native'] - reference_capital(self.config)) > .000001:
            raise SafetyError('Growth: Freqtrade paper wallet must match its allocation')
        payload = {'equity': runtime['equity_usd'], 'open_risk': risk,
                   'as_of': current_time.timestamp(), 'positions': runtime['positions'],
                   'source': 'freqtrade_paper_ledger_fees_included', 'settled_intents': settled or [],
                   'costs': {'fees': None, 'funding': None, 'gas': 0, 'infrastructure': None}}
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:32]
        book.report(account_id, 'alpha-' + digest, **payload)
        self._growth_latest = (runtime, risk)

    def _growth_reserve(self, pair, notional, current_time):
        book = GrowthBook(self.VT_HOME)
        if not book.configured:
            return
        account_id = self.config.get('growth_account_id', 'alpha-paper')
        if book.pending(account_id, pair):
            raise SafetyError('Growth: unresolved entry for this pair')
        book.reserve(account_id, 'alpha-order-' + uuid.uuid4().hex, pair,
                     number(notional, minimum=0) * .022, notional,
                     protective_stop=self.order_types.get('stoploss_on_exchange') is True)

    def order_filled(self, pair, trade, order, current_time, **kwargs):
        book = GrowthBook(self.VT_HOME)
        if not book.configured or not self.config.get('dry_run', True):
            return
        entry_side = 'sell' if trade.is_short else 'buy'
        if getattr(order, 'ft_order_side', None) != entry_side or (getattr(order, 'remaining', 0) or 0) > 0:
            return
        try:
            self._risk_state(current_time)
            runtime, risk = self._growth_latest
            pending = book.pending(self.config.get('growth_account_id', 'alpha-paper'), pair)
            self._growth_report(current_time, runtime, risk, pending)
        except Exception:
            # Reservation survives failed reconciliation and blocks subsequent entries.
            pass

    def leverage(self, pair, current_time, current_rate, proposed_leverage, max_leverage, entry_tag, side, **kwargs):
        return 1.0 if GrowthBook(self.VT_HOME).configured else min(proposed_leverage, max_leverage)

    def _increase_gate(self, current_time):
        try:
            live_increase_guard('paper' if self.config.get('dry_run', True) else 'live')
            if self.HALT_FILE.exists():
                return None
            gov, state = self._risk_state(current_time)
            if state["loss_locked"] or state["profit_locked"]:
                return None
            book = GrowthBook(self.VT_HOME)
            if book.configured:
                book.assert_increase()
            return gov, state
        except Exception:
            return None

    def _stake_limit(self, proposed, minimum, maximum, gov, state):
        multiplier = number(gov["stake_multiplier"], minimum=0)
        pnl = state["current_daily_pnl_pct"]
        if pnl <= -number(gov["daily_max_loss_pct"]) * 0.5:
            multiplier *= 0.5
        if (
            pnl >= number(gov["daily_profit_target_pct"])
            and gov.get("on_target_reached") == "house_money_trailing"
        ):
            multiplier *= 0.25
        amount = min(
            number(proposed, minimum=0) * multiplier, number(maximum, minimum=0)
        )
        book = GrowthBook(self.VT_HOME)
        if book.configured:
            summary = book.status()
            fx = number(summary['fx'].get(self.config.get('stake_currency', 'USDT')), minimum=.000001)
            # 2% initial stop plus 0.2% cost allowance, measured in base currency.
            amount = min(amount, summary['per_trade_limit_thb'] / fx / .022,
                         max(0, summary['open_risk_limit_thb'] - summary['open_risk_thb']) / fx / .022)
        if gov.get("principal_protection_house_money_only"):
            committed = sum(p["stake_usd"] for p in state["positions"])
            amount = min(
                amount,
                max(
                    0,
                    state["realized_today_usd"]
                    + min(0, state["unrealized_usd"])
                    - committed,
                ),
            )
        return amount if amount >= (minimum or 0) else 0.0

    def bot_loop_start(self, current_time, **kwargs):
        try:
            self._risk_state(current_time)
        except Exception:
            # Entry/adjustment gates also check directly and fail closed.
            pass

    def populate_indicators(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe["ema20"] = dataframe["close"].ewm(span=20, adjust=False).mean()
        dataframe["ema50"] = dataframe["close"].ewm(span=50, adjust=False).mean()
        dataframe["vol_ma20"] = dataframe["volume"].rolling(20).mean()
        dataframe["high_20"] = dataframe["high"].rolling(20).max().shift(1)
        dataframe["low_20"] = dataframe["low"].rolling(20).min().shift(1)
        return dataframe

    def populate_entry_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        pair = metadata["pair"]
        signals = self._load_grokbot_signals()
        pair_bias = signals.get(pair, {}).get("bias", "neutral")

        dataframe.loc[
            (
                (dataframe["close"] > dataframe["high_20"])
                & (dataframe["ema20"] > dataframe["ema50"])
                & (dataframe["volume"] > dataframe["vol_ma20"] * 1.5)
                & (pair_bias == "long")
            ),
            "enter_long",
        ] = 1

        dataframe.loc[
            (
                (dataframe["close"] < dataframe["low_20"])
                & (dataframe["ema20"] < dataframe["ema50"])
                & (dataframe["volume"] > dataframe["vol_ma20"] * 1.5)
                & (pair_bias == "short")
            ),
            "enter_short",
        ] = 1

        return dataframe

    def populate_exit_trend(self, dataframe: DataFrame, metadata: dict) -> DataFrame:
        dataframe.loc[(dataframe["close"] < dataframe["ema50"]), "exit_long"] = 1
        dataframe.loc[(dataframe["close"] > dataframe["ema50"]), "exit_short"] = 1
        return dataframe

    def confirm_trade_entry(
        self,
        pair: str,
        order_type: str,
        amount: float,
        rate: float,
        time_in_force: str,
        current_time: datetime,
        entry_tag: Optional[str],
        side: str,
        **kwargs,
    ) -> bool:
        if self._increase_gate(current_time) is None:
            return False
        try:
            if GrowthBook(self.VT_HOME).configured and side != 'long':
                return False
            self._growth_reserve(pair, number(amount, minimum=0) * number(rate, minimum=.000001), current_time)
            return True
        except Exception:
            return False

    def custom_stake_amount(
        self,
        pair: str,
        current_time: datetime,
        current_rate: float,
        proposed_stake: float,
        min_stake: Optional[float],
        max_stake: float,
        leverage: float,
        entry_tag: Optional[str],
        side: str,
        **kwargs,
    ) -> float:
        gate = self._increase_gate(current_time)
        if gate is None:
            return 0.0
        try:
            return self._stake_limit(proposed_stake, min_stake, max_stake, *gate)
        except Exception:
            return 0.0

    def custom_stoploss(
        self,
        pair: str,
        trade: Trade,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        after_fill: bool,
        **kwargs,
    ) -> Optional[float]:
        try:
            gov = self._load_risk_governor()
            trigger = (
                number(gov.get("auto_breakeven_trigger_pct", 1.2), minimum=0) / 100
            )
            lock = number(gov.get("auto_breakeven_lock_pct", 0.25), minimum=0) / 100
            if current_profit >= trigger and current_profit > lock:
                return stoploss_from_open(
                    lock,
                    current_profit,
                    is_short=trade.is_short,
                    leverage=trade.leverage,
                )
            return -0.012 if gov.get("risk_mode") == "conservative" else -0.018
        except Exception:
            return None  # Keep the existing stop if configuration is unreadable.

    def adjust_trade_position(
        self,
        trade,
        current_time,
        current_rate,
        current_profit,
        min_stake,
        max_stake,
        **kwargs,
    ):
        gate = self._increase_gate(current_time)
        if gate is None or trade.has_open_orders:
            return None
        gov, state = gate
        count = trade.nr_of_successful_entries
        if count > min(3, int(gov.get("max_pyramiding_levels", 2))) or count not in (
            1,
            2,
            3,
        ):
            return None
        if current_profit < {1: 0.03, 2: 0.06, 3: 0.10}[count]:
            return None
        try:
            amount = self._stake_limit(
                trade.stake_amount / count * 0.5, min_stake, max_stake, gov, state
            )
            if amount > 0 and GrowthBook(self.VT_HOME).configured:
                if trade.leverage != 1 or trade.is_short:
                    return None
                self._growth_reserve(trade.pair, amount, current_time)
            return amount if amount > 0 else None
        except Exception:
            return None

    def custom_exit(
        self,
        pair: str,
        trade: Trade,
        current_time: datetime,
        current_rate: float,
        current_profit: float,
        **kwargs,
    ) -> Optional[str]:
        """
        ⏱️ Hummingbot Triple-Barrier Time-Stop (ตัดจบเมื่อหมดเวลา):
        หากถือไม้ซิ่งเกินเวลาที่กำหนด (เช่น 6 ชั่วโมง) แล้วกราฟยังซึมไม่วิ่งไปถึงจุดเลื่อนบังทุน (+1.2%)
        ส่งสัญญาณปิดสถานะเมื่อถึงเวลา ราคาปิดจริงขึ้นกับตลาดและโบรกเกอร์
        """
        try:
            gov = self._load_risk_governor()
        except Exception:
            gov = {}
        max_hours = float(gov.get("time_stop_hours", 6.0))
        trigger_pct = float(gov.get("auto_breakeven_trigger_pct", 1.2)) / 100.0

        if trade.open_date_utc:
            open_dt = trade.open_date_utc
            if open_dt.tzinfo is None:
                open_dt = open_dt.replace(tzinfo=timezone.utc)
            now_dt = (
                current_time
                if current_time.tzinfo
                else current_time.replace(tzinfo=timezone.utc)
            )
            elapsed_hours = (now_dt - open_dt).total_seconds() / 3600.0
            if elapsed_hours >= max_hours and current_profit < trigger_pct:
                return "triple_barrier_time_stop"

        return None
