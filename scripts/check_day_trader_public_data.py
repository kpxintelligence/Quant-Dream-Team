#!/usr/bin/env python3
"""Bounded, read-only public data smoke checks. Never uses brokerage keys/orders.

Kept separate from deterministic CI because public endpoints can rate-limit.
SEC is excluded until an explicit SEC_USER_AGENT identity is configured.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    'scanner':['trader-scanner/scan.py','universe','--no-write','--json'],
    'news':['trader-news/news.py','--tickers','TSLA','--no-sec','--no-moves','--dry-run','--json'],
    'alerts':['trader-alerts/alerts.py','quote','TSLA','--json'],
    'pelosi':['trader-pelosi/ptr.py','index','--year','2026','--member','pelosi','--limit','5','--json'],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--installed-root',type=Path,default=ROOT / 'vendor/day-trader')
    parser.add_argument('--report',type=Path,required=True)
    args = parser.parse_args()
    root = args.installed_root.expanduser().resolve()
    env = {'PATH':os.environ.get('PATH',''),'PYTHONIOENCODING':'utf-8'}
    try:
        import certifi
        env['SSL_CERT_FILE'] = certifi.where()
    except ImportError:
        pass  # use the interpreter's verified system certificate store
    with tempfile.TemporaryDirectory(prefix='qdt-public-data-') as tmp:
        def check(item):
            name, command = item
            try:
                p = subprocess.run([sys.executable,str(root / command[0]),*command[1:]],cwd=tmp,
                                   env=env,capture_output=True,text=True,timeout=50)
                row = {'exit_code':p.returncode,'status':'unavailable','command':command,
                       'note':p.stderr.strip()[:300]}
                try:
                    data = json.loads(p.stdout)
                except ValueError:
                    row['note'] = row['note'] or p.stdout[:200]
                    return name,row
                if name == 'scanner':
                    row['records'] = data.get('count',0)
                    row['source_rows'] = data.get('rows',0)
                    valid = row['records'] > 0 and row['source_rows'] >= row['records']
                elif name == 'news':
                    row['records'],row['notes'] = len(data.get('items',[])),data.get('notes',[])
                    valid = row['records'] > 0 and not row['notes']
                elif name == 'alerts':
                    row['records'],row['errors'] = len(data.get('quotes',{})),data.get('errors',[])
                    valid = row['records'] > 0 and not row['errors']
                else:
                    row['records'] = len(data) if isinstance(data,list) else 0
                    valid = isinstance(data,list) and all(item.get('doc_id') for item in data)
                row['status'] = 'passed' if p.returncode == 0 and valid else 'partial_or_unavailable'
                return name,row
            except subprocess.TimeoutExpired:
                return name,{'status':'timeout','note':'Read-only request exceeded 50 seconds; stopped'}
            except (KeyError,TypeError,ValueError) as exc:
                return name,{'status':'unexpected_format','note':str(exc)[:200]}
        with ThreadPoolExecutor(max_workers=4) as pool:
            result = dict(pool.map(check,CASES.items()))
    result['analyst'] = {'status':'not_attempted','note':'SEC identity not configured for this check; offline parser tested separately'}
    report = {'tested_at':datetime.now(timezone.utc).isoformat(),
              'commit':json.loads((ROOT / 'vendor/day-trader.lock.json').read_text())['commit'],
              'scope':'read_only_public_endpoints_no_credentials_or_orders','results':result}
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    for name,row in result.items():
        print(name,row['status'],row.get('records',''),row.get('note',''))
    return int(any(result[name]['status'] != 'passed' for name in CASES))


if __name__ == '__main__':
    raise SystemExit(main())
