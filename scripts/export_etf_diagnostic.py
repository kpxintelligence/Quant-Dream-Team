#!/usr/bin/env python3
"""Retain the retrospective case's ledger, verifying it matches the original run."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
from quant_core.etf_research import Strategy,simulate
from quant_core.diversified_research import Budget
from run_etf_research import CACHE,DEFAULT,COSTS,inputs,packed,read,sha,stamp,write
from validate_etf_research import audit


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=DEFAULT);p.add_argument('--cache',type=Path,default=CACHE)
    a=p.parse_args();data,_=inputs(a.cache,a.directory);report=read(a.directory/'report.json')
    candidate=report['retrospective_best_risk_pass']
    if candidate is None:raise ValueError('No retrospective risk-pass case')
    ledgers={};checks={}
    for cost,rate in COSTS.items():
        key=candidate+'-'+cost;case=report['cases'][key];cfg=case['config']
        result=simulate(data,Strategy(**cfg['strategy']),cfg['fraction'],'2026-01-01','2026-10-30',10,Budget(fee=rate,slip=rate))
        assert result['metrics']==case['metrics'] and result['monthly']==case['monthly']
        assert sha(packed(result))==report['checks'][key]['ledger_sha256']
        checks[key]=audit(result,data);ledgers[key]=result
    raw=packed(ledgers);(a.directory/'retrospective-ledgers.json.gz').write_bytes(raw)
    write(a.directory/'retrospective-export.json',dict(exported_at=stamp(),case=candidate,checks=checks,
          report_sha256=sha((a.directory/'report.json').read_bytes()),ledger_sha256=sha(raw),
          status='Post-result evidence export only; no parameter or selection changes'))
    print(json.dumps(dict(case=candidate,exact_ledger_hashes_match=True,ledger_bytes=len(raw))))


if __name__=='__main__':main()
