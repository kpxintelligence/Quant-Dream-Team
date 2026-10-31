"""Data-only adapter for day-trader-skill's proposed orders.json.

Historical entry prices remain explicit scenarios. Never runs skill instructions,
trusts an upstream PASS, imports credentials, or calls a brokerage connector.
"""
import hashlib
import json
from .state import SafetyError


def day_trader_plan(document):
    if not isinstance(document, dict) or document.get('paper') is not True:
        raise SafetyError('รับเฉพาะ orders.json ที่ระบุ paper: true')
    try:
        encoded = json.dumps(document, sort_keys=True, allow_nan=False)
    except (ValueError, TypeError):
        raise SafetyError('ข้อมูลแผนต้องเป็น JSON ที่ไม่มี NaN หรือ Infinity') from None
    if len(encoded) > 100_000:
        raise SafetyError('ไฟล์แผนใหญ่เกินขอบเขต')
    orders = document.get('orders')
    if not isinstance(orders, list) or len(orders) != 1 or not isinstance(orders[0], dict):
        raise SafetyError('นำเข้าแผนจำลองครั้งละหนึ่งคำสั่งเพื่อให้ตรวจผลได้ชัดเจน')
    o = orders[0]
    if o.get('side') != 'buy' or o.get('type') != 'market' or o.get('order_class') != 'bracket':
        raise SafetyError('รองรับ Paper long แบบ market พร้อม bracket เท่านั้น')
    if o.get('extended_hours') or o.get('notional') is not None:
        raise SafetyError('ไม่รองรับ extended hours หรือ notional orders')
    plan = o.get('plan')
    if not isinstance(plan, dict) or o.get('stop_loss_stop_price') is None or o.get('take_profit_limit_price') is None:
        raise SafetyError('ต้องมี stop และ target ในคำสั่งจริง ไม่ใช่แค่ข้อความในแผน')
    return {'symbol': o.get('symbol'), 'qty': o.get('qty'), 'entry': plan.get('entry'),
            'stop': o['stop_loss_stop_price'], 'target': o['take_profit_limit_price'],
            'provenance': {'source': 'day-trader-skill', 'sha256': hashlib.sha256(encoded.encode()).hexdigest(),
                           'source_created_at': str(document.get('created_at', 'unknown'))[:80],
                           'price_basis': 'historical_or_manual_scenario_not_live_quote'}}
