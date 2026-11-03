"""Check the delivered report, including its visible chart, without any network."""
import argparse
import json
from pathlib import Path
import tempfile

ROOT=Path(__file__).resolve().parents[1]
REPORT=ROOT/'docs/reports/recovery-risk-2026'


def check(output):
    from playwright.sync_api import sync_playwright
    report=json.loads((REPORT/'report.json').read_text())
    selection=json.loads((REPORT/'selection.json').read_text())
    expected={'comparison':len(report['cases']),
              'monthly':len(report['cases']['selected_recovery']['monthly']),
              'development':len(selection['trials']),'stress':4}
    results=[]
    with sync_playwright() as p:
        browser=p.chromium.launch()
        for width in (320,768,1440):
            page=browser.new_page(viewport={'width':width,'height':1000},device_scale_factor=1)
            errors=[]
            page.on('pageerror',lambda error:errors.append(str(error)))
            page.goto((REPORT/'index.html').as_uri(),wait_until='load')
            chart=page.locator('img[src="comparison.png"]')
            chart.wait_for(state='visible')
            assert chart.evaluate('(img) => img.complete && img.naturalWidth >= 1000 && img.clientHeight > 100')
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),width
            for id_,count in expected.items():assert page.locator(f'#{id_} tbody tr').count()==count
            assert page.get_by_text('ยังไม่เลือกใช้กฎใหม่',exact=False).count()>=1
            assert '370,493.31' in page.locator('body').inner_text()
            assert not errors,errors
            page.screenshot(path=str(output/f'qa-{width}.png'),full_page=True)
            if width in (320,1440):page.screenshot(path=str(output/f'qa-{width}-viewport.png'))
            # The chart can be opened at its full native resolution on a narrow screen.
            assert chart.locator('..').get_attribute('href')=='comparison.png'
            results.append(dict(width=width,chart_visible=True,no_page_overflow=True,
                                page_errors=errors,row_counts=expected))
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
        with tempfile.TemporaryDirectory(prefix='quant-recovery-ui-') as directory:check(Path(directory))
