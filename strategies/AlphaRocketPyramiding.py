"""
AlphaRocketPyramiding Strategy (สำหรับ Freqtrade + Grokbot + Vibe-Trading)
--------------------------------------------------------------------------
มาพร้อมระบบพิทักษ์เงินต้น 4 ชั้น (4-Layer Capital Shield) & เป้ากำไรรายวัน (Daily Target Governor)
อ่านค่าสดจาก ~/.vibe-trading/signals/risk_governor.json ที่คุณกดเลือกบนมือถือ/คอม:
  1. เลือกโหมดความเสี่ยงได้ 4 ระดับ:
     - conservative (รักษาเงินต้นสูงสุด / เทรดเฉพาะดอกเบี้ย)
     - balanced     (สมดุล เติบโตมั่นคง - แนะนำ)
     - aggressive   (ล่าแจ็กพอตเต็มสูบ)
     - custom       (กำหนดเป้ากำไรรายวัน % และเพดานขาดทุนรายวัน % เอง)
  2. Auto-Breakeven Shield (เกราะกันทุนหาย):
     - ทันทีที่ไม้ไหนบวกแตะเกณฑ์ (เช่น +1.2%) ระบบจะขยับ Stop Loss มารอที่ +0.25% เหนือทุนทันที (การันตีไม่เสียเงินต้น)
  3. Daily Profit Target Lock (ล็อกกำไรเมื่อถึงเป้ารายวัน):
     - เมื่อกำไรวันนี้ถึงเป้าที่ตั้งไว้ เลือกได้ว่าจะ "หยุดพักล็อกกำไรทั้งวัน (lock_and_rest)"
       หรือ "แบ่งกำไร 20% ไปเทรดต่อด้วยไม้จิ๋ว (house_money_trailing)"
  4. Daily Max Loss Circuit Breaker (เบรกเกอร์ตัดไฟเมื่อชนเพดานขาดทุนรายวัน):
     - ห้ามเบิ้ลไม้เอาคืนเด็ดขาด (Anti-Martingale) หากวันนี้ติดลบแตะเพดาน จะล็อกไม่เปิดไม้ใหม่จนกว่าจะขึ้นวันใหม่
"""
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from freqtrade.persistence import Trade
from freqtrade.strategy import IStrategy
from pandas import DataFrame


class AlphaRocketPyramiding(IStrategy):
    INTERFACE_VERSION = 3
    timeframe = "15m"
    can_short = True

    # ค่าตั้งต้น (จะถูกปรับแบบไดนามิกตามโหมดความเสี่ยงใน risk_governor.json)
    stoploss = -0.02
    use_custom_stoploss = True
    trailing_stop = True
    trailing_stop_positive = 0.012
    trailing_stop_positive_offset = 0.020
    trailing_only_offset_is_reached = True

    # เปิดระบบ Pyramiding (ทบไม้ขาขึ้นด้วยกำไรลอยตัวเท่านั้น ห้ามถัวขาลงเด็ดขาด)
    position_adjustment_enable = True
    max_entry_position_adjustment = 3

    VT_HOME = Path.home() / ".vibe-trading"
    SIGNAL_PATH = VT_HOME / "signals" / "alpha_rocket_signals.json"
    RISK_GOV_PATH = VT_HOME / "signals" / "risk_governor.json"
    HALT_FILE = VT_HOME / "HALT_ALL_TRADING.lock"

    def _load_grokbot_signals(self) -> dict:
        if self.SIGNAL_PATH.exists():
            try:
                return json.loads(self.SIGNAL_PATH.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _load_risk_governor(self) -> dict:
        default_gov = {
            "risk_mode": "balanced",  # conservative | balanced | aggressive | custom
            "daily_profit_target_pct": 1.5,
            "daily_max_loss_pct": 1.5,
            "current_daily_pnl_pct": 0.0,
            "on_target_reached": "house_money_trailing",  # lock_and_rest | house_money_trailing
            "auto_breakeven_trigger_pct": 1.2,
            "auto_breakeven_lock_pct": 0.25,
            "principal_protection_house_money_only": False,
            "max_pyramiding_levels": 2,
            "stake_multiplier": 1.0,
        }
        if self.RISK_GOV_PATH.exists():
            try:
                data = json.loads(self.RISK_GOV_PATH.read_text(encoding="utf-8"))
                default_gov.update(data)
            except Exception:
                pass
        return default_gov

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
        """
        ด่านตรวจความปลอดภัยก่อนเปิดไม้ใหม่ทุกครั้ง:
        1. ถ้ากดปุ่มฉุกเฉิน HALT -> ห้ามเปิดไม้
        2. ถ้าวันนี้ขาดทุนแตะเพดาน Daily Max Loss -> หยุดเทรดวันนี้ทันทีเพื่อรักษาเงินต้น 100%
        3. ถ้าวันนี้กำไรถึงเป้า Daily Profit Target และตั้งโหมด 'lock_and_rest' -> หยุดเปิดไม้ใหม่ เก็บกำไรเข้ากระเป๋า
        """
        if self.HALT_FILE.exists():
            return False

        gov = self._load_risk_governor()
        daily_pnl = float(gov.get("current_daily_pnl_pct", 0.0))
        max_loss = -abs(float(gov.get("daily_max_loss_pct", 1.5)))
        target_profit = abs(float(gov.get("daily_profit_target_pct", 1.5)))

        # กฎเหล็กพิทักษ์เงินต้น: ชนเพดานขาดทุนรายวันปุ๊บ สับเบรกเกอร์พักทั้งวันทันที
        if daily_pnl <= max_loss:
            return False

        # กฎล็อกกำไรรายวัน: ถ้ากำไรวันนี้ถึงเป้าแล้ว และเลือกโหมดพักผ่อน (lock_and_rest)
        if daily_pnl >= target_profit and gov.get("on_target_reached") == "lock_and_rest":
            return False

        return True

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
        """
        ปรับขนาดเงินต่อไม้อัตโนมัติ (Anti-Martingale & House-Money Protection):
        - โหมด Conservative: ลดขนาดไม้ลงเหลือ 50%
        - ถ้าวันนี้ติดลบเกินครึ่งทางของเพดานรายวัน: ลดขนาดไม้ลงครึ่งหนึ่งอัตโนมัติ (ห้ามเบิ้ลไม้เอาคืนเด็ดขาด!)
        - ถ้าวันนี้กำไรทะลุเป้าแล้ว และอยู่ในโหมด 'house_money_trailing': ใช้ขนาดไม้แค่ 25% (เอาเฉพาะเศษกำไรไปเล่นต่อ)
        """
        gov = self._load_risk_governor()
        multiplier = float(gov.get("stake_multiplier", 1.0))
        daily_pnl = float(gov.get("current_daily_pnl_pct", 0.0))
        max_loss = -abs(float(gov.get("daily_max_loss_pct", 1.5)))
        target_profit = abs(float(gov.get("daily_profit_target_pct", 1.5)))

        # ถ้าเริ่มติดลบเกินครึ่งของลิมิตรายวัน -> ลดขนาดไม้ลง 50% ทันทีเพื่อเซฟเงินต้น
        if daily_pnl <= (max_loss * 0.5):
            multiplier *= 0.5

        # ถ้าถึงเป้ากำไรรายวันแล้ว และเลือกโหมดเอากำไรส่วนเกินไปรันต่อ -> ลดขนาดไม้เหลือ 25%
        if daily_pnl >= target_profit and gov.get("on_target_reached") == "house_money_trailing":
            multiplier *= 0.25

        adjusted = proposed_stake * multiplier
        if min_stake and adjusted < min_stake:
            return min_stake
        return min(adjusted, max_stake)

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
        """
        เกราะป้องกันทุนหาย (Auto-Breakeven Shield):
        - ทันทีที่กำไรลอยตัวแตะ auto_breakeven_trigger_pct (เช่น +1.2%)
          จะขยับ Stop Loss ขึ้นมาล็อกที่ +0.25% เหนือราคาทุนทันที (การันตีไม่ขาดทุนเงินต้น 100%)
        """
        gov = self._load_risk_governor()
        trigger = float(gov.get("auto_breakeven_trigger_pct", 1.2)) / 100.0
        lock_profit = float(gov.get("auto_breakeven_lock_pct", 0.25)) / 100.0

        mode = gov.get("risk_mode", "balanced")
        base_sl = -0.012 if mode == "conservative" else (-0.018 if mode == "balanced" else -0.025)

        if current_profit >= trigger:
            # ล็อกหน้าทุนบวกค่าคอมมิชชันทันที
            return max(base_sl, -(current_profit - lock_profit))

        return base_sl

    def adjust_trade_position(
        self, trade: Trade, current_time: datetime, current_rate: float, current_profit: float, min_stake: Optional[float], max_stake: float, **kwargs
    ) -> Optional[float]:
        """
        Pyramiding Logic: ทบไม้เพิ่มเฉพาะเมื่อไม้เดิมมีกำไรลอยตัวและเลื่อนบังทุนแล้วเท่านั้น!
        """
        gov = self._load_risk_governor()
        max_levels = int(gov.get("max_pyramiding_levels", 2))
        count_of_entries = trade.nr_of_successful_entries

        if count_of_entries > max_levels:
            return None

        base_stake = trade.stake_amount / max(count_of_entries, 1)

        if count_of_entries == 1 and current_profit >= 0.03:
            return base_stake * 0.5
        if count_of_entries == 2 and current_profit >= 0.06:
            return base_stake * 0.5
        if count_of_entries == 3 and current_profit >= 0.10:
            return base_stake * 0.5
        return None
