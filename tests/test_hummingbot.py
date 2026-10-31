"""No brokers, Docker, credentials or network are used by these tests."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from quant_core.hummingbot import Hummingbot, clean
from quant_core.state import SafetyError, atomic_json
from deploy.hummingbot.scripts.qdt_lease import LeaseReader, lease_status


class HummingbotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='qdt-hb-test-')
        self.root = Path(self.temp.name)
        self.hb = Hummingbot(self.root)
        atomic_json(self.hb.settings_path, {
            'url': 'http://127.0.0.1:8090', 'username': 'test', 'password': 'test-only',
            'images': {'client': 'hummingbot/hummingbot@sha256:abc', 'gateway': 'hummingbot/gateway@sha256:def'},
        })
        atomic_json(self.hb.lease_path, {'updated_at': time.time(), 'allow': True})
        self.payload = {'request_id': 'test-create', 'mode': 'paper', 'strategy': 'market_making',
                        'connector': 'binance', 'trading_pair': 'ETH-USDT', 'budget_quote': 1000,
                        'loss_limit_quote': 20, 'spread_pct': 0.5}

    def tearDown(self):
        self.temp.cleanup()

    def test_paper_uses_real_paper_connector_and_pinned_image(self):
        with patch.object(self.hb, 'call', return_value={'success': True, 'unique_instance_name': 'qdt-paper-test'}) as call:
            result = self.hb.deploy(self.payload)
        script = call.call_args_list[0].args[2]
        deployment = call.call_args_list[1].args[2]
        self.assertEqual(script['exchange'], 'binance_paper_trade')
        self.assertEqual(deployment['credentials_profile'], 'qdt-paper')
        self.assertIn('@sha256:', deployment['image'])
        self.assertEqual(result['state'], 'submitted')

    def test_live_is_locked_and_never_sends_deploy(self):
        atomic_json(self.hb.settings_path, self.hb.settings() | {'live_enabled': True, 'live_budget_quote':100000})
        with patch.object(self.hb, 'call') as call, self.assertRaises(SafetyError):
            self.hb.deploy(self.payload | {'mode': 'live'})
        call.assert_not_called()

    def test_growth_allocation_and_equity_report_use_one_capital_book(self):
        from quant_core.growth import GrowthBook
        book = GrowthBook(self.root)
        book.initialize(1e6, 'init')
        book.set_fx('USDT', 35, 'fx')
        with patch.object(self.hb, 'call', return_value={'success':True,'unique_instance_name':'qdt-paper-test'}):
            self.hb.deploy(self.payload)
        self.assertEqual(book.status()['unallocated_thb'], 965000)
        self.assertEqual(book.status()['open_risk_thb'], 700)
        stamp = time.time()
        def response(method, path, **kwargs):
            if path.endswith('/mqtt'):
                return {'data':{'mqtt_connected':True}}
            return {'data':{'qdt-paper-test':{'performance':{'qdt-paper':{
                'performance':{'equity_quote':990},
                'custom_info':{'mode':'paper','qdt_state':'running','qdt_updated_at':stamp}}}}}}
        with patch.object(self.hb, 'call', side_effect=response):
            self.hb.guard_tick()
        s = book.status()
        self.assertEqual(s['net_pnl_thb'], -350)
        self.assertEqual(s['accounts'][0]['source'], 'hummingbot_paper_mark_to_market_fees_included')
        book.expense(25000, 'infrastructure', 'cost')
        with patch.object(self.hb, 'call', side_effect=response):
            self.hb.guard_tick()
        self.assertFalse(json.loads(self.hb.lease_path.read_text())['allow'])

    def test_growth_ambiguous_deployment_keeps_capital_reserved(self):
        from quant_core.growth import GrowthBook
        book = GrowthBook(self.root)
        book.initialize(1e6, 'init')
        book.set_fx('USDT', 35, 'fx')
        with patch.object(self.hb, 'call', side_effect=SafetyError('unknown network outcome')):
            self.assertEqual(self.hb.deploy(self.payload)['state'], 'unknown')
        self.assertEqual(book.status()['unallocated_thb'], 965000)

    def test_growth_missing_fx_fails_before_any_upstream_mutation(self):
        from quant_core.growth import GrowthBook
        book = GrowthBook(self.root)
        book.initialize(1e6, 'init')
        with patch.object(self.hb, 'call') as call, self.assertRaises(SafetyError):
            self.hb.deploy(self.payload)
        call.assert_not_called()
        self.assertFalse(self.hb.operations_path.exists())
        self.assertEqual(book.status()['unallocated_thb'], 1e6)

    def test_halt_and_stale_lease_block_deploy(self):
        for lease in ({'updated_at': time.time() - 90, 'allow': True}, {'updated_at': time.time(), 'allow': False}):
            atomic_json(self.hb.lease_path, lease)
            with patch.object(self.hb, 'call') as call, self.assertRaises(SafetyError):
                self.hb.deploy(self.payload)
            call.assert_not_called()
        atomic_json(self.hb.lease_path, {'updated_at': time.time(), 'allow': True})
        (self.root / 'HALT_ALL_TRADING.lock').touch()
        with self.assertRaises(SafetyError):
            self.hb.deploy(self.payload)

    def test_timeout_is_unknown_and_retry_does_not_deploy_again(self):
        with patch.object(self.hb, 'call', side_effect=SafetyError('timeout')) as call:
            first = self.hb.deploy(self.payload)
            second = self.hb.deploy(self.payload)
        self.assertEqual(call.call_count, 1)
        self.assertEqual(first['state'], 'unknown')
        self.assertEqual(first, second)

    def test_request_id_cannot_be_reused_for_a_changed_order(self):
        with patch.object(self.hb, 'call', return_value={'success': True}) as call:
            self.hb.deploy(self.payload)
            count = call.call_count
            with self.assertRaises(SafetyError):
                self.hb.deploy(self.payload | {'budget_quote': 2000})
            self.assertEqual(call.call_count, count)

    def test_paper_arbitrage_uses_two_simulators_not_live_controller(self):
        with patch.object(self.hb, 'call', return_value={'success': True}) as call:
            self.hb.deploy(self.payload | {'strategy': 'arbitrage', 'connector_2': 'kucoin'})
        script = call.call_args_list[0].args[2]
        self.assertEqual(script['exchange_2'], 'kucoin_paper_trade')
        self.assertEqual(script['script_file_name'], 'qdt_paper_arb.py')
        self.assertFalse(any('/controllers/' in args.args[1] for args in call.call_args_list))

    def test_cached_upstream_running_is_not_strategy_liveness(self):
        def response(method, path):
            if path.endswith('/status') and 'orchestration' in path:
                return {'data': {'qdt-paper-test': {'status': 'running', 'performance': self.report}}}
            return {'data': {'mqtt_connected': True}, 'running': True}
        for info, expected in [({}, 'unknown'),
                ({'qdt_state': 'running', 'qdt_updated_at': time.time() - 60}, 'unknown'),
                ({'qdt_state': 'running', 'qdt_updated_at': time.time()}, 'running'),
                ({'qdt_state': 'stopped', 'qdt_updated_at': time.time()}, 'stopped')]:
            self.report = {'test': {'custom_info': info}}
            with patch.object(self.hb, 'call', side_effect=response):
                self.assertEqual(self.hb.status()['bots'][0]['status'], expected)

    def test_guard_failure_cannot_renew_lease_and_halt_revokes_without_network(self):
        atomic_json(self.hb.lease_path, {'updated_at': time.time() - 50, 'allow': True})
        before = json.loads(self.hb.lease_path.read_text())
        with patch.object(self.hb, 'call', side_effect=SafetyError('unavailable')):
            self.hb.guard_tick()
        self.assertEqual(json.loads(self.hb.lease_path.read_text()), before)
        with self.assertRaises(SafetyError):
            self.hb.require_lease()
        (self.root / 'HALT_ALL_TRADING.lock').touch()
        with patch.object(self.hb, 'call') as call:
            self.hb.guard_tick()
        call.assert_not_called()
        self.assertFalse(json.loads(self.hb.lease_path.read_text())['allow'])
        self.assertEqual(self.hb.lease_path.parent.name, 'hummingbot-guard')

    def test_container_lease_allows_small_clock_skew_but_expires(self):
        root = self.hb.lease_path.parent
        atomic_json(root / 'lease.json', {'updated_at': 100, 'allow': True})
        for now, expected in ((99, True), (101, True), (144.9, True), (145, False), (97, False)):
            self.assertEqual(lease_status(root, now)[0], expected)
        atomic_json(root / 'lease.json', {'updated_at': 100, 'allow': False})
        self.assertFalse(lease_status(root, 101)[0])

    def test_missing_bind_file_never_extends_last_good_permission(self):
        root = self.hb.lease_path.parent
        reader = LeaseReader(root)
        atomic_json(root / 'lease.json', {'updated_at': 100, 'allow': True})
        self.assertTrue(reader.status(101)[0])
        (root / 'lease.json').unlink()
        self.assertTrue(reader.status(102)[0])
        self.assertFalse(reader.status(145)[0])
        atomic_json(root / 'lease.json', {'updated_at': 146, 'allow': False})
        self.assertFalse(reader.status(146)[0])
        (root / 'lease.json').unlink()
        self.assertFalse(reader.status(147)[0])
        (root / 'lease.json').write_text('broken')
        self.assertFalse(lease_status(root, 101)[0])

    def test_no_nan_or_derivatives_or_paper_defi(self):
        changes = [{'budget_quote': float('nan')}, {'connector': 'binance_perpetual'},
                   {'strategy': 'arbitrage', 'connector_2': 'jupiter/router', 'trading_pair_2': 'ETH-USDC'}]
        for change in changes:
            with self.subTest(change=change), self.assertRaises(SafetyError), patch.object(self.hb, 'call') as call:
                self.hb.deploy(self.payload | change)
            call.assert_not_called()

    def test_stop_is_allowed_during_halt_and_requests_cancellation(self):
        (self.root / 'HALT_ALL_TRADING.lock').touch()
        with patch.object(self.hb, 'call', return_value={'response': {'success': True}}) as call:
            out = self.hb.stop('qdt-paper-test')
        self.assertFalse(call.call_args.args[2]['skip_order_cancellation'])
        self.assertEqual(out['status'], 'stop_requested')
        with self.assertRaises(SafetyError):
            self.hb.stop('somebody-elses-bot')

    @patch('quant_core.hummingbot.live_increase_guard', lambda mode: None)
    def test_budget_reserves_submitted_and_blocks_unknown_live_operations(self):
        cfg = self.hb.settings() | {'live_enabled': True, 'live_budget_quote': 100}
        atomic_json(self.hb.settings_path, cfg)
        atomic_json(self.hb.operations_path, {'old': {'mode': 'live', 'state': 'submitted', 'reserved_quote': 80}})
        with self.assertRaises(SafetyError):
            self.hb.live_gate(30)
        self.hb.live_gate(20)
        atomic_json(self.hb.operations_path, {'old': {'mode': 'live', 'state': 'unknown', 'reserved_quote': 1}})
        with self.assertRaises(SafetyError):
            self.hb.live_gate(1)

    def test_public_output_never_exposes_credentials(self):
        self.assertNotIn('password', self.hb.public_settings())
        self.assertEqual(clean({'private_key': 'secret', 'nested': {'api_key': 'secret', 'balance': 1}}), {'nested': {'balance': 1}})
        with patch.object(self.hb, 'call', return_value={'binance_api_key': {'prompt': 'Enter key', 'default': 'secret'}}):
            self.assertEqual(self.hb.connector_fields('binance'), {'binance_api_key': {'prompt': 'Enter key'}})

    def test_plain_http_remote_and_redirect_like_urls_rejected(self):
        for url in ['http://remote.example:8090', 'http://user:pw@localhost', 'https://api.example/path', 'file:///tmp/x']:
            with self.subTest(url=url), self.assertRaises(SafetyError):
                self.hb.configure({'url': url, 'password': 'test'})

    def test_quotes_do_not_trade_and_expire(self):
        request = {'connector': 'jupiter', 'network': 'solana-mainnet-beta', 'trading_pair': 'SOL-USDC',
                   'side': 'BUY', 'amount': 0.1, 'slippage_pct': 0.5}
        with patch.object(self.hb, 'call', return_value={'quote_id': 'external', 'price': 100}) as call:
            result = self.hb.defi('quote', request)
        self.assertEqual(call.call_args.args[1], '/gateway/swap/quote')
        saved = json.loads((self.root / 'hummingbot_quotes.json').read_text())
        saved[result['quote_token']]['at'] -= 60
        atomic_json(self.root / 'hummingbot_quotes.json', saved)
        with self.assertRaises(SafetyError):
            self.hb.execute_quote(result['quote_token'], 'irrelevant')

    @patch('quant_core.hummingbot.live_increase_guard', lambda mode: None)
    def test_one_quote_cannot_be_executed_twice_with_different_request_ids(self):
        atomic_json(self.hb.settings_path, self.hb.settings() | {'live_enabled': True, 'live_budget_quote': 100})
        atomic_json(self.root / 'hummingbot_quotes.json', {'quote1': {
            'at': time.time(), 'quote': {'quote_id': 'external', 'price': 100},
            'request': {'connector': 'jupiter', 'network': 'solana-mainnet-beta', 'trading_pair': 'SOL-USDC', 'side': 'BUY', 'amount': 0.1},
        }})
        with patch.object(self.hb, 'call', return_value={'transaction_hash': 'test-tx', 'status': 'submitted'}) as call:
            one = self.hb.execute_quote('quote1', 'first')
            two = self.hb.execute_quote('quote1', 'second')
        self.assertEqual(call.call_count, 1)
        self.assertEqual(one, two)
        self.assertEqual(one['result']['status'], 'submitted')

    def test_approximate_quote_and_actual_buy_cost_are_gated(self):
        atomic_json(self.hb.settings_path, self.hb.settings() | {'live_enabled': True, 'live_budget_quote': 11})
        quote = {'quote_id': 'external', 'price': 100, 'max_amount_in': 12}
        saved = {'at': time.time(), 'quote': quote, 'request': {
            'connector': 'jupiter', 'network': 'solana-mainnet-beta', 'trading_pair': 'SOL-USDC', 'side': 'BUY', 'amount': 0.1}}
        for changes in ({}, {'approximation': True, 'max_amount_in': 10}):
            saved['quote'] = quote | changes
            atomic_json(self.root / 'hummingbot_quotes.json', {'cost-check': saved})
            with patch.object(self.hb, 'call') as call, self.assertRaises(SafetyError):
                self.hb.execute_quote('cost-check', 'unused')
            call.assert_not_called()
