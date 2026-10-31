"""Actual Day Trader UI → authenticated Quant API → eleven helpers → Paper book."""
import json
import sys
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dashboard.preview import PreviewHandler


def run():
    from test_dashboard import DashboardTests
    from test_dashboard_browser import stub_chart
    fixture=json.loads((ROOT/'dashboard/static/demo.json').read_text())
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(PreviewHandler,directory=str(ROOT/'dashboard')))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    DashboardTests.setUpClass()
    case=DashboardTests(); case.setUp()
    errors=[]
    try:
        for path,body in [('/initialize',{'capital_thb':1e6,'request_id':'init'}),
                          ('/fx',{'currency':'USD','rate':35,'request_id':'fx'}),
                          ('/accounts',{'account_id':'desk','engine':'day_trader','currency':'USD','amount':5000,'request_id':'allocate'})]:
            result=case.client.post('/api/growth'+path,headers=case.headers,json=body)
            assert result.status_code==200,result.text
        with sync_playwright() as pw:
            browser=pw.chromium.launch()
            preview=browser.new_context(viewport={'width':1440,'height':1100},reduced_motion='reduce')
            stub_chart(preview)
            page=preview.new_page()
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(base+'/?preview=1#growth')
            expect(page.locator('[data-day-skill]')).to_have_count(11)
            expect(page.locator('#dayTraderRun')).to_be_disabled()
            for width in (320,390,768,1280,1440):
                page.set_viewport_size({'width':width,'height':1100})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1'),width
                expect(page.locator('#dayTraderTitle')).to_be_visible()
            print('PASS Day Trader preview: 11 tools, five widths, no mutations',flush=True)
            context=browser.new_context(viewport={'width':1440,'height':1100},reduced_motion='reduce')
            stub_chart(context)
            context.add_init_script("sessionStorage.setItem('quant_dashboard_session','dashboard-test-only')")
            def route_api(route):
                request=route.request
                url=urlsplit(request.url)
                if url.path.startswith(('/api/day-trader','/api/growth')):
                    result=case.client.request(request.method,url.path+('?' + url.query if url.query else ''),
                        headers={**case.headers,'Content-Type':'application/json'},content=request.post_data)
                    route.fulfill(status=result.status_code,body=result.content,content_type='application/json')
                else:
                    route.fulfill(body=json.dumps(fixture.get(url.path,{})),content_type='application/json')
            context.route('**/api/**',route_api)
            page=context.new_page();page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto(base+'/#growth')
            expect(page.locator('[data-day-skill]')).to_have_count(11)
            for skill in ('scanner','news','entry','exit','timemachine','budget','risk','broker','alerts','analyst','pelosi'):
                page.locator(f'[data-day-skill="{skill}"]').click()
                page.locator('#dayTraderRun').click()
                expect(page.locator('#dayTraderStatus')).to_have_attribute('data-status','completed',timeout=30000)
                expect(page.locator('#dayTraderStatus')).to_contain_text(skill)
                expect(page.locator(f'[data-day-skill="{skill}"]')).to_contain_text('รันเสร็จ')
                print('PASS Day Trader browser -> project runner:',skill,flush=True)
            page.locator('[data-day-artifact="orders.json"]').click()
            expect(page.locator('#dayTraderResultText')).to_contain_text('"paper": true')
            page.locator('#dayTraderAccount').select_option('desk')
            expect(page.locator('#dayTraderPaper')).to_be_enabled()
            page.locator('#dayTraderPaper').click()
            expect(page.locator('#dayTraderStatus')).to_contain_text('บันทึกสถานการณ์จำลองใน Growth แล้ว',timeout=30000)
            status=case.client.get('/api/growth',headers=case.headers).json()
            assert len(status['accounts'][0]['positions'])==1
            assert status['live_enabled'] is False
            print('PASS Day Trader direct Paper handoff without file upload',flush=True)
            page.locator('#dayTraderResult').evaluate('(element) => { element.open = false; }')
            page.locator('[data-day-skill="risk"]').click()
            expect(page.locator('#dayTraderStatus')).to_contain_text('risk')
            expect(page.locator('#toast')).to_be_hidden(timeout=10000)
            page.locator('#dayTraderPanel').screenshot(path=str(ROOT/'docs/images/day-trader-desktop.png'))
            page.set_viewport_size({'width':390,'height':1100})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
            page.locator('#dayTraderPanel').screenshot(path=str(ROOT/'docs/images/day-trader-mobile.png'))
            page.locator('#dayTraderMode').select_option('public')
            expect(page.locator('#dayTraderArtifacts')).to_contain_text('ยังไม่มีไฟล์')
            expect(page.locator('#dayTraderResultText')).to_contain_text('ผลลัพธ์จะปรากฏหลังรัน')
            expect(page.locator('#dayTraderPaper')).to_be_disabled()
            assert not errors,errors
            browser.close()
    finally:
        case.tearDown();DashboardTests.tearDownClass();server.shutdown()


if __name__=='__main__':
    run()
