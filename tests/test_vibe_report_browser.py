"""Check the delivered report at phone, tablet and desktop widths."""
import argparse
import json
from pathlib import Path
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT/'docs/reports/vibe-kronos-2026'


def check(output):
    from playwright.sync_api import sync_playwright
    expected = {'cases': 4, 'monthly': 10, 'costs': 4, 'gaps': 4, 'roles': 5}
    results = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for width in (320, 768, 1440):
            page = browser.new_page(viewport={'width': width, 'height': 1000}, device_scale_factor=1)
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto((REPORT/'index.html').as_uri(), wait_until='load')
            chart = page.locator('img[src="comparison.png"]')
            chart.wait_for(state='visible')
            assert chart.evaluate('(img) => img.complete && img.naturalWidth >= 1000 && img.clientHeight > 90')
            assert chart.locator('..').get_attribute('href') == 'comparison.png'
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'), width
            for name, count in expected.items():
                assert page.locator(f'#{name} tbody tr').count() == count
            text = page.locator('body').inner_text()
            for required in ('เป้ากำไรยังไม่ผ่าน', '53,189.76', '27,049.29',
                             '1,023,430.74', 'ไม่ใช่ unseen test', 'ไม่ใช่ห้าโมเดลอิสระ'):
                assert required in text, required
            for href in page.locator('a').evaluate_all('(links) => links.map(a => a.getAttribute("href"))'):
                if not href.startswith(('http:', 'https:', '#')):
                    assert (REPORT/href).is_file(), href
            assert not errors, errors
            page.screenshot(path=str(output/f'qa-{width}.png'), full_page=True)
            if width in (320, 1440):
                page.screenshot(path=str(output/f'qa-{width}-viewport.png'))
                chart.scroll_into_view_if_needed()
                page.screenshot(path=str(output/f'qa-{width}-chart-viewport.png'))
            results.append(dict(width=width, chart_visible=True, no_page_overflow=True,
                                row_counts=expected, page_errors=errors, local_links_resolve=True))
            page.close()
        browser.close()
    (output/'browser-validation.json').write_text(json.dumps(results, indent=2)+'\n')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-directory', type=Path)
    args = parser.parse_args()
    if args.output_directory:
        args.output_directory.mkdir(parents=True, exist_ok=True)
        check(args.output_directory)
    else:
        with tempfile.TemporaryDirectory(prefix='quant-vibe-ui-') as directory:
            check(Path(directory))
