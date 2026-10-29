"""Real Freqtrade model/strategy compatibility, with an in-memory DB and fake quotes."""

import sys
import tempfile
from pathlib import Path
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from freqtrade.persistence import Trade, init_db
from freqtrade.strategy import stoploss_from_open
from strategies.AlphaRocketPyramiding import AlphaRocketPyramiding
from quant_core.state import atomic_json

with (
    tempfile.TemporaryDirectory() as tmp,
    patch("socket.create_connection", side_effect=AssertionError("Network forbidden")),
):
    root = Path(tmp)
    now = datetime.now(timezone.utc)
    init_db("sqlite://")
    bot = AlphaRocketPyramiding(
        {"dry_run": True, "dry_run_wallet": 1000, "stake_currency": "USDT"}
    )
    bot.VT_HOME = root
    bot.RISK_GOV_PATH = root / "risk.json"
    bot.HALT_FILE = root / "HALT_ALL_TRADING.lock"
    atomic_json(
        bot.RISK_GOV_PATH,
        {
            "daily_max_loss_pct": 1.5,
            "daily_profit_target_pct": 1.5,
            "stake_multiplier": 1,
            "on_target_reached": "lock_and_rest",
        },
    )
    trade = Trade(
        exchange="binance",
        pair="BTC/USDT:USDT",
        open_rate=100,
        amount=1,
        stake_amount=50,
        leverage=2,
        is_short=False,
        fee_open=0.001,
        fee_close=0.001,
        open_date=now,
        trading_mode="futures",
    )
    trade.recalc_open_trade_value()
    Trade.session.add(trade)
    Trade.session.commit()
    bot.dp = SimpleNamespace(
        ticker=lambda pair: {
            "timestamp": now.timestamp() * 1000,
            "bid": 110,
            "ask": 110.1,
        }
    )
    _, state = bot._risk_state(now)
    assert abs(state["unrealized_usd"] - 9.79) < 1e-6, state
    assert abs(state["equity_usd"] - 1009.79) < 1e-6, state
    assert state["current_daily_pnl_pct"] == 0, state
    assert bot.custom_stoploss(
        trade.pair, trade, now, 110, 0.03, False
    ) == stoploss_from_open(0.0025, 0.03, is_short=False, leverage=2)
    bot.HALT_FILE.touch()
    assert bot._increase_gate(now) is None
    assert (
        bot.custom_stake_amount(trade.pair, now, 110, 100, 5, 100, 2, None, "long") == 0
    )
    print(
        "PASS Freqtrade 2026.9: real Trade accounting, isolated state, strategy load, stop helper, HALT gate"
    )
