"""Exercise the project runner itself and the protected Growth handoff."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from quant_core.day_trader import DayTrader, TOOLS
from quant_core.growth import GrowthBook
from quant_core.state import SafetyError, atomic_json


class DayTraderRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='qdt-day-runtime-')
        self.root = Path(self.temp.name)
        self.runner = DayTrader(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def chain(self):
        for skill in ('entry', 'exit', 'budget', 'risk', 'broker'):
            result = self.runner.run(skill)
            self.assertEqual(result['status'], 'completed', result)

    def test_all_eleven_execute_from_project_with_isolated_artifacts(self):
        results = {name:self.runner.run(name) for name in TOOLS}
        for name, result in results.items():
            self.assertEqual(result['status'], 'completed', (name,result))
            self.assertFalse(result['submitted_to_broker'])
        self.assertEqual(len(self.runner.catalog()['skills']), 11)
        self.assertEqual(self.runner.artifact('fixture','timemachine.json')['mc']['replays'], 10000)
        self.assertTrue(self.runner.artifact('fixture','orders.json')['paper'])
        self.assertEqual(self.runner.catalog('public')['artifacts'], [])
        # No fresh headlines / no alert rung is a successful check, not a broken tool.
        self.assertEqual(self.runner.run('news')['status'], 'completed')

    def test_retries_reuse_result_and_changed_request_is_rejected(self):
        result = self.runner.run('entry',request_id='same-request')
        with patch('quant_core.day_trader.subprocess.run', side_effect=AssertionError('Must not rerun')):
            self.assertEqual(self.runner.run('entry',request_id='same-request'),result)
        with self.assertRaises(SafetyError):
            self.runner.run('exit',request_id='same-request')

    def test_failed_new_entry_invalidates_old_orders(self):
        self.chain()
        with patch('quant_core.day_trader.subprocess.run',return_value=subprocess.CompletedProcess([],2,'','No data')):
            self.assertEqual(self.runner.run('entry')['status'],'failed')
        names = {a['name'] for a in self.runner.artifacts('fixture')}
        self.assertNotIn('orders.json',names)
        self.assertNotIn('state/risk.json',names)

    def test_live_config_and_arbitrary_paths_are_rejected(self):
        self.runner.run('entry')
        config = self.root / 'day-trader/fixture/trader/config.json'
        atomic_json(config,{'paper':False,'require_stop':True})
        with self.assertRaises(SafetyError):
            self.runner.run('broker')
        for mode,name in [('fixture','../../.broker_secrets.env'),('../other','orders.json')]:
            with self.assertRaises(SafetyError):
                self.runner.artifact(mode,name)
        with self.assertRaises(SafetyError):
            self.runner.run('entry',symbol='TSLA;ls')

    def test_timeout_is_durable_and_does_not_claim_completion(self):
        with patch('quant_core.day_trader.subprocess.run',side_effect=subprocess.TimeoutExpired('helper',24)):
            result = self.runner.run('entry',request_id='timeout-request')
        self.assertEqual(result['status'],'timeout')
        self.assertEqual(self.runner.run('entry',request_id='timeout-request'),result)

    def test_public_environment_has_no_broker_keys_and_no_scenario_clock(self):
        output = json.dumps({'items':[],'notes':[]})
        with patch.dict('os.environ',{'ALPACA_API_KEY':'test-only-secret','QUANT_LIVE':'true'}), patch(
                'quant_core.day_trader.subprocess.run',return_value=subprocess.CompletedProcess([],1,output,'')) as call:
            self.assertEqual(self.runner.run('news',mode='public')['status'],'completed')
            self.assertNotIn('ALPACA_API_KEY',call.call_args.kwargs['env'])
            self.assertNotIn('QUANT_LIVE',call.call_args.kwargs['env'])
            self.assertNotIn('--now',call.call_args.args[0])

    def test_public_analyst_requires_identity(self):
        with patch.dict('os.environ',{},clear=True), patch(
                'quant_core.day_trader.subprocess.run',side_effect=AssertionError('No SEC request')):
            result = self.runner.run('analyst',mode='public',symbol='AAPL')
        self.assertEqual(result['status'],'blocked')
        self.assertIn('SEC_USER_AGENT',result['message'])

    def test_handoff_rechecks_risk_and_growth_without_file_upload(self):
        self.chain()
        book=GrowthBook(self.root)
        book.initialize(1_000_000,'init')
        book.set_fx('USD',35,'fx')
        book.allocate('desk','day_trader','USD',5000,'allocate')
        digest=next(a['sha256'] for a in self.runner.artifacts('fixture') if a['name']=='orders.json')
        with self.assertRaises(SafetyError):
            self.runner.handoff('fixture','desk','paper','0'*64)
        # Even a stored PASS cannot bypass the next check when prices raise the risk.
        atomic_json(self.root/'day-trader/fixture/trader/prices.json',
                    {'as_of':'2026-10-19T14:15:00Z','prices':{'TSLA':400}})
        with self.assertRaises(SafetyError):
            self.runner.handoff('fixture','desk','price-moved',digest)
        (self.root/'day-trader/fixture/trader/prices.json').unlink()
        status=self.runner.handoff('fixture','desk','paper',digest)
        self.assertFalse(status['live_enabled'])
        self.assertEqual(len(status['accounts'][0]['positions']),1)
        self.assertEqual(self.runner.handoff('fixture','desk','paper',digest)['net_pnl_thb'],status['net_pnl_thb'])
        self.assertTrue(any(e['payload'].get('provenance',{}).get('project_runner') for e in book.status()['ledger']))
        (self.root/'HALT_ALL_TRADING.lock').touch()
        with self.assertRaises(SafetyError):
            self.runner.handoff('fixture','desk','halted',digest)
