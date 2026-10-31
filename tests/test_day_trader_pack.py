"""Reproducible checks of all eleven pinned skills, with no brokerage/network I/O.

Run this file directly. --installed-root can point at ~/.codex/skills to execute
the installed helpers against the vendored upstream fixtures and test suite.
"""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'vendor/day-trader'
FIX = VENDOR / 'tests/fixtures'
TOOLS = {'scanner':'scan', 'news':'news', 'entry':'entry', 'exit':'exit',
         'timemachine':'timemachine', 'budget':'size', 'risk':'check',
         'broker':'ticket', 'alerts':'alerts', 'analyst':'facts', 'pelosi':'ptr'}


def verify_files(code_root):
    lock = json.loads((ROOT / 'vendor/day-trader.lock.json').read_text())
    assert hashlib.sha256((ROOT / 'vendor/day-trader-qdt.patch').read_bytes()).hexdigest() == lock['patch_sha256']
    for relative, digest in lock['files'].items():
        assert hashlib.sha256((VENDOR / relative).read_bytes()).hexdigest() == digest, relative
        if relative.split('/')[0].startswith('trader-'):
            assert hashlib.sha256((code_root / relative).read_bytes()).hexdigest() == digest, relative
    return lock


def upstream_suite(code_root):
    sys.path.insert(0, str(VENDOR / 'tests'))
    import _load

    def load(folder, name):
        spec = importlib.util.spec_from_file_location('qdt_pack_' + name, code_root / folder / (name + '.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    # Keep fixture/repository assertions on the exact upstream snapshot, while
    # executing helper code from the requested installation location.
    _load.load = load
    suite = unittest.TestLoader().discover(str(VENDOR / 'tests'), pattern='test_*.py')

    def flatten(tests):
        for test in tests:
            if isinstance(test, unittest.TestSuite):
                yield from flatten(test)
            else:
                yield test

    counts = Counter(t.__class__.__module__.removeprefix('test_') for t in flatten(suite))
    stream = io.StringIO()
    with patch('socket.create_connection', side_effect=AssertionError('Network forbidden in skill tests')):
        result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    failed = Counter(t.__class__.__module__.removeprefix('test_') for t, _ in result.failures + result.errors)
    rows = {name:{'tests':counts[name], 'failures_or_errors':failed[name]} for name in TOOLS}
    for name, row in rows.items():
        print(f"{'FAIL' if row['failures_or_errors'] else 'PASS'} trader-{name}: {row['tests']} skill checks", flush=True)
    if not result.wasSuccessful():
        print(stream.getvalue())
        raise AssertionError('Upstream skill suite failed')
    assert all(row['tests'] > 0 for row in rows.values())
    assert not result.skipped, result.skipped
    return {'total':result.testsRun, 'repository_checks':counts['repo'], 'skipped':len(result.skipped), 'skills':rows}


def command_flow(code_root):
    """Execute real CLI entry points, chain their files, then test QDT accounting.

    The test's synthetic approval and fill stay inside a temporary directory.
    They are fixtures, never user consent or a broker execution claim.
    """
    sys.path.insert(0, str(ROOT))
    from quant_core.growth import GrowthBook
    from quant_core.research import day_trader_plan
    from quant_core.state import SafetyError

    with tempfile.TemporaryDirectory(prefix='qdt-eleven-') as folder:
        work = Path(folder)
        (work / 'trader').mkdir()
        config = json.loads((VENDOR / 'trader-budget/config.example.json').read_text())
        (work / 'trader/config.json').write_text(json.dumps(config))
        guard = work / 'network-guard'
        guard.mkdir()
        (guard / 'sitecustomize.py').write_text(
            "import socket\ndef blocked(*a, **kw): raise RuntimeError('Offline skill test: network forbidden')\n"
            "socket.create_connection = blocked\nsocket.socket.connect = blocked\n")
        env = {'PATH':os.environ.get('PATH',''), 'PYTHONPATH':str(guard), 'PYTHONIOENCODING':'utf-8'}
        calls = Counter()

        def run(name, *args, expected=0, as_json=False):
            script = code_root / ('trader-' + name) / (TOOLS[name] + '.py')
            p = subprocess.run([sys.executable, str(script), *map(str,args)], cwd=work,
                               env=env, text=True, capture_output=True, timeout=60)
            assert p.returncode == expected, (name, args, p.returncode, p.stdout[-1600:], p.stderr[-1600:])
            calls[name] += 1
            return json.loads(p.stdout) if as_json else p.stdout

        def read(name):
            return json.loads((work / 'trader' / name).read_text())

        for name in TOOLS:
            assert 'usage:' in run(name, '--help')
        now = '2026-10-19 10:15'
        run('scanner', 'universe', '--offline', FIX / 'trader-scanner/symdir')
        run('scanner', 'orb', '--offline', FIX / 'trader-scanner/wall5m-2026-10-19.json.gz',
            '--now', now, '--min-price', '0')
        watchlist = read('watchlist.json')
        assert len(watchlist['hits']) == 42
        assert any(hit['symbol'] == 'TSLA' for hit in watchlist['hits'])
        news = run('news', '--tickers', 'TSLA', '--offline', FIX / 'trader-news', '--no-sec',
                   '--no-moves', '--now', '2026-10-19T10:15:00-04:00', '--hours', '6')
        assert 'TSLA' in news and '08:04' in news
        run('entry', 'check', 'TSLA', '--offline', FIX / 'trader-entry/TSLA-2026-10-19-5m.json',
            '--now', now, '--write')
        assert read('entry.json')['status'] == 'triggered'
        run('exit', 'plan', '--stop', 'or-mid', '--target', '1R', '--write', '--now', now)
        plan = read('plan.json')
        assert (plan['entry'], plan['stop'], plan['target']) == (364.18,358.32,370.04)
        run('timemachine', 'run', '--offline', FIX / 'trader-timemachine/TSLA-60d5m.json.gz',
            '--now', '2026-10-19 10:50', '--replays', '10000', '--seed', '19', '--write')
        simulation = read('timemachine.json')
        assert simulation['mc']['replays'] == 10000
        run('budget', '--write', '--now', now)
        orders = read('orders.json')
        assert orders['paper'] is True and len(orders['orders']) == 1
        assert float(orders['orders'][0]['qty']) == 8
        run('risk', '--now', now)
        tickets = run('broker', 'show', '--json', '--now', now, as_json=True)
        assert tickets[0]['ready'] is True
        # A same-day PASS is insufficient after the two-minute validity window.
        stale = run('broker','show','--now','2026-10-19 10:17:01',expected=1)
        assert '120 second limit' in stale
        run('broker','approve','--index','1','--reply','yes','--now','2026-10-19 10:17:01',expected=1)
        risk_path = work / 'trader/state/risk.json'
        saved_risk = risk_path.read_text()
        for invalid in (None,'2026-10-19T14:16:00Z','invalid'):
            changed = json.loads(saved_risk)
            changed['checked_at'] = invalid
            risk_path.write_text(json.dumps(changed))
            run('broker','show','--now',now,expected=1)
        risk_path.write_text(saved_risk)
        (work / 'trader/config.json').write_text(json.dumps({**config,'paper':False}))
        run('broker','approve','--index','1','--reply','yes','--now',now,expected=1)
        (work / 'trader/config.json').write_text(json.dumps(config))
        run('broker', 'approve', '--index', '1', '--reply', 'maybe', '--now', now, expected=1)
        run('broker', 'approve', '--index', '1', '--reply', 'yes', '--now', now)
        validated = run('broker','validate','--index','1','--now',now,as_json=True)
        assert validated['ready'] is True and validated['submitted'] is False
        run('broker','validate','--index','1','--now','2026-10-19 10:17:01',expected=1)
        run('risk','--now','2026-10-19 10:17:01')
        expired = subprocess.run([sys.executable,str(code_root / 'trader-broker/ticket.py'),
                                 'validate','--index','1','--now','2026-10-19 10:17:01'],
                                cwd=work,env=env,text=True,capture_output=True,timeout=20)
        assert expired.returncode == 1 and 'approval expired' in expired.stderr
        calls['broker'] += 1
        run('broker', 'result', '--index', '1', '--status', 'placed', '--broker-id', 'offline-fixture-only',
            '--filled-qty', '8', '--filled-price', '364.18', '--now', now)
        portfolio = read('portfolio.json')
        assert portfolio
        run('alerts', 'add', '--from-plan')
        alerts = run('alerts', 'check', '--offline', FIX / 'trader-alerts', '--now', '2026-10-19 15:55')
        assert '15:55' in alerts or 'flat' in alerts.lower()
        analyst = run('analyst', 'AAPL', '--offline', FIX / 'trader-analyst', '--metrics', 'trader/metrics.json')
        assert 'AAPL' in analyst and read('metrics.json')['companies']
        disclosures = run('pelosi', 'index', '--year', '2026', '--member', 'pelosi',
                          '--offline', FIX / 'trader-pelosi/2026FD.zip')
        assert '20035143' in disclosures
        parsed = run('pelosi', 'parse', FIX / 'trader-pelosi/ptr-20035143.txt', '--json', as_json=True)
        assert parsed['doc_id'] == '20035143' and len(parsed['rows']) == 7
        assert any(row['ticker'] == 'BE' for row in parsed['rows'])

        # Cross-project contract: the file actually emitted by budget must pass
        # QDT validation and update only an isolated paper account.
        book = GrowthBook(work / 'qdt-state')
        book.initialize(1_000_000, 'init')
        book.set_fx('USD',35,'fx')
        book.allocate('research','day_trader','USD',5000,'allocation')
        ticket = day_trader_plan(orders)
        book.paper_order('research','fixture-entry',**ticket)
        result = book.paper_marks('research','gap',{'TSLA':300})
        loss = -result['accounts'][0]['realized_native']
        assert loss > 8 * (364.18 - 358.32), loss
        assert result['accounts'][0]['positions'] == []
        assert abs(result['net_pnl_thb'] + loss * 35) < .02
        assert result['live_enabled'] is False

        # Regression: plan-only protection must be blocked by both layers.
        unsafe = json.loads(json.dumps(orders))
        unsafe['orders'][0].pop('stop_loss_stop_price')
        unsafe['orders'][0].pop('take_profit_limit_price')
        unsafe['orders'][0].pop('order_class')
        (work / 'trader/orders.json').write_text(json.dumps(unsafe))
        upstream = run('risk', '--now', now, '--state', 'trader/state/empty.json',
                       '--portfolio', 'trader/empty-portfolio.json', '--prices', 'trader/empty-prices.json', expected=1)
        assert 'executable bracket' in upstream and 'BLOCK' in upstream
        try:
            day_trader_plan(unsafe)
        except SafetyError:
            pass
        else:
            raise AssertionError('QDT accepted an unprotected upstream order')
        print('PASS all 11 CLIs + chained scenario + QDT gap accounting; no network or broker', flush=True)
        return {'commands_per_skill':dict(calls), 'scan_hits':len(watchlist['hits']),
                'entry':plan['entry'], 'stop':plan['stop'], 'target':plan['target'],
                'replays':simulation['mc']['replays'], 'order_qty':8,
                'qdt_gap_net_pnl_thb':result['net_pnl_thb'], 'live_enabled':False,
                'known_upstream_unprotected_pass':'fixed_in_skill_and_blocked_by_qdt',
                'broker_freshness':'stale_future_missing_checks_and_expired_approval_blocked',
                'broker_live_preparation':'blocked',
                'broker_execution':'synthetic_local_ticket_and_fill_only'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--installed-root', type=Path, default=VENDOR)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    code_root = args.installed_root.expanduser().resolve()
    lock = verify_files(code_root)
    report = {'tested_at':datetime.now(timezone.utc).isoformat(), 'upstream':lock['repository'],
              'commit':lock['commit'], 'qdt_patch':lock.get('qdt_patch'),
              'code_location':'vendored' if code_root == VENDOR else 'installed_skills',
              'verified_skill_files':True, 'network':'blocked', 'unit':upstream_suite(code_root),
              'integration':command_flow(code_root)}
    if args.report:
        args.report.parent.mkdir(parents=True,exist_ok=True)
        args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    print('PASS pack verification:',report['unit']['total'],'tests; eleven CLI entry points and cross-skill flow')


if __name__ == '__main__':
    main()
