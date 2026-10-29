"""
AlphaRocketPyramiding Strategy (สำหรับ Freqtrade + Grokbot + Vibe-Trading)
--------------------------------------------------------------------------
- เฝ้ากราฟระดับวินาที ตัดขาดทุนแผลเล็กไว (-2%)
- เมื่อถูกทาง จะเลื่อน Stop Loss มาบังหน้าทุนอัตโนมัติ (Risk-Free Trade)
- เปิดระบบ Pyramiding (position_adjustment_enable = True) เอาเฉพาะ "กำไรลอยตัว" ทบไม้เพิ่มสูงสุด 3 ชั้น
- รับรายชื่อเหรียญและทิศทาง (Bias) ที่ผ่านการสแกน Liquidation Squeeze / Alpha Zoo จาก Grokbot
"""
import json
from pathlib import Path
from freqtrade.strategy import IStrategy
from pandas import DataFrame


class AlphaRocketPyramiding(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "15m"
    can_short = True

    # ยอมแพ้แผลเล็กแค่ 2% ต่อไม้ แต่ปล่อยกำไรวิ่งยาว (Asymmetric Payoff)
    stoploss = -0.02
    trailing_stop = True
    trailing_stop_positive = 0.015
    trailing_stop_positive_offset = 0.025
    trailing_only_offset_is_reached = True

    # เปิดระบบ Pyramiding (ทบไม้ขาขึ้นด้วยกำไรลอยตัวสูงสุด 3 ครั้ง)
    position_adjustment_enable = True
    max_entry_position_adjustment = 3

    SIGNAL_PATH = Path.home() / ".vibe-trading" / "signals" / "alpha_rocket_signals.json"

    def _load_grokbot_signals(self) -> dict:
        if self.SIGNAL_PATH.exists():
            try:
                return json.loads(self.SIGNAL_PATH.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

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
                & (pair_bias != "short_only")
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

    def adjust_trade_position(
        self, trade, current_time, current_rate, current_profit, min_stake, max_stake, **kwargs
    ):
        """
        Pyramiding Logic: ทบไม้เพิ่มเฉพาะเมื่อไม้เดิมมีกำไรลอยตัวแล้วเท่านั้น!
        - กำไรเกิน +3% -> ทบไม้ที่ 1 (เพิ่ม 50% ของไม้แรก)
        - กำไรเกิน +6% -> ทบไม้ที่ 2 (เพิ่มอีก 50% ของไม้แรก)
        - กำไรเกิน +10% -> ทบไม้ที่ 3 (เพิ่มอีก 50% ของไม้แรก)
        """
        count_of_entries = trade.nr_of_successful_entries
        base_stake = trade.stake_amount / max(count_of_entries, 1)

        if count_of_entries == 1 and current_profit >= 0.03:
            return base_stake * 0.5
        if count_of_entries == 2 and current_profit >= 0.06:
            return base_stake * 0.5
        if count_of_entries == 3 and current_profit >= 0.10:
            return base_stake * 0.5
        return None
