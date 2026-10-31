"""Rendered preview + actual Growth API with isolated state; never uses brokers."""
import json
import sys
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from dashboard.preview import PreviewHandler


def run():
    from test_dashboard import DashboardTests
    from test_dashboard_browser import stub_chart
    fixture = json.loads((ROOT / 'dashboard/static/demo.json').read_text())
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(PreviewHandler, directory=str(ROOT / 'dashboard')))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    DashboardTests.setUpClass()
    case = DashboardTests()
    case.setUp()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            preview = browser.new_context(viewport={'width':1440,'height':1100}, reduced_motion='reduce')
            stub_chart(preview)
            page = preview.new_page()
            errors = []
            page.on('pageerror', lambda e:errors.append(str(e)))
            page.goto(base + '/?preview=1#growth')
            expect(page.locator('#growthChart .growth-line')).to_be_visible()
            expect(page.locator('#growthMessage')).to_contain_text('เทรดเงินจริงปิดอยู่')
            assert page.locator('[data-mutation]:not(:disabled)').count() == 0
            page.screenshot(path=str(ROOT / 'docs/images/growth-desktop.png'), full_page=True)
            for width in [320,390,768,1280,1440]:
                page.set_viewport_size({'width':width,'height':1100})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'), width
                expect(page.locator('#growthChart .growth-line')).to_be_visible()
                if width == 390:
                    page.screenshot(path=str(ROOT / 'docs/images/growth-mobile.png'), full_page=True)
            assert not errors, errors
            print('PASS Growth preview: visible chart, five widths, paper labels, disabled mutations')

            context = browser.new_context(viewport={'width':1440,'height':1100}, reduced_motion='reduce')
            stub_chart(context)
            context.add_init_script("sessionStorage.setItem('quant_dashboard_session', 'dashboard-test-only')")
            def route_api(route):
                req = route.request
                path = urlsplit(req.url).path
                if path.startswith('/api/growth'):
                    result = case.client.request(req.method, path, headers={**case.headers, 'Content-Type':'application/json'}, content=req.post_data)
                    if result.status_code >= 400:
                        print('Growth API test response:', path, result.status_code, result.text[:500], flush=True)
                    route.fulfill(status=result.status_code, body=result.content, content_type='application/json')
                else:
                    route.fulfill(body=json.dumps(fixture.get(path, {})), content_type='application/json')
            context.route('**/api/**', route_api)
            page = context.new_page()
            page.on('pageerror', lambda e:errors.append(str(e)))
            page.goto(base + '/#growth')
            expect(page.locator('#growthSetup')).to_be_visible()
            page.locator('#growthSetupForm button').click()
            expect(page.locator('#growthEquity')).to_have_text('฿1,000,000.00')
            expect(page.locator('#growthChart circle')).to_be_visible()
            page.get_by_text('จัดสรรทุนและสมมติฐานอัตราแลกเปลี่ยน', exact=True).click()
            page.locator('#growthFxRate').fill('35')
            page.locator('#growthFxForm button').click()
            expect(page.locator('#growthFxValues')).to_contain_text('USD: 35')
            page.locator('#growthAllocation').fill('5000')
            page.locator('#growthAllocateForm button').click()
            expect(page.locator('#growthAccounts')).to_contain_text('day-trader-paper')
            expect(page.locator('#growthEquity')).to_have_text('฿1,000,000.00')
            page.get_by_text('ทดสอบแผน Day trader ด้วยราคาสมมติ', exact=True).click()
            for selector, value in [('#growthQty','8'),('#growthEntry','100'),('#growthStop','95'),('#growthTarget','110')]:
                page.locator(selector).fill(value)
            page.locator('#growthOrderForm button').click()
            expect(page.locator('[data-growth-price="TSLA"]')).to_be_visible()
            page.locator('[data-growth-price="TSLA"]').fill('50')
            page.locator('#growthMarkForm button').click()
            expect(page.locator('[data-growth-price="TSLA"]')).to_have_count(0)
            expect(page.locator('#growthPnl')).to_contain_text('-14,084.01')
            page.get_by_text('ค่าใช้จ่าย เงินฝาก–ถอน และทบทวนการหยุด', exact=True).click()
            page.locator('#growthExpenseAmount').fill('10000')
            page.locator('#growthExpenseForm button').click()
            expect(page.locator('#growthMessage')).to_contain_text('ถึงเกณฑ์ขาดทุนรายวัน')
            page.reload()
            expect(page.locator('#growthMessage')).to_contain_text('ถึงเกณฑ์ขาดทุนรายวัน')
            expect(page.locator('#growthLedger')).to_contain_text('ค่าใช้จ่ายเพิ่มเติม')
            assert not errors, errors
            print('PASS Growth API + UI: initialize, FX, allocation, bracket, adverse gap, fees, persistent daily lock')
            browser.close()
    finally:
        case.tearDown()
        DashboardTests.tearDownClass()
        server.shutdown()


if __name__ == '__main__':
    run()
