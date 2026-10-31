"""Run with `python tests/test_dashboard_browser.py` (requires Playwright Chromium).

Only the local preview server and intercepted API fixtures are used. No exchange,
host process, credentials, notifications or trading state are accessed.
"""
import argparse
import copy
import json
import sys
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dashboard.preview import PreviewHandler

CHART_SCRIPT = """
window.TradingView = { widget: function(options) {
    window.chartCalls = (window.chartCalls || 0) + 1;
    const panel = document.createElement('div');
    panel.dataset.chartSymbol = options.symbol;
    panel.textContent = 'TradingView fixture: ' + options.symbol;
    document.getElementById(options.container_id).appendChild(panel);
}};
"""


def stub_chart(context):
    context.route("https://s3.tradingview.com/tv.js", lambda route: route.fulfill(content_type="application/javascript", body=CHART_SCRIPT))


def run(axe_path=None, screenshots=False):
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(PreviewHandler, directory=str(ROOT / "dashboard")))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_port}"
    fixture = json.loads((ROOT / "dashboard/static/demo.json").read_text())
    checks = []

    def passed(name):
        checks.append(name)
        print("PASS", name, flush=True)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context(viewport={"width": 1440, "height": 1080}, reduced_motion="reduce")
            stub_chart(context)
            page = context.new_page()
            errors, api_requests = [], []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda request: api_requests.append(request.url) if "/api/" in request.url else None)
            page.goto(base + "/?preview=1")
            expect(page.locator("#metricNet")).to_have_text("+$44.50")
            expect(page.locator("#previewNotice")).to_be_visible()
            assert page.locator("[data-mutation]:not(:disabled)").count() == 0
            passed("Preview labels sample data and disables mutations")

            expect(page.locator("#marketChart")).to_be_visible()
            expect(page.locator("#marketChart [data-chart-symbol]")).to_have_attribute("data-chart-symbol", "BINANCE:BTCUSDT")
            page.locator("#chartSymbol").select_option("BINANCE:ETHUSDT")
            expect(page.locator("#marketChart [data-chart-symbol]")).to_have_attribute("data-chart-symbol", "BINANCE:ETHUSDT")
            page.locator("#chartSymbol").select_option("BINANCE:BTCUSDT")
            expect(page.locator("#marketChart [data-chart-symbol]")).to_have_attribute("data-chart-symbol", "BINANCE:BTCUSDT")
            passed("Price chart appears automatically on overview in preview; symbol changes reload it")

            if screenshots:
                page.screenshot(path=str(ROOT / "docs/images/dashboard-desktop.png"), full_page=True)
            views = ["overview", "growth", "yield", "alpha", "etf", "hummingbot", "risk", "activity", "settings"]
            for view in views:
                page.locator(f"[data-view='{view}']").click()
                expect(page.locator(f"#view-{view}")).to_be_visible()
                assert page.locator(".view:visible").count() == 1
                if axe_path:
                    if not page.evaluate("typeof axe !== 'undefined'"):
                        page.add_script_tag(path=axe_path)
                    violations = page.evaluate("async () => (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations.map(v=>({id:v.id,targets:v.nodes.map(n=>n.target)}))")
                    assert not violations, (view, violations)
            passed("Nine navigation views; no WCAG A/AA automated findings" if axe_path else "Nine navigation views")

            page.locator("[data-view='risk']").click()
            page.locator("[data-preset='conservative']").click()
            expect(page.locator("#govCore")).to_have_value("95")
            expect(page.locator("#riskDraftBadge")).to_contain_text("ยังไม่บันทึก")
            page.locator("#refreshButton").click()
            expect(page.locator("#govCore")).to_have_value("95")
            page.locator("#resetRisk").click()
            expect(page.locator("#govCore")).to_have_value("85")
            passed("Risk presets, dirty draft preservation, and reset")

            page.locator("[data-view='activity']").click()
            page.locator("#activityFilter").select_option("error")
            expect(page.locator("#allActivity .activity-row")).to_have_count(1)
            expect(page.locator("#allActivity")).to_contain_text("BLOCKED_BY_RISK_CAP")
            passed("Activity filter shows blocked commands")

            with page.expect_download() as download:
                page.locator("#exportButton").click()
            assert "demo" in download.value.suggested_filename
            assert "DEMO" in Path(download.value.path()).read_text(encoding="utf-8-sig")
            passed("CSV export keeps the DEMO source label")

            for width in [1440, 1024, 768, 390, 320]:
                page.set_viewport_size({"width": width, "height": 900})
                for view in views:
                    page.evaluate("name => { location.hash = name; }", view)
                    expect(page.locator(f"#view-{view}")).to_be_visible()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, view)
                if width == 390:
                    page.evaluate("location.hash='overview'")
                    expect(page.locator("#view-overview")).to_be_visible()
                    page.locator("#menuButton").click()
                    expect(page.locator("#menuButton")).to_have_attribute("aria-expanded", "true")
                    page.keyboard.press("Escape")
                    expect(page.locator("#menuButton")).to_have_attribute("aria-expanded", "false")
                    assert page.locator("#sidebar").evaluate("el => el.inert")
                    if axe_path:
                        result = page.evaluate("async()=> (await axe.run({runOnly:{type:'tag',values:['wcag2a','wcag2aa','wcag21aa']}})).violations")
                        assert not result, result
                    if screenshots:
                        capture = context.new_page()
                        capture.set_viewport_size({"width": 390, "height": 844})
                        capture.goto(base + "/?preview=1")
                        expect(capture.locator("#metricNet")).to_have_text("+$44.50")
                        capture.screenshot(path=str(ROOT / "docs/images/dashboard-mobile.png"), full_page=True)
                        capture.close()
            assert not api_requests, api_requests
            assert not errors, errors
            passed("40 responsive layouts, mobile menu, keyboard close, no live API calls")
            context.close()

            # A separate session exercises the real-data UI using an intercepted API.
            state = copy.deepcopy(fixture)
            state["/api/daily-report"].update(is_demo=False, trade_sources=["paper"], yield_income_usd=None, yield_income_is_estimate=False)
            posts, requests = [], []
            fault = {"risk": False}

            def intercept(route):
                request = route.request
                path = urlsplit(request.url).path
                requests.append(path)
                if request.headers.get("x-dashboard-key") != "test-session":
                    route.fulfill(status=401, json={"detail": "รหัสไม่ถูกต้อง"})
                    return
                if request.method == "POST":
                    payload = request.post_data_json or {}
                    posts.append((path, payload, request.url))
                    if path == "/api/risk-governor":
                        if fault["risk"]:
                            route.fulfill(status=422, json={"detail": "ค่าความเสี่ยงไม่ถูกต้อง"})
                            return
                        state["/api/overview"]["risk_governor"].update(payload)
                    elif path == "/api/yield-config":
                        state["/api/overview"]["yield_config"].update(payload)
                    elif path == "/api/halt":
                        state["/api/overview"]["halted"] = "enable=true" in request.url
                    elif path == "/api/alpha-signals":
                        state["/api/overview"]["alpha_signals"] = payload["signals"]
                    route.fulfill(json={"status": "ok", "message": "บันทึกแล้ว", "orders": [{"symbol": "SPY", "usd": 500, "pct": 50}]})
                else:
                    route.fulfill(json=state[path])

            context = browser.new_context(viewport={"width": 1440, "height": 1000}, reduced_motion="reduce")
            stub_chart(context)
            context.route("**/api/**", intercept)
            page = context.new_page()
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(base)
            expect(page.locator("#connectNotice")).to_be_visible()
            expect(page.locator("#marketChart [data-chart-symbol]")).to_have_attribute("data-chart-symbol", "BINANCE:BTCUSDT")
            assert requests == []
            page.locator("#connectButton").click()
            page.locator("#pinInput").fill("wrong")
            page.locator("#authForm button[type=submit]").click()
            expect(page.locator("#authError")).to_have_text("รหัสไม่ถูกต้อง")
            page.locator("#pinInput").fill("test-session")
            page.locator("#authForm button[type=submit]").click()
            expect(page.locator("#authDialog")).not_to_be_visible()
            expect(page.locator("#metricYieldNote")).to_contain_text("ยังไม่มีรายการรับจริง")
            expect(page.locator("#reportSource")).to_contain_text("Paper trading")
            assert "/api/yield-guard" not in requests
            passed("Authentication recovery, explicit paper/estimate labels; no automatic guard cycle")

            page.locator("[data-view='risk']").click()
            page.locator("#govTarget").fill("2.4")
            page.locator("#refreshButton").click()
            expect(page.locator("#govTarget")).to_have_value("2.4")
            page.locator("#riskForm button[type=submit]").click()
            expect(page.locator("#riskDraftBadge")).to_have_text("ค่าที่บันทึกไว้")
            assert posts[-1][1]["daily_profit_target_pct"] == 2.4
            assert posts[-1][1]["risk_mode"] == "custom"
            fault["risk"] = True
            page.locator("#govTarget").fill("2.8")
            page.locator("#riskForm button[type=submit]").click()
            expect(page.locator("#toast")).to_have_text("ค่าความเสี่ยงไม่ถูกต้อง")
            expect(page.locator("#riskDraftBadge")).to_contain_text("ยังไม่บันทึก")
            fault["risk"] = False
            passed("Risk POST contract, saved state, and visible HTTP failure without losing edits")

            page.locator("[data-view='yield']").click()
            page.locator("#ySymbol").select_option("ETH/USDT")
            page.locator("#yInterval").fill("17")
            page.locator("#yieldForm button[type=submit]").click()
            expect(page.locator("#toast")).to_have_text("บันทึกแล้ว")
            payload = next(item[1] for item in reversed(posts) if item[0] == "/api/yield-config")
            assert payload["symbol_spot"] == "ETH/USDT" and payload["symbol_perp"] == "ETH/USDT:USDT"
            assert payload["interval_sec"] == 17 and payload["dry_run"] is True and payload["run_now"] is False
            page.locator("#yDryRun").select_option("false")
            count = len(posts)
            page.locator("#yieldRun").click()
            expect(page.locator("#confirmDescription")).to_contain_text("Live")
            page.locator("#confirmCancel").click()
            assert len(posts) == count
            passed("TWAP symbols/interval/dry-run preserved; cancelled live command sends no POST")

            page.locator("[data-view='alpha']").click()
            page.locator("#alphaSignals select").first.select_option("short")
            page.locator("#alphaForm button[type=submit]").click()
            expect(page.locator("#toast")).to_have_text("บันทึกแล้ว")
            assert next(item[1] for item in reversed(posts) if item[0] == "/api/alpha-signals")["signals"]["BTC/USDT:USDT"]["bias"] == "short"
            passed("Alpha signal edit keeps the API contract")

            page.locator("#haltButton").click()
            expect(page.locator("#haltBanner")).to_be_visible()
            expect(page.locator("#haltButton")).to_be_disabled()
            page.locator("#resumeButton").click()
            expect(page.locator("#confirmDialog")).to_be_visible()
            page.locator("#confirmAccept").click()
            expect(page.locator("#haltBanner")).not_to_be_visible()
            passed("Emergency halt is immediate; resume requires review")

            page.locator("[data-view='etf']").click()
            page.locator("#etfRefresh").click()
            expect(page.locator("#etfBody tr")).to_have_count(4)
            page.evaluate("Object.defineProperty(crypto, 'randomUUID', {value: undefined, configurable: true})")
            page.locator("#etfForm button[type=submit]").click()
            expect(page.locator("#etfResult")).to_contain_text("SPY")
            assert next(item[1] for item in reversed(posts) if item[0] == "/api/etf-rebalance")["dry_run"] is True
            passed("ETF market load and dry-run allocation")

            page.locator("#notifyButton").click()
            count = len(posts)
            page.locator("#confirmCancel").click()
            assert len(posts) == count
            page.locator("[data-view='settings']").click()
            page.locator("#yieldKey").fill("synthetic-test-key")
            page.locator("#keysForm button[type=submit]").click()
            expect(page.locator("#yieldKey")).to_have_value("")
            page.locator("#skillContent").fill("# Test policy")
            page.locator("#skillForm button[type=submit]").click()
            expect(page.locator("#toast")).to_have_text("บันทึกแล้ว")
            passed("Notification cancellation, credential-field clearing, and policy save")

            state["/api/funding-rates"]["rates"][0]["symbol"] = '<img src=x onerror="window.__xss=1">/USDT'
            page.locator("[data-view='overview']").click()
            page.locator("#refreshButton").click()
            expect(page.locator("#watchlistBody")).to_contain_text("<img")
            assert not page.evaluate("window.__xss")
            assert page.locator("#watchlistBody img").count() == 0
            passed("Untrusted API strings render as text, not HTML")

            state["/api/daily-report"].update(has_trade_data=False, trade_sources=[], win_count=0, loss_count=0, win_rate_pct=None)
            page.locator("#refreshButton").click()
            expect(page.locator("#metricWinRate")).to_have_text("—")
            expect(page.locator("#metricNet")).to_have_text("—")
            expect(page.locator("#performanceChart")).to_contain_text("ยังไม่มีรายการ")
            assert not errors, errors
            passed("Missing trading data does not appear as 100% wins or real profit; zero JS errors")

            state["/api/portfolio"]={"mode":"paper","scope":"alpha","data_status":"fresh","history":[{"updated_at":"2026-10-29T10:00:00+00:00","equity_usd":1000},{"updated_at":"2026-10-29T11:00:00+00:00","equity_usd":980}],"latest":{"updated_at":"2026-10-29T11:00:00+00:00","equity_usd":980,"source":"TEST ledger","positions":[{"symbol":"BTC/USDT","side":"long","notional_usd":200,"unrealized_usd":-20}]}}
            page.locator("#refreshButton").click()
            expect(page.locator("#equityChart svg")).to_be_visible()
            assert page.locator("#equityChart svg").bounding_box()["height"] > 100
            expect(page.locator("#equityChart svg")).to_have_attribute("aria-label","Equity ล่าสุด $980.00 และ drawdown ต่ำสุด -2.00%")
            expect(page.locator("#positionBody")).to_contain_text("BTC/USDT")
            page.locator("#reportMode").select_option("live")
            page.wait_for_function("document.getElementById('refreshButton').getAttribute('aria-busy') !== 'true'")
            passed("Observed equity/drawdown and positions render with an explicit report mode")

            state["/api/jobs"]={"jobs":[{"id":"test-unresolved-123","kind":"delta","status":"needs_reconciliation","updated":"2026-10-29T10:00:00Z","result":{"message":"Broker outcome unknown","orders":[{"symbol":"BTC/USDT","side":"buy","status":"unknown"}]}}]}
            page.locator("[data-view='activity']").click()
            page.locator("#jobsRefresh").click()
            expect(page.locator("#jobList")).to_contain_text("needs_reconciliation")
            page.locator("[data-reconcile]").click()
            page.wait_for_timeout(100)
            assert any(item[0]=="/api/jobs/test-unresolved-123/reconcile" for item in posts)
            passed("Unresolved execution is visible and reconciliation uses its exact job ID")

            page.locator("[data-view='etf']").click()
            page.evaluate("Object.defineProperty(crypto, 'randomUUID', {value: undefined, configurable: true})")
            page.locator("#etfForm button[type=submit]").click()
            expect(page.locator("#etfResult")).to_contain_text("SPY")
            etf_requests=[item[1] for item in posts if item[0]=="/api/etf-rebalance"]
            assert etf_requests[-1]["request_id"]==etf_requests[0]["request_id"]
            assert len(etf_requests[-1]["request_id"])>=8
            passed("Repeated unresolved ETF submission reuses the idempotency key")
            if screenshots:
                page.locator("[data-view='overview']").click()
                page.locator("#toast").evaluate("element => element.hidden = true")
                page.locator(".portfolio-panel").screenshot(path=str(ROOT/"docs/images/execution-dashboard-desktop.png"))
                page.set_viewport_size({"width":390,"height":844})
                expect(page.locator("#equityChart svg")).to_have_attribute("viewBox", "0 0 380 220")
                page.locator(".portfolio-panel").screenshot(path=str(ROOT/"docs/images/execution-dashboard-mobile.png"))
            assert not errors, errors
            context.close()

            context = browser.new_context()
            chart_failure = {"active": True}
            def chart_route(route):
                if chart_failure["active"]:
                    route.abort()
                else:
                    route.fulfill(content_type="application/javascript", body=CHART_SCRIPT)
            context.route("https://s3.tradingview.com/tv.js", chart_route)
            page = context.new_page()
            page.goto(base + "/?preview=1")
            expect(page.locator("#marketChart")).to_have_attribute("data-state", "error")
            expect(page.locator("#marketChart a")).to_be_visible()
            chart_failure["active"] = False
            page.locator("#chartLoad").click()
            expect(page.locator("#marketChart [data-chart-symbol]")).to_have_attribute("data-chart-symbol", "BINANCE:BTCUSDT")
            passed("Failed chart script shows an inline error and retry recovers")
            context.close()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print(f"\n{len(checks)} browser checks passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--axe", help="Optional local axe.min.js for automated accessibility checks")
    parser.add_argument("--screenshots", action="store_true")
    args = parser.parse_args()
    run(args.axe, args.screenshots)
