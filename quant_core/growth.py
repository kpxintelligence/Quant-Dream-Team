"""One paper capital book and a persistent pre-trade gate, denominated in THB.

Allocations are internal transfers, never profits. Account reports are cumulative
marked-to-market equity INCLUDING their trading fees. Additional book expenses
are recorded once, separately. Native-currency equity is revalued with explicit
paper FX assumptions; no USD/stablecoin peg or live exchange rate is invented.

Live risk increases are deliberately unavailable in this release. A successful
paper risk check is not authorization to route an order to a real broker.
"""
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP, ROUND_CEILING
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time

from .state import SafetyError, halted, state_dir

POLICY = {"per_trade_pct": 0.5, "open_risk_pct": 2, "daily_loss_pct": 2,
          "soft_drawdown_pct": 5, "hard_drawdown_pct": 10,
          "report_max_age_seconds": 120, "max_capital_thb": 5_000_000}
ID = re.compile(r"^[A-Za-z0-9_.:-]{1,120}$")
CURRENCIES = {"THB", "USD", "USDT", "USDC", "DAI"}


def dec(value, minimum=None):
    try:
        if isinstance(value, bool):
            raise InvalidOperation
        n = Decimal(str(value))
        if not n.is_finite() or minimum is not None and n < Decimal(str(minimum)):
            raise InvalidOperation
        return n
    except (InvalidOperation, TypeError, ValueError):
        raise SafetyError("จำนวนเงินหรือข้อมูลความเสี่ยงไม่ถูกต้อง") from None


def cents(value, *, up=False):
    return int((dec(value) * 100).quantize(Decimal(1), rounding=ROUND_CEILING if up else ROUND_HALF_UP))


def identifier(value):
    if not isinstance(value, str) or not ID.fullmatch(value):
        raise SafetyError("รหัสอ้างอิงไม่ถูกต้อง")
    return value


def encode(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, ensure_ascii=False)


def live_increase_guard(mode):
    if mode != "paper":
        raise SafetyError("Growth: Live increases are locked; this release is paper only")


class GrowthBook:
    def __init__(self, root=None, clock=None):
        self.root = Path(root or state_dir())
        self.path = self.root / "growth.sqlite"
        self.clock = clock or time.time

    @property
    def configured(self):
        if not self.path.exists():
            return False
        with self.db() as db:
            return self._meta(db) is not None

    @contextmanager
    def db(self):
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        db = sqlite3.connect(self.path, timeout=10)
        os.chmod(self.path, 0o600)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS growth_meta (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS growth_accounts (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS growth_intents (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS growth_ledger (seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    id TEXT UNIQUE NOT NULL, kind TEXT NOT NULL, at REAL NOT NULL, payload TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS growth_history (seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    at REAL NOT NULL, equity INTEGER NOT NULL, nav REAL NOT NULL, drawdown REAL NOT NULL);
            """)
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _meta(self, db):
        row = db.execute("SELECT data FROM growth_meta WHERE id=1").fetchone()
        return json.loads(row[0]) if row else None

    def _required(self, db):
        m = self._meta(db)
        if m is None:
            raise SafetyError("ยังไม่ได้ตั้งทุน Paper ของ Growth Portfolio")
        return m

    def _save(self, db, m):
        db.execute("INSERT OR REPLACE INTO growth_meta VALUES (1,?)", (encode(m),))

    def _accounts(self, db):
        return [json.loads(r[0]) for r in db.execute("SELECT data FROM growth_accounts ORDER BY id")]

    def _account(self, db, name):
        row = db.execute("SELECT data FROM growth_accounts WHERE id=?", (identifier(name),)).fetchone()
        if not row:
            raise SafetyError("ยังไม่ได้จัดสรรทุนให้บัญชีนี้")
        return json.loads(row[0])

    def _save_account(self, db, a):
        db.execute("INSERT OR REPLACE INTO growth_accounts VALUES (?,?)", (a["id"], encode(a)))

    def _event(self, db, key, kind, payload):
        key = identifier(key)
        text = encode(payload)
        old = db.execute("SELECT kind,payload FROM growth_ledger WHERE id=?", (key,)).fetchone()
        if old:
            if old["kind"] != kind or old["payload"] != text:
                raise SafetyError("รหัสนี้ถูกใช้กับข้อมูลอื่นแล้ว")
            return False
        db.execute("INSERT INTO growth_ledger(id,kind,at,payload) VALUES (?,?,?,?)", (key, kind, self.clock(), text))
        return True

    def _rate(self, m, currency):
        if currency not in m["fx"]:
            raise SafetyError("ต้องกำหนด Paper FX สำหรับ " + currency + " ก่อน (ไม่ใช่อัตราตลาด)")
        return dec(m["fx"][currency], 0.000001)

    def _thb(self, m, native, currency, up=False):
        return cents(dec(native) * self._rate(m, currency), up=up)

    def initialize(self, capital_thb, request_id):
        capital = cents(dec(capital_thb, 1_000_000))
        if capital > 500_000_000:
            raise SafetyError("ทุนเริ่มต้นอยู่ในช่วง 1–5 ล้านบาท")
        with self.db() as db:
            if not self._event(db, request_id, "initialize", {"capital_thb": capital / 100}):
                return self._view(db)
            if self._meta(db):
                raise SafetyError("พอร์ตนี้ตั้งทุนแล้ว ไม่สามารถรีเซ็ตเพื่อปลดล็อกขาดทุน")
            self._save(db, {"cash": capital, "net_contributions": capital, "units": capital / 100,
                            "high_nav": 1.0, "day": self._day(), "day_nav": 1.0,
                            "daily_locked": False, "hard_locked": False, "manual_locked": False,
                            "fx": {"THB": 1}, "expenses": 0, "created_at": self.clock()})
            return self._view(db, record=True)

    def _day(self):
        # All engines share the same daily boundary, independent of host timezone.
        return datetime.fromtimestamp(self.clock(), timezone.utc).date().isoformat()

    def set_fx(self, currency, rate, request_id):
        if currency not in CURRENCIES or currency == "THB":
            raise SafetyError("สกุลเงินไม่รองรับ")
        rate = float(dec(rate, 0.000001))
        if rate > 10_000:
            raise SafetyError("Paper FX เกินขอบเขต")
        with self.db() as db:
            m = self._required(db)
            if self._event(db, request_id, "paper_fx", {"currency": currency, "rate": rate}):
                # Evaluate before and after FX changes; never erase a threshold breach.
                self._view(db)
                m = self._required(db)
                m["fx"][currency] = rate
                self._save(db, m)
            return self._view(db, record=True)

    def allocate(self, account_id, engine, currency, amount, request_id, *, risk_limit=None):
        identifier(account_id)
        if engine not in {"alpha", "hummingbot", "day_trader", "paper_test"} or currency not in CURRENCIES:
            raise SafetyError("บัญชี Paper หรือสกุลเงินไม่รองรับ")
        amount = float(dec(amount, 0.01))
        risk_limit = float(dec(risk_limit, 0.000001)) if risk_limit is not None else None
        payload = dict(account_id=account_id, engine=engine, currency=currency, amount=amount, risk_limit=risk_limit)
        with self.db() as db:
            m = self._required(db)
            if not self._event(db, request_id, "allocation", payload):
                return self._account(db, account_id)
            view = self._view(db)
            self._can_increase(view)
            m = self._required(db)
            if db.execute("SELECT 1 FROM growth_accounts WHERE id=?", (account_id,)).fetchone():
                raise SafetyError("บัญชีนี้ได้รับทุนแล้ว ต้องใช้รหัสบัญชีใหม่")
            cost = self._thb(m, amount, currency, up=True)
            risk = self._thb(m, risk_limit or 0, currency, up=True)
            if cost > m["cash"]:
                raise SafetyError("เงินที่ยังไม่จัดสรรไม่พอ; ระบบไม่เติมทุนเอง")
            if risk_limit is not None:
                self._limits(view, risk, view["open_risk_thb"] * 100)
            m["cash"] -= cost
            a = dict(id=account_id, engine=engine, currency=currency, capital_native=amount,
                     allocated_cents=cost, equity_native=amount, risk_native=risk_limit or 0,
                     risk_limit_native=risk_limit, as_of=self.clock(), source="paper_allocation",
                     data_status="fresh", positions=[], costs=None, realized_native=None,
                     pending_deployment=engine == "hummingbot", closed=False)
            if engine == "day_trader":
                a.update(cash_native=amount, fees_native=0, realized_native=0,
                         source="local_paper_simulator", costs={"fees": 0, "funding": 0, "gas": 0, "infrastructure": None})
            self._save_account(db, a)
            self._save(db, m)
            self._view(db, record=True)
            return a

    def report(self, account_id, report_id, *, equity, open_risk, as_of, positions=None,
               source, costs=None, realized=None, settled_intents=None):
        # Only trusted in-process adapters call this method. There is no arbitrary
        # broker-equity HTTP endpoint. A separate endpoint labels manual paper tests.
        equity, risk = float(dec(equity)), float(dec(open_risk, 0))
        stamp = float(dec(as_of, 1))
        if not -5 <= self.clock() - stamp <= POLICY["report_max_age_seconds"]:
            raise SafetyError("รายงานบัญชีเก่าหรือเวลาอยู่ในอนาคต")
        positions = positions or []
        if not isinstance(positions, list) or len(positions) > 200:
            raise SafetyError("รายการสถานะไม่ถูกต้อง")
        if not isinstance(source, str) or not 1 <= len(source) <= 160:
            raise SafetyError("ต้องระบุแหล่งบัญชี")
        if costs is not None:
            if set(costs) - {"fees", "funding", "gas", "infrastructure"}:
                raise SafetyError("ต้นทุนไม่รองรับ")
            costs = {k: float(dec(v)) if v is not None else None for k, v in costs.items()}
        realized = float(dec(realized)) if realized is not None else None
        payload = dict(account=account_id, equity=equity, risk=risk, as_of=stamp, source=source,
                       positions=positions, costs=costs, realized=realized, settled=settled_intents or [])
        with self.db() as db:
            a = self._account(db, account_id)
            if not self._event(db, report_id, "valuation", payload):
                return self._view(db)
            if a["closed"] or stamp < a["as_of"]:
                raise SafetyError("รายงานเก่ากว่าบัญชีล่าสุด หรือบัญชีปิดแล้ว")
            a.update(equity_native=equity, risk_native=max(risk, a.get("risk_limit_native") or 0),
                     as_of=stamp, source=source, positions=positions, costs=costs,
                     realized_native=realized, data_status="fresh", pending_deployment=False)
            self._save_account(db, a)
            for key in settled_intents or []:
                row = db.execute("SELECT data FROM growth_intents WHERE id=?", (identifier(key),)).fetchone()
                if not row:
                    raise SafetyError("ไม่พบคำสั่งที่ต้องการ reconcile")
                item = json.loads(row[0])
                if item["account"] != account_id:
                    raise SafetyError("คำสั่งเป็นของคนละบัญชี")
                item["state"] = "reconciled"
                db.execute("UPDATE growth_intents SET data=? WHERE id=?", (encode(item), key))
            return self._view(db, record=True)

    def unknown(self, account_id, reason):
        with self.db() as db:
            a = self._account(db, account_id)
            a["data_status"] = "unknown"
            a["reason"] = str(reason)[:200]
            self._save_account(db, a)
            return self._view(db)

    def bind_bot(self, account_id, bot_name):
        identifier(bot_name)
        with self.db() as db:
            a = self._account(db, account_id)
            if a.get("bot_name") and a["bot_name"] != bot_name:
                raise SafetyError("บัญชีนี้ผูกกับบอทอื่นแล้ว")
            a["bot_name"] = bot_name
            self._save_account(db, a)

    def pending(self, account_id, symbol=None):
        with self.db() as db:
            items = [json.loads(r[0]) for r in db.execute("SELECT data FROM growth_intents")]
            return [i["id"] for i in items if i["account"] == account_id and i["state"] == "reserved"
                    and (symbol is None or i["symbol"] == symbol)]

    def reserve(self, account_id, request_id, symbol, risk_native, notional_native, *, protective_stop):
        if protective_stop is not True:
            raise SafetyError("ไม่มีคำสั่งป้องกันที่ Paper executor รองรับ")
        risk, notional = float(dec(risk_native, 0.000001)), float(dec(notional_native, 0.000001))
        identifier(symbol.replace("/", "_").replace(" ", "_"))
        payload = dict(account=account_id, symbol=symbol, risk=risk, notional=notional)
        with self.db() as db:
            a = self._account(db, account_id)
            if not self._event(db, request_id, "risk_reservation", payload):
                # Reusing a ticket must never authorize a second external submission.
                raise SafetyError("คำสั่งนี้จองความเสี่ยงแล้ว ห้ามส่งซ้ำ")
            view = self._view(db)
            self._can_increase(view)
            if a["closed"]:
                raise SafetyError("บัญชีปิดแล้ว")
            m = self._required(db)
            held = [json.loads(r[0]) for r in db.execute("SELECT data FROM growth_intents")]
            account_pending = sum(i["notional"] for i in held if i["account"] == account_id and i["state"] == "reserved")
            committed = sum(float(dec(p.get("notional_native"), 0)) for p in a["positions"])
            if notional + committed + account_pending > max(0, a["equity_native"]) + 1e-8:
                raise SafetyError("ขนาดสถานะเกินทุนบัญชี; ห้ามยืมเงินหรือเพิ่ม leverage")
            self._limits(view, self._thb(m, risk, a["currency"], up=True), view["open_risk_thb"] * 100)
            item = dict(id=request_id, **payload, currency=a["currency"], state="reserved", at=self.clock())
            db.execute("INSERT INTO growth_intents VALUES (?,?)", (request_id, encode(item)))
            return item

    def _limits(self, view, risk, existing):
        if risk > cents(view["per_trade_limit_thb"]) or risk + existing > cents(view["open_risk_limit_thb"]):
            raise SafetyError("เกินงบเสี่ยงต่อครั้งหรือความเสี่ยงรวมทั้งพอร์ต")

    @staticmethod
    def _paper_totals(a):
        a["equity_native"] = a["cash_native"] + sum(p["qty"] * p["mark"] for p in a["positions"])
        a["risk_native"] = sum(p["qty"] * max(0, p["mark"] - p["stop"] * .999) + p["qty"] * p["stop"] * .001 for p in a["positions"])
        a["costs"] = {"fees": a["fees_native"], "funding": 0, "gas": 0, "infrastructure": None}

    def paper_order(self, account_id, request_id, symbol, qty, entry, stop, target, provenance=None):
        """Explicit scenario fills, not a broker or a claim of market execution.

        Both entry and protective exits use 10 bps adverse slippage and 10 bps
        fees. Missing a stop is rejected. Subsequent quotes trigger exits, and a
        gap below a stop fills at the worse observed price, not at the stop.
        """
        if not isinstance(symbol, str) or not re.fullmatch(r"[A-Z][A-Z0-9.-]{0,11}", symbol):
            raise SafetyError("Paper desk รองรับสัญลักษณ์หุ้นสหรัฐ")
        q = float(dec(qty, 1))
        if not q.is_integer() or q > 1_000_000:
            raise SafetyError("จำนวนหุ้นต้องเป็นจำนวนเต็ม")
        e, s, t = [float(dec(v, .000001)) for v in (entry, stop, target)]
        if not s < e < t:
            raise SafetyError("ต้องมี stop < entry < target")
        with self.db() as db:
            a = self._account(db, account_id)
            if not self._event(db, request_id, "paper_fill", dict(account=account_id, symbol=symbol,
                    qty=q, entry=e, stop=s, target=t, provenance=provenance)):
                return self._view(db)
            if a["engine"] != "day_trader" or a['closed']:
                raise SafetyError("ส่งคำสั่งจำลองได้เฉพาะบัญชี day_trader")
            view = self._view(db)
            self._can_increase(view)
            if any(p["symbol"] == symbol for p in a["positions"]):
                raise SafetyError("มีสถานะหุ้นนี้อยู่แล้ว; ไม่ถัวเพิ่ม")
            fill, fee = e * 1.001, e * 1.001 * q * .001
            debit = fill * q + fee
            worst_loss = debit - s * .999 * q * .999
            m = self._required(db)
            self._limits(view, self._thb(m, worst_loss, a["currency"], up=True), view["open_risk_thb"] * 100)
            if debit > a["cash_native"]:
                raise SafetyError("เงินในบัญชีจำลองไม่พอ")
            a["cash_native"] -= debit
            a["fees_native"] += fee
            a["positions"].append(dict(symbol=symbol, qty=q, entry=fill, cost=debit, mark=e,
                                       stop=s, target=t, notional_native=q * e))
            a.update(as_of=self.clock(), data_status="fresh", source="local_paper_simulator")
            self._paper_totals(a)
            self._save_account(db, a)
            return self._view(db, record=True)

    def paper_marks(self, account_id, request_id, prices):
        with self.db() as db:
            a = self._account(db, account_id)
            if a["engine"] != "day_trader" or a['closed'] or not isinstance(prices, dict):
                raise SafetyError("ใช้ได้เฉพาะบัญชีจำลอง day_trader")
            prices = {s: float(dec(v, .000001)) for s, v in prices.items()}
            if not self._event(db, request_id, "paper_marks", {"account": account_id, "prices": prices}):
                return self._view(db)
            if {p["symbol"] for p in a["positions"]} != set(prices):
                raise SafetyError("ต้องระบุราคาทุกสถานะที่เปิด ห้ามใช้ราคาค้างบางตัว")
            kept = []
            for p in a["positions"]:
                price = prices[p["symbol"]]
                if price <= p["stop"] or price >= p["target"]:
                    # Take-profit credit is capped at the limit; adverse gaps are not.
                    exit_price = min(price, p["target"]) * .999
                    fee = exit_price * p["qty"] * .001
                    proceeds = exit_price * p["qty"] - fee
                    a["cash_native"] += proceeds
                    a["fees_native"] += fee
                    a["realized_native"] += proceeds - p["cost"]
                    self._event(db, "exit:" + request_id + ":" + p["symbol"], "paper_exit",
                                {"account": account_id, "symbol": p["symbol"], "qty": p["qty"],
                                 "fill": exit_price, "fee": fee, "net_pnl": proceeds - p["cost"]})
                else:
                    p.update(mark=price, notional_native=p["qty"] * price)
                    kept.append(p)
            a.update(positions=kept, as_of=self.clock(), data_status="fresh")
            self._paper_totals(a)
            self._save_account(db, a)
            return self._view(db, record=True)

    def close_paper_desk(self, account_id, request_id):
        with self.db() as db:
            a = self._account(db, account_id)
            if a['engine'] != 'day_trader' or a['positions']:
                raise SafetyError('ปิดบัญชีได้เฉพาะ Paper desk ที่ไม่มีสถานะค้าง')
            if not self._event(db, request_id, 'close_paper_desk', {'account':account_id}):
                return self._view(db)
            if a['closed']:
                raise SafetyError('บัญชีนี้ปิดแล้ว')
            m = self._required(db)
            value = self._thb(m, a['cash_native'], a['currency'])
            m['cash'] += value
            a.update(closed=True, as_of=self.clock(), equity_thb=0,
                     net_pnl_thb=(value-a['allocated_cents'])/100, risk_thb=0, age_seconds=0)
            self._save_account(db, a)
            self._save(db, m)
            return self._view(db, record=True)

    def _can_increase(self, view):
        if view["status"] not in {"ready", "reduced"}:
            raise SafetyError("Growth หยุดเพิ่มความเสี่ยง: " + "; ".join(view["reasons"]))

    def assert_increase(self, mode="paper"):
        live_increase_guard(mode)
        self._can_increase(self.status())

    def cashflow(self, amount_thb, request_id):
        amount = cents(amount_thb)
        if not amount:
            raise SafetyError("จำนวนเงินต้องไม่เป็นศูนย์")
        with self.db() as db:
            m = self._required(db)
            if not self._event(db, request_id, "capital_flow", {"amount_thb": amount / 100}):
                return self._view(db)
            view = self._view(db)
            if view["nav"] <= 0 or view["data_issues"]:
                raise SafetyError("ต้องมีบัญชีที่ตรวจสอบได้ก่อนปรับทุน")
            m = self._required(db)
            if m["cash"] + amount < 0 or m["net_contributions"] + amount > 500_000_000 or view["equity_thb"] * 100 + amount <= 0:
                raise SafetyError("เกินวงเงิน 5 ล้านบาท หรือถอนเงินที่ยังผูกกับสถานะ")
            # Unitization keeps deposits/withdrawals out of return and drawdown.
            m["units"] += amount / 100 / view["nav"]
            m["cash"] += amount
            m["net_contributions"] += amount
            self._save(db, m)
            return self._view(db, record=True)

    def expense(self, amount_thb, category, request_id):
        amount = cents(dec(amount_thb, 0.01), up=True)
        if category not in {"infrastructure", "data", "other"}:
            raise SafetyError("ประเภทค่าใช้จ่ายไม่รองรับ")
        with self.db() as db:
            m = self._required(db)
            if self._event(db, request_id, "expense", {"amount_thb": amount / 100, "category": category}):
                self._view(db)
                m = self._required(db)
                m["cash"] -= amount
                m["expenses"] += amount
                self._save(db, m)
            return self._view(db, record=True)

    def pause(self, request_id):
        with self.db() as db:
            m = self._required(db)
            if self._event(db, request_id, "pause", {}):
                m["manual_locked"] = True
                self._save(db, m)
            return self._view(db)

    def resume(self, note, request_id):
        if not isinstance(note, str) or not 10 <= len(note.strip()) <= 500:
            raise SafetyError("ระบุเหตุผลทบทวนอย่างน้อย 10 ตัวอักษร")
        with self.db() as db:
            view = self._view(db)
            m = self._required(db)
            if view["data_issues"] or halted(self.root) or view["drawdown_pct"] >= 10 or view["daily_return_pct"] <= -2:
                raise SafetyError("ยังมีเงื่อนไขหยุดหรือข้อมูลไม่ครบ จึงปลดล็อกไม่ได้")
            if self._event(db, request_id, "review_resume", {"note": note}):
                m.update(manual_locked=False, daily_locked=False, hard_locked=False)
                self._save(db, m)
            return self._view(db)

    def _view(self, db, record=False):
        m = self._required(db)
        accounts, issues = self._accounts(db), []
        equity, risk = m["cash"], 0
        now = self.clock()
        for a in accounts:
            if a["closed"]:
                continue
            value = self._thb(m, a["equity_native"], a["currency"])
            equity += value
            risk += self._thb(m, a["risk_native"], a["currency"], up=True)
            a["equity_thb"], a["net_pnl_thb"] = value / 100, (value - a["allocated_cents"]) / 100
            a["risk_thb"] = self._thb(m, a["risk_native"], a["currency"], up=True) / 100
            a["age_seconds"] = max(0, now - a["as_of"])
            # Pending deployment gets a bounded grace period; ambiguity is not fresh data.
            if a["data_status"] != "fresh" or not -5 <= now - a["as_of"] <= POLICY["report_max_age_seconds"]:
                issues.append(a["id"] + ": " + (a["data_status"] if a["data_status"] != "fresh" else "stale"))
        pending = [json.loads(r[0]) for r in db.execute("SELECT data FROM growth_intents")]
        pending = [i for i in pending if i["state"] == "reserved"]
        for i in pending:
            risk += self._thb(m, i["risk"], i["currency"], up=True)
            if now - i["at"] > POLICY["report_max_age_seconds"]:
                issues.append(i["id"] + ": unresolved_order")
        nav = equity / 100 / m["units"]
        if m["day"] != self._day():
            # Use last observed NAV, never the first post-midnight quote, as the
            # boundary reference. Gaps/overnight losses remain visible.
            m["day_nav"] = m.get("last_nav", nav)
            m["day"] = self._day()
        m["high_nav"] = max(m["high_nav"], nav)
        drawdown = max(0, (1 - nav / m["high_nav"]) * 100)
        daily = (nav / m["day_nav"] - 1) * 100 if m["day_nav"] > 0 else -100
        m["last_nav"] = nav
        if daily <= -2 + 1e-9:
            m["daily_locked"] = True
        if drawdown >= 10 - 1e-9:
            m["hard_locked"] = True
        self._save(db, m)
        reasons = list(issues)
        for condition, reason in ((halted(self.root), "global_halt"), (m["manual_locked"], "manual_pause"),
                                  (m["daily_locked"], "daily_loss_lock"), (m["hard_locked"], "drawdown_lock"),
                                  (risk > max(0, equity * .02) + 1e-8, "open_risk_limit"),
                                  (equity <= 0, "non_positive_equity")):
            if condition:
                reasons.append(reason)
        multiplier = 0.5 if drawdown >= 5 - 1e-9 else 1
        status = "locked" if reasons else ("reduced" if multiplier < 1 else "ready")
        if record:
            db.execute("INSERT INTO growth_history(at,equity,nav,drawdown) VALUES (?,?,?,?)", (now, equity, nav, drawdown))
        return dict(configured=True, mode="paper", live_enabled=False, status=status, reasons=reasons,
                    data_issues=issues, policy=POLICY, capital_thb=m["net_contributions"] / 100,
                    equity_thb=equity / 100, unallocated_thb=m["cash"] / 100,
                    net_pnl_thb=(equity - m["net_contributions"]) / 100, return_pct=(nav - 1) * 100,
                    nav=nav, high_nav=m["high_nav"], drawdown_pct=drawdown, daily_return_pct=daily,
                    risk_multiplier=multiplier, per_trade_limit_thb=max(0, equity / 100 * .005 * multiplier),
                    open_risk_limit_thb=max(0, equity / 100 * .02), open_risk_thb=risk / 100,
                    daily_loss_limit_thb=m["day_nav"] * m["units"] * .02,
                    expenses_thb=m["expenses"] / 100, fx=m["fx"], fx_source="explicit_paper_assumption",
                    accounts=accounts, pending_intents=pending, day=m["day"], day_timezone="UTC",
                    observed_at=now, objective="compound_growth")

    def status(self):
        if not self.configured:
            return {"configured": False, "mode": "paper", "live_enabled": False, "status": "not_initialized",
                    "policy": POLICY, "accounts": [], "history": [], "ledger": [], "reasons": ["initialize_paper_capital"]}
        with self.db() as db:
            view = self._view(db)
            view["history"] = [{"at": r["at"], "equity_thb": r["equity"] / 100,
                                "return_pct": (r["nav"] - 1) * 100, "drawdown_pct": r["drawdown"]}
                               for r in reversed(db.execute("SELECT * FROM growth_history ORDER BY seq DESC LIMIT 500").fetchall())]
            view["ledger"] = [{**dict(r), "payload": json.loads(r["payload"])}
                              for r in db.execute("SELECT * FROM growth_ledger ORDER BY seq DESC LIMIT 40")]
            return view
