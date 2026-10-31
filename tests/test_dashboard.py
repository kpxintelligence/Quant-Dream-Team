"""Dashboard contract tests. All state and process operations are isolated."""

import importlib.util
import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent


class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="quant-dashboard-test-")
        cls.home = Path(cls.temp.name)
        spec = importlib.util.spec_from_file_location(
            "dashboard_under_test", ROOT / "dashboard/server.py"
        )
        cls.server = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cls.server
        with patch.object(Path, "home", return_value=cls.home):
            spec.loader.exec_module(cls.server)
        cls.client = TestClient(cls.server.app)
        cls.headers = {"X-Dashboard-Key": "dashboard-test-only"}

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        cls.temp.cleanup()

    def setUp(self):
        self.env = patch.dict(
            "os.environ", {"DASHBOARD_ACCESS_KEY": "dashboard-test-only"}
        )
        self.env.start()
        self.server._FAILED_PIN_ATTEMPTS.clear()
        for path in self.home.rglob("*"):
            if path.is_file():
                path.unlink()

    def tearDown(self):
        self.env.stop()

    def test_shell_and_assets_are_available_without_credentials(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn('lang="th"', response.text)
        self.assertNotIn("cdn.tailwindcss", response.text)
        self.assertNotIn("three.js", response.text)
        for path in ["dashboard.css", "dashboard.js", "demo.json", "favicon.svg"]:
            self.assertEqual(self.client.get("/static/" + path).status_code, 200)
        self.assertEqual(response.headers["X-Frame-Options"], "DENY")

    def test_reads_and_mutations_require_authentication(self):
        self.assertEqual(self.client.get('/api/growth').status_code, 401)
        self.assertEqual(self.client.post('/api/growth/initialize', json={}).status_code, 401)
        self.server._FAILED_PIN_ATTEMPTS.clear()
        self.assertEqual(self.client.get("/api/overview").status_code, 401)
        response = self.client.post("/api/risk-governor", json={})
        self.assertEqual(response.status_code, 401)
        self.assertFalse(self.server.RISK_GOV_FILE.exists())
        self.assertEqual(self.client.get('/api/hummingbot/status').status_code, 401)
        self.assertEqual(self.client.post('/api/hummingbot/gateway/start', json={}).status_code, 401)

    def test_growth_paper_account_import_and_protective_exit(self):
        def post(path, body):
            return self.client.post('/api/growth' + path, headers=self.headers, json=body)
        self.assertFalse(self.client.get('/api/growth', headers=self.headers).json()['configured'])
        self.assertEqual(post('/initialize', {'request_id':'bad', 'capital_thb':1e6, 'live':True}).status_code, 422)
        response = post('/initialize', {'request_id':'init', 'capital_thb':1e6})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()['live_enabled'])
        self.assertEqual(response.json()['per_trade_limit_thb'], 5000)
        post('/fx', {'request_id':'fx', 'currency':'USD', 'rate':35})
        self.assertEqual(post('/accounts', {'request_id':'alloc', 'account_id':'desk', 'engine':'day_trader', 'currency':'USD', 'amount':5000}).status_code, 200)
        doc = {'paper':True, 'created_by':'trader-budget', 'orders':[{'symbol':'TSLA','side':'buy','qty':'8','type':'market',
               'order_class':'bracket','plan':{'entry':100,'stop':95,'target':110},'take_profit_limit_price':'110'}]}
        response = post('/paper/import', {'account_id':'desk','request_id':'research','document':doc})
        self.assertEqual(response.status_code, 409)
        doc['orders'][0]['stop_loss_stop_price'] = '95'
        response = post('/paper/import', {'account_id':'desk','request_id':'research','document':doc})
        self.assertEqual(response.status_code, 200)
        self.assertLess(response.json()['net_pnl_thb'], 0)
        response = post('/paper/marks', {'account_id':'desk','request_id':'gap','prices':{'TSLA':50}})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['accounts'][0]['positions'], [])
        self.assertLess(response.json()['net_pnl_thb'], -14000)
        status = self.client.get('/api/growth', headers=self.headers).json()
        self.assertTrue(any(e['payload'].get('provenance',{}).get('source') == 'day-trader-skill' for e in status['ledger'] if e['kind']=='paper_fill'))

    def test_day_trader_project_api_is_authenticated_and_restricts_actions(self):
        self.assertEqual(self.client.get('/api/day-trader').status_code,401)
        self.assertEqual(self.client.post('/api/day-trader/run',json={}).status_code,401)
        self.assertEqual(self.client.post('/api/day-trader/paper',json={}).status_code,401)
        catalog=self.client.get('/api/day-trader',headers=self.headers).json()
        self.assertEqual(catalog['scope'],'quant_project')
        self.assertEqual(len(catalog['skills']),11)
        body={'skill':'entry','mode':'fixture','request_id':'api-entry'}
        response=self.client.post('/api/day-trader/run',headers=self.headers,json=body)
        self.assertEqual(response.json()['status'],'completed')
        saved=self.client.get('/api/day-trader/result?mode=fixture&request_id=api-entry',headers=self.headers)
        self.assertEqual(saved.json(),response.json())
        self.assertEqual(self.client.post('/api/day-trader/run',headers=self.headers,json={**body,'args':['--out','/tmp/escape']}).status_code,422)
        self.assertEqual(self.client.post('/api/day-trader/run',headers=self.headers,json={**body,'mode':'live'}).status_code,422)
        self.assertEqual(self.client.get('/api/day-trader/artifact?mode=fixture&name=../config.json',headers=self.headers).status_code,409)
        result=self.client.get('/api/day-trader/artifact?mode=fixture&name=entry.json',headers=self.headers)
        self.assertEqual(result.json()['symbol'],'TSLA')

    def test_growth_initialization_does_not_ignore_existing_bot(self):
        from quant_core.state import atomic_json
        atomic_json(self.server.VT_HOME / 'hummingbot_operations.json', {'old':{'state':'unknown', 'mode':'paper'}})
        response = self.client.post('/api/growth/initialize', headers=self.headers, json={'request_id':'init', 'capital_thb':1e6})
        self.assertEqual(response.status_code, 409)

    def test_hummingbot_unconfigured_is_explicit_and_live_is_locked(self):
        data = self.client.get('/api/hummingbot/status', headers=self.headers).json()
        self.assertFalse(data['connected'])
        self.assertFalse(data['settings']['live_enabled'])
        self.assertFalse(data['settings']['configured'])
        self.assertNotIn('password', data['settings'])

    def test_hummingbot_invalid_amount_never_reaches_upstream(self):
        response = self.client.post('/api/hummingbot/bots', headers=self.headers,
                                    json={'request_id':'invalid', 'budget_quote': -1})
        self.assertEqual(response.status_code, 422)

    def test_empty_report_marks_estimates_and_unknown_win_rate(self):
        response = self.client.get("/api/daily-report", headers=self.headers)
        report = response.json()
        self.assertFalse(report["has_trade_data"])
        self.assertFalse(report["yield_income_is_estimate"])
        self.assertIsNone(report["yield_income_usd"])
        self.assertIsNone(report["win_rate_pct"])
        self.assertEqual(report["trade_sources"], [])
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_report_distinguishes_paper_and_live_sources(self):
        self.server.FT_DIR.mkdir(parents=True, exist_ok=True)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        for filename, profit, pct in [
            ("tradesv3.sqlite", 10, 0.01),
            ("tradesv3.dryrun.sqlite", -3, -0.003),
        ]:
            with sqlite3.connect(self.server.FT_DIR / filename) as db:
                db.execute(
                    "CREATE TABLE trades (close_profit_abs REAL, close_profit REAL, is_open INTEGER, close_date TEXT)"
                )
                db.execute(
                    "INSERT INTO trades VALUES (?, ?, 0, ?)", (profit, pct, today)
                )
        report = self.client.get("/api/daily-report", headers=self.headers).json()
        self.assertTrue(report["has_trade_data"])
        self.assertEqual(report["trade_sources"], ["paper"])
        self.assertEqual(report["win_rate_pct"], 0)
        self.assertEqual(report["gross_profit_usd"], 0)
        self.assertEqual(report["gross_loss_usd"], -3)
        live = self.client.get(
            "/api/daily-report?mode=live", headers=self.headers
        ).json()
        self.assertEqual(live["net_pnl_usd"], 10)
        self.assertEqual(live["trade_sources"], ["live"])

    def test_demo_report_is_explicitly_labeled(self):
        report = self.client.get(
            "/api/daily-report?demo=true", headers=self.headers
        ).json()
        self.assertTrue(report["is_demo"])
        self.assertEqual(report["trade_sources"], ["demo"])
        self.assertEqual(report["net_pnl_usd"], 44.5)
        self.assertFalse(report["yield_income_is_estimate"])

    def test_risk_policy_persists_and_invalid_input_is_rejected(self):
        response = self.client.post(
            "/api/risk-governor",
            headers=self.headers,
            json={
                "daily_profit_target_pct": 2.4,
                "port1_ratio_pct": 90,
                "port2_ratio_pct": 10,
            },
        )
        self.assertEqual(response.status_code, 200)
        overview = self.client.get("/api/overview", headers=self.headers).json()
        self.assertEqual(overview["risk_governor"]["daily_profit_target_pct"], 2.4)
        self.assertEqual(
            self.client.post(
                "/api/risk-governor",
                headers=self.headers,
                json={"daily_max_loss_pct": -1},
            ).status_code,
            422,
        )

    def test_yield_configuration_keeps_symbols_interval_and_dry_run(self):
        with patch.object(self.server.subprocess, "Popen") as launch:
            response = self.client.post(
                "/api/yield-config",
                headers=self.headers,
                json={
                    "symbol_spot": "ETH/USDT",
                    "symbol_perp": "ETH/USDT:USDT",
                    "interval_sec": 17,
                    "dry_run": True,
                    "run_now": False,
                },
            )
            self.assertEqual(response.status_code, 200)
            launch.assert_not_called()
        config = json.loads(self.server.YIELD_TARGET_FILE.read_text())
        self.assertEqual(config["symbol_spot"], "ETH/USDT")
        self.assertEqual(config["interval_sec"], 17)
        self.assertTrue(config["dry_run"])

    def test_halt_and_resume_are_isolated_from_host_processes(self):
        with patch.object(self.server.subprocess, "run") as stop:
            response = self.client.post("/api/halt?enable=true", headers=self.headers)
            self.assertEqual(response.json()["status"], "halted")
            self.assertTrue(self.server.HALT_FILE.exists())
            stop.assert_not_called()
            response = self.client.post("/api/halt?enable=false", headers=self.headers)
            self.assertEqual(response.json()["status"], "resumed")
            self.assertFalse(self.server.HALT_FILE.exists())

    def test_invalid_database_surfaces_partial_data_warning(self):
        self.server.FT_DIR.mkdir(parents=True, exist_ok=True)
        (self.server.FT_DIR / "tradesv3.dryrun.sqlite").write_text("invalid sqlite")
        report = self.client.get("/api/daily-report", headers=self.headers).json()
        self.assertFalse(report["has_trade_data"])
        self.assertEqual(len(report["report_errors"]), 1)

    def test_notification_preserves_estimate_and_empty_data_labels(self):
        with (
            patch.object(
                self.server, "_read_secrets", return_value={"NTFY_TOPIC": "test-topic"}
            ),
            patch("urllib.request.urlopen") as send,
        ):
            response = self.client.post(
                "/api/daily-report/notify", headers=self.headers
            )
            self.assertEqual(response.status_code, 200)
            content = send.call_args.args[0].data.decode("utf-8")
            self.assertIn("ยังไม่มีรายการรับจริง — ไม่รวมใน P&L", content)
            self.assertIn("อัตราชนะ: ยังไม่มีรายการที่ปิด", content)
            self.assertIn("ผลสุทธิ: ยังไม่มีข้อมูล", content)

    def test_guard_get_does_not_load_executor_or_trade(self):
        with patch.object(self.server, "_worker_module") as worker:
            self.client.get("/api/yield-guard?refresh=true", headers=self.headers)
            worker.assert_not_called()

    def test_immutable_job_and_same_id_prevent_payload_replacement(self):
        payload = {
            "total_budget_usd": 1000,
            "dry_run": True,
            "request_id": "request-etf-001",
        }
        with patch.object(self.server.subprocess, "Popen") as launch:
            response = self.client.post(
                "/api/etf-rebalance", headers=self.headers, json=payload
            )
            self.assertEqual(response.json()["status"], "queued")
            self.assertIn("request-etf-001", launch.call_args.args[0])
            again = self.client.post(
                "/api/etf-rebalance", headers=self.headers, json=payload
            )
            self.assertEqual(again.json()["job_id"], "request-etf-001")
            self.assertEqual(launch.call_count, 1)
            other = self.client.post(
                "/api/etf-rebalance",
                headers=self.headers,
                json={**payload, "total_budget_usd": 2000},
            )
            self.assertEqual(other.status_code, 409)
            self.assertEqual(launch.call_count, 1)
        jobs = self.client.get("/api/jobs", headers=self.headers).json()["jobs"]
        self.assertEqual(jobs[0]["payload"]["total_budget_usd"], 1000)

    def test_unknown_history_is_empty_and_modes_stay_separate(self):
        from quant_core.state import Journal

        Journal(self.server.VT_HOME).snapshot(
            "paper",
            "alpha",
            {"updated_at": datetime.now(timezone.utc).isoformat(), "equity_usd": 1000},
        )
        self.assertEqual(
            len(
                self.client.get(
                    "/api/portfolio?mode=paper", headers=self.headers
                ).json()["history"]
            ),
            1,
        )
        self.assertEqual(
            self.client.get("/api/portfolio?mode=live", headers=self.headers).json()[
                "history"
            ],
            [],
        )

    def test_keys_are_exchange_specific_with_passphrase_and_no_alpha_fallback(self):
        def save(data):
            return self.client.post("/api/keys", headers=self.headers, json=data)

        self.assertEqual(
            save(
                {
                    "exchange": "okx",
                    "yield_api_key": "mock-key",
                    "yield_api_secret": "mock-secret",
                }
            ).status_code,
            422,
        )
        self.assertEqual(
            save(
                {
                    "exchange": "okx",
                    "yield_api_key": "mock-key",
                    "yield_api_secret": "mock-secret",
                    "yield_passphrase": "mock-pass",
                }
            ).status_code,
            200,
        )
        self.assertEqual(
            save(
                {
                    "exchange": "binance",
                    "yield_api_key": "second-mock",
                    "yield_api_secret": "mock-secret",
                }
            ).status_code,
            200,
        )
        from quant_core.state import read_json

        stored = read_json(self.server.VT_HOME / "exchange_credentials.json")
        self.assertEqual(stored["okx"]["password"], "mock-pass")
        self.assertEqual(len(stored), 2)
        self.assertFalse(self.server._read_secrets().get("ALPHA_API_KEY"))

    def test_signals_expire_and_allocations_are_validated(self):
        response = self.client.post(
            "/api/alpha-signals",
            headers=self.headers,
            json={"signals": {"BTC/USDT:USDT": {"bias": "long"}}},
        )
        self.assertEqual(response.status_code, 200)
        signals = json.loads(self.server.ALPHA_SIGNAL_FILE.read_text())
        self.assertIn("valid_until", signals["BTC/USDT:USDT"])
        response = self.client.post(
            "/api/risk-governor",
            headers=self.headers,
            json={"port1_ratio_pct": 90, "port2_ratio_pct": 15},
        )
        self.assertEqual(response.status_code, 422)


if __name__ == "__main__":
    unittest.main()
