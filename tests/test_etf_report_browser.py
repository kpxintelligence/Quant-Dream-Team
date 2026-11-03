"""Verify actual ETF charts and all result tables at three viewport widths."""
import argparse
import json
from pathlib import Path
import tempfile

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'docs/reports/etf-strategies-2026'


def check(output):
    from playwright.sync_api import sync_playwright
    expected={'focus':4,'monthly':10,'holdings':10,'all-cases':24,'development':24,'gaps':4}
    results=[]
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width in (320,768,1440):
            page=browser.new_page(viewport={'width':width,'height':1000},device_scale_factor=1)
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.goto((REPORT/'index.html').as_uri(),wait_until='load')
            for name in ('comparison.png','risk-return.png'):
                chart=page.locator(f'img[src="{name}"]')
                assert chart.evaluate('(img) => img.complete && img.naturalWidth >= 1000 && img.clientHeight > 90')
                assert chart.locator('..').get_attribute('href')==name
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),width
            for name,count in expected.items():assert page.locator(f'#{name} tbody tr').count()==count
            for required in ('ยังไม่มีแบบผ่านเป้ากำไรทุกเดือน','120,458.60','94,791.81','-216,330.12',
                             'คัดก่อนดู 2026','เลือกหลังเห็น 2026','ไม่ใช่ unseen test'):
                assert required in page.locator('body').inner_text(),required
            for href in page.locator('a').evaluate_all('(links) => links.map(a => a.getAttribute("href"))'):
                if not href.startswith(('https:','http:','#')):assert (REPORT/href).is_file(),href
            page.screenshot(path=str(output/f'qa-{width}.png'),full_page=True)
            if width in (320,1440):
                page.screenshot(path=str(output/f'qa-{width}-viewport.png'))
                page.locator('img[src="comparison.png"]').scroll_into_view_if_needed()
                page.screenshot(path=str(output/f'qa-{width}-chart-viewport.png'))
            page.locator('summary').click()
            assert page.locator('#development').is_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
            assert not errors,errors
            results.append(dict(width=width,charts_visible=2,no_page_overflow=True,rows=expected,
                                development_expandable=True,local_links_resolve=True,page_errors=errors))
            page.close()
        browser.close()
    (output/'browser-validation.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--output-directory',type=Path)
    a=p.parse_args()
    if a.output_directory:
        a.output_directory.mkdir(parents=True,exist_ok=True);check(a.output_directory)
    else:
        with tempfile.TemporaryDirectory(prefix='quant-etf-ui-') as tmp:check(Path(tmp))
