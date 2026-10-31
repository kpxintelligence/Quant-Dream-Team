"""Hummingbot API adapter. No credentials or trading actions at import time.

The API owns its encrypted exchange/wallet credentials. This adapter only owns
qdt-* bots, never retries an ambiguous financial mutation, and keeps paper/live
separate. Budget limits are allocation limits, not a guarantee of maximum loss.
"""
import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
import uuid

from .state import SafetyError, atomic_json, file_lock, halted, read_json, state_dir, utc_now
from .growth import GrowthBook, live_increase_guard

NAME = re.compile(r'^[a-zA-Z0-9_-]{1,80}$')
PAIR = re.compile(r'^[A-Z0-9]{2,15}-(USDT|USDC|USD|DAI)$')
SPOT = {'binance', 'binance_us', 'kucoin', 'kraken', 'gate_io', 'okx', 'bybit', 'coinbase_advanced_trade'}
PAPER = {'binance', 'kucoin', 'kraken', 'gate_io'}


def encode_growth_report(report):
    return json.dumps(report, sort_keys=True, allow_nan=False)


def positive(value, maximum=1_000_000):
    try:
        result = float(value)
    except (ValueError, TypeError):
        raise SafetyError('ต้องระบุจำนวนที่เป็นบวก') from None
    if not math.isfinite(result) or not 0 < result <= maximum:
        raise SafetyError('จำนวนอยู่นอกขอบเขตที่อนุญาต')
    return result


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items() if not any(
            word in k.lower() for word in ('password', 'private_key', 'secret', 'api_key', 'apikey')
        )}
    if isinstance(value, list):
        return [clean(v) for v in value]
    return value


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Hummingbot:
    def __init__(self, root=None):
        self.root = Path(root or state_dir())
        self.settings_path = self.root / 'hummingbot_connection.json'
        self.operations_path = self.root / 'hummingbot_operations.json'
        self.lease_path = self.root / 'hummingbot-guard' / 'lease.json'

    def settings(self):
        return read_json(self.settings_path)

    def public_settings(self):
        cfg = self.settings()
        return {k: cfg.get(k, default) for k, default in (
            ('url', 'http://127.0.0.1:8090'), ('username', 'qdt'), ('live_enabled', False),
            ('live_budget_quote', 0), ('install_dir', ''),
        )} | {'configured': bool(cfg.get('password')), 'live_enabled': False, 'live_lock_reason': 'growth_paper_only'}

    def configure(self, data):
        with file_lock('hummingbot-control', self.root):
            cfg = self.settings()
            if any(op.get('state') in {'submitted', 'unknown'} for op in read_json(self.operations_path).values()):
                raise SafetyError('หยุดและตรวจสอบบอท/ธุรกรรมที่ค้างก่อนเปลี่ยนการเชื่อมต่อ')
            url = data.get('url', cfg.get('url', '')).rstrip('/')
            parsed = urlsplit(url)
            if (parsed.scheme not in {'http', 'https'} or parsed.username or parsed.password
                    or parsed.query or parsed.fragment or parsed.path or not parsed.hostname):
                raise SafetyError('URL ต้องเป็น origin ของ Hummingbot API')
            if parsed.scheme == 'http' and parsed.hostname not in {'localhost', '127.0.0.1', '::1'}:
                raise SafetyError('ใช้ HTTPS สำหรับ API ที่อยู่นอกเครื่องนี้')
            cfg.update(url=url, username=data.get('username', 'qdt'))
            if data.get('password'):
                cfg['password'] = data['password']
            if not cfg.get('password'):
                raise SafetyError('ยังไม่ได้ตั้งรหัส Hummingbot API')
            atomic_json(self.settings_path, cfg)
        return self.public_settings()

    def call(self, method, path, payload=None, timeout=8):
        cfg = self.settings()
        if not cfg.get('password'):
            raise SafetyError('ยังไม่ได้เชื่อม Hummingbot API — รัน scripts/setup_hummingbot.py')
        token = base64.b64encode((cfg.get('username', 'qdt') + ':' + cfg['password']).encode()).decode()
        request = Request(cfg['url'].rstrip('/') + path, method=method,
                          data=json.dumps(payload, allow_nan=False).encode() if payload is not None else None,
                          headers={'Authorization': 'Basic ' + token, 'Content-Type': 'application/json'})
        try:
            with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=timeout) as response:
                raw = response.read(4_000_001)
                if len(raw) > 4_000_000:
                    raise SafetyError('Hummingbot response เกินขนาดที่กำหนด')
                out = json.loads(raw)
            if isinstance(out, dict) and (out.get('success') is False or out.get('status') == 'error'
                    or isinstance(out.get('response'), dict) and out['response'].get('success') is False):
                raise SafetyError('Hummingbot ไม่ยืนยันว่าคำสั่งสำเร็จ ตรวจสถานะก่อนส่งซ้ำ')
            return out
        except HTTPError as exc:
            # Upstream errors can echo submitted credentials. Never relay their body.
            raise SafetyError(f'Hummingbot API HTTP {exc.code}; ตรวจการเชื่อมต่อหรือข้อมูลคำสั่ง') from None
        except (URLError, TimeoutError, OSError, ValueError):
            raise SafetyError('ติดต่อ Hummingbot ไม่สำเร็จ; คำสั่งที่ส่งแล้วอาจยังทำงาน ห้ามส่งซ้ำจนตรวจสอบ') from None

    def status(self):
        cfg = self.public_settings()
        operations = list(read_json(self.operations_path).values())[-80:]
        out = {'settings': cfg, 'connected': False, 'bots': [], 'operations': operations,
               'halted': halted(self.root), 'gateway': {'running': False}, 'mqtt_connected': False}
        if not cfg['configured']:
            return out
        try:
            with ThreadPoolExecutor(max_workers=3) as pool:
                paths = ['/bot-orchestration/status', '/bot-orchestration/mqtt', '/gateway/status']
                results = list(pool.map(lambda path: self.call('GET', path), paths))
            bots, mqtt, gateway = results
            data = bots.get('data', {})
            out.update(connected=True, mqtt_connected=mqtt.get('data', {}).get('mqtt_connected', False), gateway=gateway)
            if isinstance(data, dict):
                out['bots'] = [{'name': name, **{k: clean(value[k]) for k in ('status', 'performance', 'recently_active') if k in value}} for name, value in data.items()
                               if name.startswith('qdt-') and isinstance(value, dict)]
            elif isinstance(data, list):
                out['bots'] = [{k: clean(bot[k]) for k in ('bot_name', 'status', 'performance') if k in bot}
                               for bot in data if str(bot.get('bot_name', '')).startswith('qdt-')]
            for bot in out['bots']:
                reports = [item.get('custom_info', {}) for item in bot.get('performance', {}).values() if isinstance(item, dict)]
                reports = [item for item in reports if isinstance(item.get('qdt_updated_at'), (int, float))]
                if reports:
                    latest = max(reports, key=lambda item: item['qdt_updated_at'])
                    bot['status'] = latest.get('qdt_state', 'unknown')
                    if bot['status'] == 'running' and not 0 <= time.time() - latest['qdt_updated_at'] < 30:
                        bot['status'] = 'unknown'
                    bot['observed_at'] = latest['qdt_updated_at']
                else:
                    # Upstream infers "running" from cached performance + MQTT heartbeats.
                    # A heartbeat from a stopped headless container is not strategy liveness.
                    bot['status'] = 'unknown'
        except SafetyError as exc:
            out['error'] = str(exc)
        lease = read_json(self.lease_path)
        out['guard_fresh'] = 0 <= time.time() - lease.get('updated_at', 0) < 45 and lease.get('allow') is True
        return out

    def guard_tick(self):
        if not self.settings().get('password'):
            return
        if halted(self.root):
            atomic_json(self.lease_path, {'updated_at': time.time(), 'allow': False, 'reason': 'HALT'})
            return
        book = GrowthBook(self.root)
        if book.configured:
            try:
                self.sync_growth()
                book.assert_increase()
            except SafetyError:
                atomic_json(self.lease_path, {'updated_at': time.time(), 'allow': False, 'reason': 'growth_risk_gate'})
                return
        try:
            mqtt = self.call('GET', '/bot-orchestration/mqtt', timeout=4)
            allow = mqtt.get('data', {}).get('mqtt_connected') is True and not halted(self.root)
            reason = 'HALT' if halted(self.root) else ('ready' if allow else 'mqtt_unavailable')
        except SafetyError:
            # A timeout does not renew permission. The last lease expires within
            # 45 seconds; a brief delayed health response need not kill a strategy.
            return
        atomic_json(self.lease_path, {'updated_at': time.time(), 'allow': allow, 'reason': reason})

    def require_lease(self):
        lease = read_json(self.lease_path)
        if halted(self.root) or lease.get('allow') is not True or not 0 <= time.time() - lease.get('updated_at', 0) < 45:
            raise SafetyError('HALT ทำงาน หรือ guard ไม่ได้ยืนยันการเชื่อมต่อล่าสุด')
        book = GrowthBook(self.root)
        if book.configured:
            book.assert_increase()

    def live_gate(self, amount):
        live_increase_guard('live')
        self.require_lease()
        cfg = self.settings()
        budget = float(cfg.get('live_budget_quote', 0))
        if not cfg.get('live_enabled') or not math.isfinite(budget) or budget <= 0:
            raise SafetyError('Live ยังล็อกอยู่ ต้องทบทวนผล Paper และกำหนดทุนทดลองแยกก่อน')
        operations = list(read_json(self.operations_path).values())
        if any(op.get('mode') == 'live' and op.get('state') == 'unknown' for op in operations):
            raise SafetyError('มีงาน Live ที่ยังไม่ทราบผล ต้องตรวจสอบก่อนเปิดความเสี่ยงใหม่')
        reserved = sum(op.get('reserved_quote', 0) for op in operations
                       if op.get('mode') == 'live' and op.get('state') != 'released')
        if reserved + positive(amount) > budget:
            raise SafetyError('เกินวงเงินทดลองรวมที่อนุญาต')

    def mutate_once(self, request_id, operation, payload, work, *, mode='paper', reserve=0):
        if not NAME.fullmatch(request_id):
            raise SafetyError('request_id ไม่ถูกต้อง')
        with file_lock('hummingbot-control', self.root):
            ops = read_json(self.operations_path)
            fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
            if request_id in ops:
                old = ops[request_id]
                if old.get('payload_hash') and old['payload_hash'] != fingerprint:
                    raise SafetyError('request_id นี้ใช้กับคำสั่งอื่นแล้ว ตรวจผลเดิมก่อน')
                return ops[request_id]
            if mode == 'live':
                self.live_gate(reserve)
            record = {'id': request_id, 'operation': operation, 'mode': mode, 'state': 'unknown',
                      'created_at': utc_now(), 'reserved_quote': reserve, 'payload_hash': fingerprint}
            ops[request_id] = record
            atomic_json(self.operations_path, ops)
            try:
                out = work()
                record.update(state='submitted', result=clean(out))
                if isinstance(out, dict) and out.get('unique_instance_name'):
                    record['bot_name'] = out['unique_instance_name']
            except SafetyError as exc:
                record['error'] = str(exc)
            ops[request_id] = record
            atomic_json(self.operations_path, ops)
            return record

    def deploy(self, data):
        self.require_lease()
        mode, strategy = data.get('mode', 'paper'), data.get('strategy', 'market_making')
        if mode not in {'paper', 'live'} or strategy not in {'market_making', 'arbitrage'}:
            raise SafetyError('โหมดหรือกลยุทธ์ไม่รองรับ')
        pair = data.get('trading_pair', 'ETH-USDT').upper()
        connector = data.get('connector', 'binance')
        if not PAIR.fullmatch(pair) or connector not in SPOT:
            raise SafetyError('ชุดเริ่มต้นรองรับ Spot และคู่ที่มี quote เป็น USD/USDT/USDC/DAI')
        budget = positive(data.get('budget_quote', 1000))
        loss = positive(data.get('loss_limit_quote', 20), budget)
        spread = positive(data.get('spread_pct', 0.5), 10) / 100
        request_id = data['request_id']
        suffix = uuid.uuid4().hex[:12]
        config_name = 'qdt-' + suffix
        cfg = self.settings()
        image = cfg.get('images', {}).get('client')
        if not image or '@sha256:' not in image:
            raise SafetyError('ยังไม่ได้ติดตั้ง Hummingbot image รุ่นที่ตรวจแล้ว')
        if mode == 'paper' and connector not in PAPER:
            raise SafetyError('กระดานนี้ยังไม่มี Paper connector ในชุดที่ทดสอบ')
        exchange = connector + ('_paper_trade' if mode == 'paper' else '')
        controller = None
        if strategy == 'market_making' and mode == 'paper':
            script = 'qdt_paper_mm'
            script_cfg = dict(script_file_name=script + '.py', controllers_config=[], exchange=exchange,
                              trading_pair=pair, budget_quote=budget, spread=spread, loss_limit_quote=loss)
        elif strategy == 'arbitrage' and mode == 'paper':
            other = data.get('connector_2', 'kucoin')
            if other not in PAPER or other == connector or data.get('trading_pair_2', pair).upper() != pair:
                raise SafetyError('Paper arbitrage ต้องใช้สอง CEX ที่รองรับและคู่เหรียญเดียวกัน; DeFi ไม่มี Paper fill')
            script = 'qdt_paper_arb'
            script_cfg = dict(script_file_name=script + '.py', controllers_config=[], exchange=exchange,
                              exchange_2=other + '_paper_trade', trading_pair=pair,
                              budget_quote=budget, min_profitability=spread, loss_limit_quote=loss)
        else:
            script = 'qdt_controllers'
            controller = dict(id=config_name, total_amount_quote=budget)
            if strategy == 'market_making':
                controller.update(controller_type='market_making', controller_name='pmm_simple',
                                  connector_name=exchange, trading_pair=pair, leverage=1,
                                  buy_spreads=[spread], sell_spreads=[spread],
                                  buy_amounts_pct=[1], sell_amounts_pct=[1])
            else:
                other = data.get('connector_2', 'kucoin')
                pair2 = data.get('trading_pair_2', pair).upper()
                if not PAIR.fullmatch(pair2) or pair2.split('-')[0] != pair.split('-')[0]:
                    raise SafetyError('Arbitrage ต้องใช้ base token เดียวกัน')
                dex = other in {'jupiter/router', 'uniswap/router', 'pancakeswap/router', 'raydium/amm'}
                if other == connector or (not dex and other not in SPOT):
                    raise SafetyError('เลือกกระดานหรือ DEX อีกแห่งที่รองรับ')
                if mode == 'paper' and (dex or other not in PAPER):
                    raise SafetyError('DeFi ไม่มี Paper fill; ใช้ quote หรือ CEX Paper แทน')
                second = other + ('_paper_trade' if mode == 'paper' else '')
                controller.update(controller_type='generic', controller_name='arbitrage_controller',
                                  exchange_pair_1={'connector_name': exchange, 'trading_pair': pair},
                                  exchange_pair_2={'connector_name': second, 'trading_pair': pair2},
                                  min_profitability=spread, max_executors_imbalance=1,
                                  delay_between_executors=60, rate_connector=connector)
            script_cfg = dict(script_file_name=script + '.py', controllers_config=[config_name + '.yml'],
                              max_global_drawdown_quote=loss, max_controller_drawdown_quote=loss)

        book = GrowthBook(self.root)
        account_id = 'hb-' + hashlib.sha256(request_id.encode()).hexdigest()[:24]
        if book.configured and request_id not in read_json(self.operations_path):
            live_increase_guard(mode)
            # Both paper scripts seed TOTAL inventory+cash equal to budget.
            # Definitive allocation errors occur before an upstream operation.
            book.allocate(account_id, 'hummingbot', pair.split('-')[1], budget,
                          'allocate-' + account_id, risk_limit=loss)

        def work():
            if controller:
                self.call('POST', '/controllers/configs/' + config_name, controller)
            self.call('POST', '/scripts/configs/' + config_name, script_cfg)
            self.require_lease()
            out = self.call('POST', '/bot-orchestration/deploy-v2-script', {
                'instance_name': 'qdt-' + mode + '-' + suffix, 'credentials_profile': 'qdt-' + mode,
                'image': image, 'script': script, 'script_config': config_name + '.yml', 'headless': True,
            }, timeout=20)
            if book.configured and isinstance(out, dict) and out.get('unique_instance_name'):
                book.bind_bot(account_id, out['unique_instance_name'])
            return out
        return self.mutate_once(request_id, 'deploy_' + strategy, data, work, mode=mode,
                                reserve=budget * (4 if strategy == 'arbitrage' else 1))

    def sync_growth(self):
        book = GrowthBook(self.root)
        accounts = [a for a in book.status()['accounts'] if a['engine'] == 'hummingbot' and not a['closed']]
        if not accounts:
            return
        raw = self.call('GET', '/bot-orchestration/status', timeout=4).get('data', {})
        if not isinstance(raw, dict):
            raise SafetyError('Growth: unknown Hummingbot report format')
        for a in accounts:
            if not a.get('bot_name'):
                continue  # reservation becomes stale; never silently release it
            bot = raw.get(a['bot_name'], {})
            reports = bot.get('performance', {})
            report = reports.get('qdt-paper', {}) if isinstance(reports, dict) else {}
            info, perf = report.get('custom_info', {}), report.get('performance', {})
            stamp = info.get('qdt_updated_at')
            lifecycle = reports.get('qdt-lifecycle', {}).get('custom_info', {}) if isinstance(reports, dict) else {}
            if lifecycle.get('qdt_updated_at', 0) >= (stamp or 0) and lifecycle.get('qdt_state') in {'stopped', 'stopping'}:
                book.unknown(a['id'], 'bot_stopped_inventory_requires_review')
                continue
            if info.get('mode') != 'paper' or info.get('qdt_state') != 'running' or perf.get('equity_quote') is None:
                if not a.get('pending_deployment'):
                    book.unknown(a['id'], 'missing_paper_equity_report')
                continue
            digest = hashlib.sha256(encode_growth_report(report).encode()).hexdigest()[:32]
            book.report(a['id'], 'hb-report-' + a['id'] + '-' + digest,
                        equity=perf['equity_quote'], open_risk=a['risk_limit_native'], as_of=stamp,
                        source='hummingbot_paper_mark_to_market_fees_included',
                        costs={'fees': None, 'funding': 0, 'gas': 0, 'infrastructure': None})

    def owned(self, name):
        if not NAME.fullmatch(name) or not name.startswith('qdt-'):
            raise SafetyError('สั่งงานได้เฉพาะบอท qdt-* ของโปรเจกต์นี้')
        return name

    def stop(self, name):
        name = self.owned(name)
        out = self.call('POST', '/bot-orchestration/stop-bot', {
            'bot_name': name, 'skip_order_cancellation': False, 'async_backend': False,
        }, timeout=20)
        # Keep the allocation reservation until positions/orders have been reviewed.
        return {'status': 'stop_requested', 'response': clean(out),
                'message': 'ส่งคำขอหยุดและยกเลิกออเดอร์แล้ว ตรวจสถานะอีกครั้ง; ไม่ได้ยืนยันว่าขายสินทรัพย์หมด'}

    def history(self, name):
        return clean(self.call('GET', f'/bot-orchestration/{self.owned(name)}/history?days=7&timeout=6', timeout=8))

    def archive(self, name):
        name = self.owned(name)
        result = self.call('POST', '/bot-orchestration/stop-and-archive-bot/' + name, {
            'skip_order_cancellation': False, 'async_backend': False, 'archive_locally': True, 'timeout': 15,
        }, timeout=25)
        if result.get('status') != 'success':
            raise SafetyError('ยังไม่ยืนยันการเก็บบอท ตรวจ container และออเดอร์ก่อน')
        with file_lock('hummingbot-control', self.root):
            ops = read_json(self.operations_path)
            for op in ops.values():
                if op.get('bot_name') == name:
                    op['state'] = 'archived'
            atomic_json(self.operations_path, ops)
        return {'status': 'archived', 'message': 'เก็บบันทึกบอทแล้ว; วงเงิน Live ยังคงสำรองไว้จนตรวจสินทรัพย์คงเหลือ'}

    def gateway_start(self):
        image = self.settings().get('images', {}).get('gateway')
        if not image or '@sha256:' not in image:
            raise SafetyError('ยังไม่ได้ติดตั้ง Gateway image รุ่นที่ตรวจแล้ว')
        return clean(self.call('POST', '/gateway/start', {'image': image, 'port': 15888}, timeout=25))

    def catalog(self):
        return {'connectors': self.call('GET', '/connectors/'),
                'controllers': self.call('GET', '/controllers/'),
                'configured_connectors': self.call('GET', '/accounts/qdt-live/credentials')}

    def portfolio(self):
        return clean(self.call('POST', '/portfolio/state', {'account_names': ['qdt-live']}))

    def trades(self, kind):
        path = {'orders': '/trading/orders/active', 'trades': '/trading/trades'}[kind]
        return clean(self.call('POST', path, {'account_names': ['qdt-live'], 'limit': 50}))

    def connector_fields(self, name):
        if name not in SPOT:
            raise SafetyError('รองรับเฉพาะ Spot connectors ในชุดเริ่มต้น')
        fields = self.call('GET', f'/connectors/{name}/config-map')
        return {key: {'prompt': spec.get('prompt') or key} for key, spec in fields.items()
                if isinstance(spec, dict)}

    def connect_exchange(self, name, credentials):
        if name not in SPOT:
            raise SafetyError('ไม่รองรับ connector นี้')
        if any(op.get('mode') == 'live' and op.get('state') != 'released'
               for op in read_json(self.operations_path).values()):
            raise SafetyError('ตรวจสอบและหยุดงาน Live ก่อนเปลี่ยน credentials')
        self.call('POST', f'/accounts/add-credential/qdt-live/{name}', credentials, timeout=15)
        return {'status': 'saved', 'connector': name}

    def defi(self, kind, data=None):
        reads = {'networks': '/gateway/networks', 'connectors': '/gateway/connectors',
                 'wallets': '/accounts/gateway/wallets'}
        if kind in reads:
            return clean(self.call('GET', reads[kind]))
        if kind == 'positions':
            return clean(self.call('POST', '/gateway/clmm/positions_owned', data, timeout=20))
        if kind == 'quote':
            pair = data.get('trading_pair', '').upper()
            if not PAIR.fullmatch(pair) or data.get('side') not in {'BUY', 'SELL'}:
                raise SafetyError('คู่เหรียญหรือด้านซื้อขายไม่ถูกต้อง')
            positive(data.get('amount'))
            positive(data.get('slippage_pct', 0.5), 1)
            quote = self.call('POST', '/gateway/swap/quote', data, timeout=20)
            token = uuid.uuid4().hex
            with file_lock('hummingbot-quotes', self.root):
                quotes = read_json(self.root / 'hummingbot_quotes.json')
                quotes = {k: v for k, v in quotes.items() if time.time() - v['at'] < 120}
                quotes[token] = {'at': time.time(), 'request': data, 'quote': quote}
                atomic_json(self.root / 'hummingbot_quotes.json', quotes)
            return {'quote_token': token, 'expires_in_seconds': 30, 'quote': clean(quote),
                    'note': 'ราคาเสนอ ไม่ใช่ fill; gas ยังไม่รวม และไม่มี Paper execution บน DeFi'}
        raise SafetyError('ไม่รองรับการอ่าน DeFi แบบนี้')

    def add_wallet(self, data):
        if data.get('chain') not in {'ethereum', 'solana'} or not data.get('private_key'):
            raise SafetyError('ระบุ chain และ key ของ wallet ทดลอง')
        # Never persist or return the private key; Gateway encrypts its own storage.
        out = self.call('POST', '/accounts/gateway/add-wallet', data, timeout=20)
        return clean(out)

    def execute_quote(self, token, request_id):
        self.require_lease()
        saved = read_json(self.root / 'hummingbot_quotes.json').get(token)
        if not saved or not 0 <= time.time() - saved['at'] < 30:
            raise SafetyError('Quote หมดอายุ กรุณาขอราคาใหม่')
        quote, data = saved['quote'], saved['request']
        if not quote.get('quote_id'):
            raise SafetyError('เส้นทางนี้ไม่มี quote_id ที่ใช้ยืนยันราคา จึงไม่ส่งคำสั่งจาก Dashboard')
        if quote.get('approximation') is True:
            raise SafetyError('Quote เป็นค่าประมาณ จึงยังไม่ส่งธุรกรรมจาก Dashboard')
        cost = positive(data['amount']) * positive(quote.get('price'))
        if data['side'] == 'BUY':
            # Exact-out quotes can cost more than amount * displayed price.
            cost = max(cost, positive(quote.get('max_amount_in', cost)))
        def work():
            self.require_lease()
            return self.call('POST', '/gateway/swap/execute-quote', {
                **{k: data[k] for k in ('connector', 'network', 'trading_pair', 'side', 'amount')},
                'quote_id': quote['quote_id'],
            }, timeout=25)
        # One quote cannot be executed twice even if the browser supplies a new request_id.
        return self.mutate_once('swap-' + token, 'swap', data, work, mode='live', reserve=cost * 1.01)
