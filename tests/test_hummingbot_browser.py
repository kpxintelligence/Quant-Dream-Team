"""Local UI contract tests: fixtures only; no Docker, wallet or exchange access."""
import json
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from test_dashboard_browser import ROOT, PreviewHandler, stub_chart


def run():
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(PreviewHandler, directory=str(ROOT / 'dashboard')))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    fixture = json.loads((ROOT / 'dashboard/static/demo.json').read_text())
    status = {'settings': {'url': 'http://127.0.0.1:8090', 'username': 'qdt', 'live_enabled': False},
              'connected': True, 'mqtt_connected': True, 'guard_fresh': True, 'gateway': {'running': True},
              'bots': [], 'operations': []}
    posts, errors = [], []

    def route_api(route):
        request = route.request
        path = urlsplit(request.url).path
        if request.headers.get('x-dashboard-key') != 'test-session':
            route.fulfill(status=401, json={'detail': 'unauthorized'}); return
        if request.method == 'POST':
            body = request.post_data_json
            posts.append((path, body))
            if path.endswith('/bots'):
                route.fulfill(json={'id': body['request_id'], 'state': 'unknown', 'error': 'timeout'})
            elif path.endswith('/defi/quote'):
                route.fulfill(json={'quote_token': 'test-quote', 'expires_in_seconds': 30,
                    'quote': {'price': 100, 'base': 'SOL', 'quote': 'USDC', 'amount_in': 10, 'amount_out': 0.1},
                    'note': 'ราคาเสนอ ไม่ใช่ fill'})
            else:
                route.fulfill(json={'status': 'saved'})
        elif path.endswith('/hummingbot/status'):
            route.fulfill(json=status)
        elif path.endswith('/fields'):
            route.fulfill(json={'binance_api_key': {'prompt': '<img src=x onerror=alert(1)> API key'}})
        else:
            route.fulfill(json=fixture.get(path, {}))

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            context = browser.new_context(viewport={'width': 1440, 'height': 1000})
            stub_chart(context)
            context.route('**/api/**', route_api)
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'http://127.0.0.1:{server.server_port}')
            page.locator('#connectButton').click()
            page.locator('#pinInput').fill('test-session')
            page.locator('#authForm button[type=submit]').click()
            expect(page.locator('#authDialog')).not_to_be_visible()
            page.locator('[data-view=hummingbot]').click()
            expect(page.locator('#hbStatus')).to_contain_text('Live · ล็อกอยู่')
            page.locator('#hbMode').select_option('live')
            expect(page.locator('#hbCreate')).to_be_disabled()
            page.locator('#refreshButton').click()
            expect(page.locator('#hbCreate')).to_be_disabled()
            print('PASS Live remains locked after dashboard refresh')

            page.locator('#hbMode').select_option('paper')
            page.locator('#hbStrategy').select_option('arbitrage')
            page.locator('#hbCreate').click()
            expect(page.locator('#hbCreateResult')).to_contain_text('ยังไม่ยืนยันผล')
            first = posts[-1][1]
            assert first['mode'] == 'paper' and first['strategy'] == 'arbitrage'
            page.locator('#hbCreate').click()
            expect(page.locator('#hbCreate')).to_be_enabled()
            assert posts[-1][1]['request_id'] == first['request_id']
            count = len(posts)
            page.locator('#hbBudget').fill('2000')
            page.locator('#hbCreate').click()
            expect(page.locator('#toast')).to_contain_text('มีคำขอที่ยังไม่ทราบผล')
            assert len(posts) == count
            print('PASS Ambiguous create keeps its request ID and blocks changed resubmission')

            details = page.locator('#hbKeysForm').locator('..')
            details.locator('summary').click()
            page.locator('#hbLoadFields').click()
            expect(page.locator('[data-hb-key]')).to_have_count(1)
            assert page.locator('#hbKeyFields img').count() == 0
            page.locator('[data-hb-key]').fill('synthetic-test-key')
            page.locator('#hbKeysForm button[type=submit]').click()
            expect(page.locator('[data-hb-key]')).to_have_value('')
            print('PASS Connector labels are escaped and submitted secret input is cleared')

            page.locator('#hbQuote').click()
            expect(page.locator('#hbQuoteResult')).to_contain_text('ราคาเสนอ ไม่ใช่ fill')
            expect(page.locator('#hbExecute')).to_be_disabled()
            assert not any('/defi/execute' in path for path, _ in posts)
            print('PASS DeFi quote displays evidence without executing a swap')

            status['bots'] = [{'name': 'qdt-<img src=x onerror=alert(1)>', 'status': 'unknown'}]
            page.locator('#hbRefresh').click()
            expect(page.locator('#hbBots')).to_contain_text('<img src=x onerror=alert(1)>')
            assert page.locator('#hbBots img').count() == 0
            for width in (1440, 390, 320):
                page.set_viewport_size({'width': width, 'height': 900})
                assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            assert not errors, errors
            print('PASS Upstream text cannot inject HTML; narrow layouts and JavaScript are valid')
            browser.close()
    finally:
        server.shutdown()


if __name__ == '__main__':
    run()
