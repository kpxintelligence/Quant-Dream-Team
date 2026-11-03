"""Check capital-study charts, report values, links and mobile layouts."""
import argparse
import json
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT/'docs/reports/capital-50m-liquidity-2026'


def check(output, report_directory=REPORT):
    from playwright.sync_api import sync_playwright
    report_directory = report_directory.resolve()
    manifest = json.loads((report_directory/'render-manifest.json').read_text())
    report = json.loads((report_directory/'report.json').read_text())
    metrics = report['cases'][report['selected']+'-base']['metrics']
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in (320, 768, 1440):
            page = browser.new_page(viewport={'width':width, 'height':1000}, device_scale_factor=1)
            errors = []; page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto((report_directory/'index.html').as_uri(), wait_until='load')
            for name in ('comparison.png', 'risk-return.png'):
                chart = page.locator(f'img[src="{name}"]')
                assert chart.evaluate('(img) => img.complete && img.naturalWidth >= 1000 && img.clientHeight > 90')
                assert chart.locator('..').get_attribute('href') == name
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'), width
            for name, count in manifest['rows'].items():
                assert page.locator(f'#{name} tbody tr').count() == count
            text = page.locator('body').inner_text()
            for required in ('กำไรสุทธิสูงสุด', f"{metrics['pnl']:,.2f}", f"{metrics['average_monthly']:,.2f}",
                             'เลือกจาก 2022–2025', 'ตัวที่เลือกก่อนเปิดผล2026', 'กำไรที่รับรู้', 'FX ยังไม่ถูกจำลอง',
                             f"{report['loss_budget_thb']:,.2f}"):
                assert required in text, required
            for href in page.locator('a').evaluate_all('(links) => links.map(a => a.getAttribute("href"))'):
                if not href.startswith(('https:', 'http:', '#')): assert (report_directory/href).is_file(), href
            page.screenshot(path=str(output/f'qa-{width}.png'), full_page=True)
            if width in (320, 1440):
                page.screenshot(path=str(output/f'qa-{width}-viewport.png'))
                page.locator('img[src="comparison.png"]').scroll_into_view_if_needed()
                page.screenshot(path=str(output/f'qa-{width}-chart-viewport.png'))
            for item in page.locator('summary').all(): item.click()
            assert page.locator('#development').is_visible() and page.locator('#all-cases').is_visible()
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1')
            assert not errors, errors
            results.append(dict(width=width, charts_visible=2, no_page_overflow=True, rows=manifest['rows'],
                                tables_expandable=True, local_links_resolve=True, page_errors=errors))
            page.close()
        browser.close()
    (output/'browser-validation.json').write_text(json.dumps(results, indent=2)+'\n')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--output-directory', type=Path)
    p.add_argument('--report-directory', type=Path, default=REPORT)
    args = p.parse_args()
    if args.output_directory:
        args.output_directory.mkdir(parents=True, exist_ok=True); check(args.output_directory, args.report_directory)
    else:
        with tempfile.TemporaryDirectory(prefix='quant-capital-ui-') as tmp: check(Path(tmp), args.report_directory)
