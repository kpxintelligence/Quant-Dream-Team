"""Verify the delivered Kronos research report and its actual rendered charts."""
import argparse
import json
from pathlib import Path
import tempfile

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'docs/reports/kronos-concentration-2026'


def check(output):
    from playwright.sync_api import sync_playwright
    report=json.loads((REPORT/'report.json').read_text())
    expected={'base':9,'cost-stress':9,'monthly':10,'forecast':5}
    assert len(report['cases'])==expected['base']+expected['cost-stress']
    results=[]
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width in (320,768,1440):
            page=browser.new_page(viewport={'width':width,'height':1000},device_scale_factor=1)
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto((REPORT/'index.html').as_uri(),wait_until='load')
            for name in ('comparison.png','forecast-quality.png'):
                chart=page.locator(f'img[src="{name}"]')
                chart.wait_for(state='visible')
                assert chart.evaluate('(img) => img.complete && img.naturalWidth >= 1000 && img.clientHeight > 90')
                assert chart.locator('..').get_attribute('href')==name
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),width
            for id_,count in expected.items():assert page.locator(f'#{id_} tbody tr').count()==count
            content=page.locator('body').inner_text()
            for text in ('เป้ากำไรยังไม่ผ่าน','972,590.60','235,949.65','ไม่ใช่ unseen test'):
                assert text in content,text
            # All local evidence links must resolve in the delivered repository.
            for href in page.locator('a').evaluate_all('(links) => links.map(a => a.getAttribute("href"))'):
                if not href.startswith(('https:','http:','#')):assert (REPORT/href).is_file(),href
            assert not errors,errors
            page.screenshot(path=str(output/f'qa-{width}.png'),full_page=True)
            if width in (320,1440):page.screenshot(path=str(output/f'qa-{width}-viewport.png'))
            results.append(dict(width=width,charts_visible=2,no_page_overflow=True,
                                page_errors=errors,row_counts=expected,local_links_resolve=True))
            page.close()
        browser.close()
    (output/'browser-validation.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps(results,indent=2))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--output-directory',type=Path)
    args=p.parse_args()
    if args.output_directory:
        args.output_directory.mkdir(parents=True,exist_ok=True)
        check(args.output_directory)
    else:
        with tempfile.TemporaryDirectory(prefix='quant-kronos-ui-') as directory:check(Path(directory))
