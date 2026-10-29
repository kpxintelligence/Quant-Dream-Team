"""
AlphaRocketPyramiding Strategy (สำหรับ Freqtrade + Grokbot + Vibe-Trading)
--------------------------------------------------------------------------
อัปเกรดระดับ Production (Zero-Gap Audit):
  1. คำนวณกำไร/ขาดทุนสุทธิของวันนี้แบบอัตโนมัติ (_sync_live_daily_pnl) จากประวัติเทรดจริงของ Freqtrade
     พร้อมรีเซ็ตเป็น 0.0% อัตโนมัติเมื่อขึ้นวันใหม่ (ไม่ต้องคอยกรอกเอง!)
  2. วางคำสั่ง Stop-Loss ไว้บนกระดาน Binance/OKX โดยตรง (stoploss_on_exchange = True):
     ต่อให้เซิร์ฟเวอร์ VPS เน็ตหลุดหรือไฟดับ กระดานเทรดจะยังตัดขาดทุนปกป้องเงินต้นให้คุณอัตโนมัติ 100%!
  3. Auto-Breakeven Shield (เกราะกันทุนหาย):
     ขยับ Stop Loss ขึ้นมาล็อกที่ +0.25% เหนือทุนทันทีเมื่อไม้บวกแตะเกณฑ์ (+1.2%)
  4. แจ้งเตือนเข้ามือถือทันทีผ่าน ntfy.sh เมื่อถึงเป้ากำไรรายวัน หรือเมื่อสับเบรกเกอร์ป้องกันทุน
"""
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from freqtrade.persistence import Trade
from freqtrade.strategy import IStrategy
from pandas import DataFrame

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

    # 🛡️ วางคำสั่ง Stop-Loss ไว้บนเซิร์ฟเวอร์ของ Binance/OKX โดยตรง (VPS ดับก็ไม่พอร์ตแตก!)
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

    VT_HOME = Path.home() / ".vibe-trading"
    SIGNAL_PATH = VT_HOME / "signals" / "alpha_rocket_signals.json"
    RISK_GOV_PATH = VT_HOME / "signals" / "risk_governor.json"
    SECRETS_FILE = VT_HOME / ".broker_secrets.env"
    HALT_FILE = VT_HOME / "HALT_ALL_TRADING.lock"

    def _notify_mobile(self, title: str, message: str):
        topic = os.getenv("NTFY_TOPIC", "").strip()
        if not topic and self.SECRETS_FILE.exists():
            for line in self.SECRETS_FILE.read_text(encoding="utf-8").splitlines():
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
        if self.SIGNAL_PATH.exists():
            try:
                return json.loads(self.SIGNAL_PATH.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _load_risk_governor(self) -> dict:
        today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        default_gov = {
            "risk_mode": "balanced",
            "daily_profit_target_pct": 1.5,
            "daily_max_loss_pct": 1.5,
            "current_daily_pnl_pct": 0.0,
            "daily_pnl_date": today_str,
            "on_target_reached": "house_money_trailing",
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

        # รีเซ็ตสถิติกำไร/ขาดทุนรายวันอัตโนมัติเมื่อขึ้นวันใหม่
        if default_gov.get("daily_pnl_date") != today_str:
            default_gov["daily_pnl_date"] = today_str
            default_gov["current_daily_pnl_pct"] = 0.0
            default_gov["notified_state"] = ""

        # คำนวณกำไร/ขาดทุนจริงของวันนี้จากฐานข้อมูล Trade ของ Freqtrade อัตโนมัติ
        try:
            closed_today = Trade.get_trades_proxy(is_open=False)
            pnl_ratios = []
            for t in closed_today:
                if t.close_date_utc and t.close_date_utc.strftime("%Y-%m-%d") == today_str:
                    pnl_ratios.append(float(t.close_profit or 0.0) * 100.0)
            if pnl_ratios:
                default_gov["current_daily_pnl_pct"] = round(sum(pnl_ratios), 2)
                self.RISK_GOV_PATH.parent.mkdir(parents=True, exist_ok=True)
                self.RISK_GOV_PATH.write_text(json.dumps(default_gov, indent=2, ensure_ascii=False), encoding="utf-8")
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
        if self.HALT_FILE.exists():
            return False

        gov = self._load_risk_governor()
        daily_pnl = float(gov.get("current_daily_pnl_pct", 0.0))
        max_loss = -abs(float(gov.get("daily_max_loss_pct", 1.5)))
        target_profit = abs(float(gov.get("daily_profit_target_pct", 1.5)))

        if daily_pnl <= max_loss:
            if gov.get("notified_state") != "max_loss":
                gov["notified_state"] = "max_loss"
                self.RISK_GOV_PATH.write_text(json.dumps(gov, indent=2, ensure_ascii=False), encoding="utf-8")
                self._notify_mobile(
                    "🛑 สับเบรกเกอร์พิทักษ์เงินต้นรายวัน",
                    f"วันนี้พอร์ตซิ่งแตะลิมิต {daily_pnl}% แล้ว ระบบล็อกหยุดเปิดไม้ใหม่ตลอดวันนี้เพื่อรักษาเงินต้น 100%",
                )
            return False

        if daily_pnl >= target_profit and gov.get("on_target_reached") == "lock_and_rest":
            if gov.get("notified_state") != "target_locked":
                gov["notified_state"] = "target_locked"
                self.RISK_GOV_PATH.write_text(json.dumps(gov, indent=2, ensure_ascii=False), encoding="utf-8")
                self._notify_mobile(
                    "🎯 ถึงเป้ากำไรรายวันแล้ว! (ล็อกกำไร 100%)",
                    f"วันนี้ทำกำไรได้ +{daily_pnl}% ทะลุเป้า +{target_profit}% ระบบล็อกกำไรและพักผ่อนตามคำสั่ง!",
                )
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
        gov = self._load_risk_governor()
        multiplier = float(gov.get("stake_multiplier", 1.0))
        daily_pnl = float(gov.get("current_daily_pnl_pct", 0.0))
        max_loss = -abs(float(gov.get("daily_max_loss_pct", 1.5)))
        target_profit = abs(float(gov.get("daily_profit_target_pct", 1.5)))

        if daily_pnl <= (max_loss * 0.5):
            multiplier *= 0.5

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
        gov = self._load_risk_governor()
        trigger = float(gov.get("auto_breakeven_trigger_pct", 1.2)) / 100.0
        lock_profit = float(gov.get("auto_breakeven_lock_pct", 0.25)) / 100.0

        mode = gov.get("risk_mode", "balanced")
        base_sl = -0.012 if mode == "conservative" else (-0.018 if mode == "balanced" else -0.025)

        if current_profit >= trigger:
            return max(base_sl, -(current_profit - lock_profit))

        return base_sl

    def adjust_trade_position(
        self, trade: Trade, current_time: datetime, current_rate: float, current_profit: float, min_stake: Optional[float], max_stake: float, **kwargs
    ) -> Optional[float]:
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
        ให้สั่งปิดไม้คืนเงินต้นออกมาทันที ไม่ปล่อยให้เงินจมหรือรอจนโดนทุบ!
        """
        gov = self._load_risk_governor()
        max_hours = float(gov.get("time_stop_hours", 6.0))
        trigger_pct = float(gov.get("auto_breakeven_trigger_pct", 1.2)) / 100.0

        if trade.open_date_utc:
            open_dt = trade.open_date_utc
            if open_dt.tzinfo is None:
                open_dt = open_dt.replace(tzinfo=timezone.utc)
            now_dt = current_time if current_time.tzinfo else current_time.replace(tzinfo=timezone.utc)
            elapsed_hours = (now_dt - open_dt).total_seconds() / 3600.0
            if elapsed_hours >= max_hours and current_profit < trigger_pct:
                return "triple_barrier_time_stop"

        return None
