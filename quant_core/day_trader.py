"""Project-owned Day Trader tools: pinned Python helpers, isolated workspaces.

No assistant skill installation, shell commands, credentials or brokerage calls.
The web API and `python -m quant_core.day_trader` use this same runner.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import uuid

from .state import SafetyError, atomic_json, file_lock, read_json, state_dir, utc_now

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'vendor/day-trader'
FIX = PACK / 'tests/fixtures'
SCENARIO_TIME = '2026-10-19 10:15'
TOOLS = {
    'scanner': ('scan', 'Chart Scanner', 'คัดหุ้นที่มีรูปแบบราคาเข้าเงื่อนไข',
                'รายชื่อหุ้นและแท่งราคา', 'watchlist.json', 'สัญญาณที่พบยังไม่ใช่คำสั่งซื้อ'),
    'news': ('news', 'News Monitor', 'อ่านข่าวใหม่และเหตุการณ์ที่เกี่ยวกับหุ้น',
             'หุ้นที่เลือก · ข่าว Yahoo', 'state/news.json', 'ข่าวอาจล่าช้าและไม่บอกทิศทางราคาแน่นอน'),
    'entry': ('entry', 'Entry Timer', 'ตรวจแท่งที่ปิดแล้วว่าทะลุกรอบเปิดตลาดหรือยัง',
              'แท่งราคา 5 นาที', 'entry.json', 'Long เท่านั้น; อาจได้ผลรอหรือหมดเวลา'),
    'exit': ('exit', 'Exit Planner', 'วาง stop, target และเวลาออกก่อนเปิดสถานะ',
             'entry.json', 'plan.json', 'Stop เป็นระดับตามแผน; ราคาอาจกระโดดข้ามได้'),
    'timemachine': ('timemachine', 'Time Machine', 'จำลอง 10,000 เส้นทางและ replay ประวัติ',
                    'plan.json · ประวัติราคา', 'timemachine.json', 'ผลขึ้นกับแบบจำลอง ไม่ใช่ความน่าจะเป็นที่รับรองในอนาคต'),
    'budget': ('size', 'Budget Manager', 'คำนวณจำนวนหุ้นตามทุนและวงเงินขาดทุน',
               'plan.json · config.json', 'orders.json', 'ทุนตัวอย่างเป็นงบงานวิจัย USD แยกจากทุน Growth'),
    'risk': ('check', 'Risk Manager', 'ตรวจ stop, ขนาด, เงินสด, เวลาและเพดานความเสี่ยง',
             'orders.json · config.json · ราคาที่มี', 'state/risk.json', 'PASS คือผ่านกฎ; ยังต้องผ่านบัญชีความเสี่ยงรวม QDT'),
    'broker': ('ticket', 'Broker Ticket', 'แสดงใบคำสั่งที่ผ่านการตรวจความเสี่ยง',
               'orders.json · state/risk.json', 'ผลใบคำสั่งในประวัติการรัน', 'Quant ใช้เตรียม Paper ticket; ไม่มีการส่งคำสั่งโบรกเกอร์'),
    'alerts': ('alerts', 'Price Alerts', 'สร้างกฎ stop/target/flat-by และตรวจครั้งนี้',
               'plan.json · ราคา', 'alerts.json · prices.json', 'ตรวจเมื่อสั่งรัน ยังไม่ได้ตั้งเฝ้าราคาเบื้องหลัง'),
    'analyst': ('facts', 'Earnings Analyst', 'สรุปรายได้ กำไร margin และ EPS จาก SEC/XBRL',
                'งบที่บริษัทแจ้งต่อ SEC', 'metrics.json', 'ออนไลน์ต้องตั้ง SEC_USER_AGENT; ตัวอย่างใช้ AAPL'),
    'pelosi': ('ptr', 'Congress Disclosure', 'อ่านดัชนีการเปิดเผยซื้อขายของสมาชิกสภา',
               'House PTR index', 'ผลรายการเอกสารในประวัติการรัน', 'เป็นรายงานที่เผยแพร่ภายหลัง ไม่ใช่สัญญาณซื้อทันที'),
}
ARTIFACTS = ('watchlist.json', 'entry.json', 'plan.json', 'timemachine.json',
             'orders.json', 'state/risk.json', 'state/news.json', 'alerts.json',
             'prices.json', 'metrics.json')
INVALIDATE = {
    'entry': ('entry.json', 'plan.json', 'timemachine.json', 'orders.json', 'state/risk.json', 'alerts.json'),
    'exit': ('plan.json', 'timemachine.json', 'orders.json', 'state/risk.json', 'alerts.json'),
    'budget': ('orders.json', 'state/risk.json'),
    'risk': ('state/risk.json',),
}


def verify_pack():
    manifest = read_json(ROOT / 'vendor/day-trader.lock.json')
    if not manifest.get('files'):
        raise SafetyError('ไม่พบชุด Day Trader ใน Quant; รันตัวติดตั้งของโปรเจกต์อีกครั้ง')
    for relative, expected in manifest['files'].items():
        path = PACK / relative
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise SafetyError('ไฟล์ Day Trader ไม่ตรงกับรุ่นที่ทดสอบ: ' + relative)
    patch = ROOT / 'vendor/day-trader-qdt.patch'
    if hashlib.sha256(patch.read_bytes()).hexdigest() != manifest['patch_sha256']:
        raise SafetyError('QDT patch checksum ไม่ตรง')
    return manifest


class DayTrader:
    def __init__(self, root=None):
        self.root = Path(root or state_dir())

    def workspace(self, mode):
        if mode not in {'fixture', 'public'}:
            raise SafetyError('เลือก fixture หรือ public เท่านั้น')
        return self.root / 'day-trader' / mode

    def catalog(self, mode='fixture'):
        workspace = self.workspace(mode)
        manifest = verify_pack()
        latest = read_json(workspace / 'latest.json')
        return {'scope': 'quant_project', 'mode': mode, 'paper_only': True,
                'commit': manifest['commit'], 'qdt_patch': manifest['qdt_patch'],
                'workspace': str(workspace), 'skills': [
                    {'id': name, 'name': row[1], 'description': row[2], 'input': row[3],
                     'output': row[4], 'limitation': row[5], 'last_run': latest.get(name)}
                    for name, row in TOOLS.items()],
                'artifacts': self.artifacts(mode)}

    def artifacts(self, mode):
        work = self.workspace(mode) / 'trader'
        return [{'name': name, 'sha256': hashlib.sha256((work / name).read_bytes()).hexdigest(),
                 'bytes': (work / name).stat().st_size}
                for name in ARTIFACTS if (work / name).is_file()]

    def artifact(self, mode, name):
        if name not in ARTIFACTS:
            raise SafetyError('ไม่ใช่ไฟล์ผลลัพธ์ที่เปิดอ่านได้')
        path = self.workspace(mode) / 'trader' / name
        if not path.exists():
            raise SafetyError('ยังไม่มีผลลัพธ์นี้; รันขั้นตอนก่อนหน้าให้ครบ')
        return read_json(path)

    def result(self, mode, request_id):
        if not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', request_id):
            raise SafetyError('request_id ไม่ถูกต้อง')
        result = read_json(self.workspace(mode) / 'runs' / (request_id + '.json'))
        if not result:
            raise SafetyError('ไม่พบผลการรันนี้')
        return result

    def _prepare(self, mode):
        work = self.workspace(mode)
        trader = work / 'trader'
        trader.mkdir(parents=True, exist_ok=True, mode=0o700)
        config_path = trader / 'config.json'
        if not config_path.exists():
            config = read_json(PACK / 'trader-budget/config.example.json')
            config.pop('sec_user_agent', None)  # Never send the upstream example identity.
            atomic_json(config_path, config)
        config = read_json(config_path)
        if config.get('paper') is not True or config.get('require_stop') is not True:
            raise SafetyError('Quant Day Trader ต้องใช้ paper: true และ require_stop: true')
        return work

    def _commands(self, skill, mode, symbol):
        fixture = mode == 'fixture'
        now = ['--now', SCENARIO_TIME] if fixture else []
        offline = lambda path: ['--offline', str(FIX / path)] if fixture else []
        if skill == 'scanner':
            return [['orb', '--symbols', symbol, '--min-price', '0', '--json', *now,
                     *offline('trader-scanner/wall5m-2026-10-19.json.gz')]]
        if skill == 'news':
            news_now = ['--now', '2026-10-19T10:15:00-04:00'] if fixture else []
            return [['--tickers', symbol, '--no-sec', '--no-moves', '--json', *news_now,
                     *offline('trader-news')]]
        if skill == 'entry':
            return [['check', symbol, '--write', '--json', *now,
                     *offline('trader-entry/TSLA-2026-10-19-5m.json')]]
        if skill == 'exit':
            return [['plan', '--stop', 'or-mid', '--target', '1R', '--write', '--json', *now]]
        if skill == 'timemachine':
            return [['run', '--replays', '10000', '--seed', '19', '--write', '--json', *now,
                     *offline('trader-timemachine/TSLA-60d5m.json.gz')]]
        if skill == 'budget':
            return [['--write', '--json', *now]]
        if skill == 'risk':
            return [['--json', *now]]
        if skill == 'broker':
            return [['show', '--json', *now]]
        if skill == 'alerts':
            alert_now = ['--now', '2026-10-19 15:55'] if fixture else []
            return [['add', '--from-plan'], ['check', '--json', *alert_now, *offline('trader-alerts')]]
        if skill == 'analyst':
            if not fixture and not os.environ.get('SEC_USER_AGENT', '').strip():
                raise SafetyError('ตั้ง SEC_USER_AGENT ของคุณบนเครื่อง Quant ก่อนอ่าน SEC ออนไลน์')
            return [[symbol, '--no-filings', '--metrics', 'trader/metrics.json', '--json',
                     *offline('trader-analyst')]]
        if skill == 'pelosi':
            year = '2026' if fixture else str(datetime.now(timezone.utc).year)
            return [['index', '--year', year, '--member', 'pelosi', '--limit', '10', '--json',
                     *offline('trader-pelosi/2026FD.zip')]]
        raise SafetyError('ไม่พบเครื่องมือ Day Trader นี้')

    def _execute(self, skill, mode, symbol, work):
        dependencies = {'exit':'entry.json', 'timemachine':'plan.json', 'budget':'plan.json',
                        'risk':'orders.json', 'broker':'orders.json', 'alerts':'plan.json'}
        if skill in dependencies:
            source = self.artifact(mode, dependencies[skill])
            if source.get('symbol') and source['symbol'] != symbol:
                raise SafetyError('หุ้นในแผนไม่ตรงกับหุ้นที่เลือก; รัน Entry และ Exit ใหม่')
        commands = self._commands(skill, mode, symbol)
        for name in INVALIDATE.get(skill, ()):
            (work / 'trader' / name).unlink(missing_ok=True)
        env = {'PATH': os.environ.get('PATH', ''), 'PYTHONIOENCODING': 'utf-8'}
        if mode == 'public' and os.environ.get('SEC_USER_AGENT'):
            env['SEC_USER_AGENT'] = os.environ['SEC_USER_AGENT']
        try:
            import certifi
            env['SSL_CERT_FILE'] = certifi.where()
        except ImportError:
            pass
        if mode == 'fixture':
            guard = work / 'offline-guard'
            guard.mkdir(exist_ok=True, mode=0o700)
            (guard / 'sitecustomize.py').write_text(
                "import socket\ndef blocked(*a, **k): raise RuntimeError('Fixture network blocked')\n"
                "socket.create_connection=blocked\nsocket.socket.connect=blocked\n")
            env['PYTHONPATH'] = str(guard)
        script = PACK / ('trader-' + skill) / (TOOLS[skill][0] + '.py')
        started = time.monotonic()
        outputs = []
        for args in commands:
            try:
                process = subprocess.run([sys.executable, str(script), *args], cwd=work, env=env,
                                         capture_output=True, text=True,
                                         timeout=max(0.01, 24 - (time.monotonic() - started)), umask=0o077)
            except subprocess.TimeoutExpired:
                return {'status':'timeout', 'message':'เกินเวลา 24 วินาที; หยุดงานนี้แล้ว', 'outputs':outputs}
            try:
                data = json.loads(process.stdout)
            except ValueError:
                data = None
            outputs.append({'exit_code': process.returncode, 'data': data,
                            'text': process.stdout[-24000:], 'error': process.stderr[-2000:]})
            # These helpers use exit 1 for a normal no-signal/no-new-item result.
            expected_empty = isinstance(data, dict) and (
                skill == 'scanner' and 'hits' in data or
                skill == 'news' and 'items' in data or
                skill == 'entry' and data.get('status') in {'waiting', 'expired', 'not_open', 'closed'} or
                skill == 'alerts' and 'rings' in data)
            if isinstance(data, dict) and (data.get('errors') or data.get('notes') or data.get('failed')):
                return {'status':'partial', 'message':'อ่านข้อมูลได้ไม่ครบ ดูรายละเอียดจากแหล่งข้อมูล', 'outputs':outputs}
            if process.returncode and not (process.returncode == 1 and expected_empty):
                return {'status':'blocked' if skill in {'risk', 'broker', 'budget'} else 'failed',
                        'outputs': outputs}
        return {'status':'completed', 'outputs': outputs}

    def run(self, skill, mode='fixture', symbol='TSLA', request_id=None):
        if skill not in TOOLS or not re.fullmatch(r'[A-Z][A-Z0-9.-]{0,11}', symbol):
            raise SafetyError('ชื่อเครื่องมือหรือสัญลักษณ์หุ้นไม่ถูกต้อง')
        request_id = request_id or uuid.uuid4().hex
        if not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', request_id):
            raise SafetyError('request_id ไม่ถูกต้อง')
        work = self.workspace(mode)
        effective_symbol = ('AAPL' if skill == 'analyst' else 'TSLA') if mode == 'fixture' else symbol
        payload = {'skill':skill, 'mode':mode, 'symbol':effective_symbol}
        verify_pack()
        with file_lock('day-trader-' + mode, self.root):
            previous = read_json(work / 'runs' / (request_id + '.json'))
            if previous:
                if previous['request'] != payload:
                    raise SafetyError('request_id เดิมถูกใช้กับงานคนละรายการ')
                if previous['status'] == 'running':
                    previous.update(status='interrupted', message='งานเดิมไม่จบ; ตรวจผลก่อนเริ่มงานใหม่')
                    atomic_json(work / 'runs' / (request_id + '.json'), previous)
                return previous
            work = self._prepare(mode)
            result = {'id':request_id, 'request':payload, 'started_at':utc_now(),
                      'status':'running', 'paper_only':True, 'submitted_to_broker':False}
            path = work / 'runs' / (request_id + '.json')
            atomic_json(path, result)
            try:
                result.update(self._execute(skill, mode, effective_symbol, work))
            except SafetyError as error:
                result.update(status='blocked', message=str(error))
            except (OSError, ValueError) as error:
                result.update(status='failed', message=type(error).__name__ + ': ' + str(error))
            result.update(finished_at=utc_now(), artifacts=self.artifacts(mode))
            atomic_json(path, result)
            latest = read_json(work / 'latest.json')
            latest[skill] = {key: result[key] for key in ('id', 'status', 'finished_at')}
            atomic_json(work / 'latest.json', latest)
            return result

    def handoff(self, mode, account_id, request_id, orders_sha256):
        """Explicit dashboard action into the same QDT Paper ledger; no broker call."""
        from .growth import GrowthBook
        from .research import day_trader_plan
        verify_pack()
        with file_lock('day-trader-' + mode, self.root):
            work = self._prepare(mode)
            order_path = work / 'trader/orders.json'
            if not order_path.exists() or hashlib.sha256(order_path.read_bytes()).hexdigest() != orders_sha256:
                raise SafetyError('แผนเปลี่ยนแล้ว; เปิดอ่าน orders.json ล่าสุดก่อนจำลอง')
            document = self.artifact(mode, 'orders.json')
            plan = day_trader_plan(document)
            for skill in ('risk', 'broker'):
                check = self._execute(skill, mode, plan['symbol'], work)
                if check['status'] != 'completed':
                    raise SafetyError('ไม่ผ่าน ' + skill + ': ' + json.dumps(check, ensure_ascii=False)[-3000:])
            book = GrowthBook(self.root)
            account = next((a for a in book.status()['accounts'] if a['id'] == account_id), None)
            if not account or account['currency'] != 'USD':
                raise SafetyError('เลือกบัญชี Day Trader สกุล USD ที่จัดสรรทุนแล้ว')
            plan['provenance'].update(workspace_mode=mode, project_runner=True)
            return book.paper_order(account_id, request_id, **plan)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state', type=Path, help='Quant state directory; never a skill installation path')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('list')
    run = sub.add_parser('run')
    run.add_argument('skill', choices=TOOLS)
    run.add_argument('--mode', choices=['fixture', 'public'], default='fixture')
    run.add_argument('--symbol', default='TSLA')
    run.add_argument('--request-id')
    args = parser.parse_args()
    runner = DayTrader(args.state)
    try:
        result = runner.catalog() if args.command == 'list' else runner.run(
            args.skill, args.mode, args.symbol, args.request_id)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return int(result.get('status', 'completed') != 'completed')
    except SafetyError as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
