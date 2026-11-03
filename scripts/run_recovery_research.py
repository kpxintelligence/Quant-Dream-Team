#!/usr/bin/env python3
"""Separate, frozen development and diagnostic evaluation of recovery controls."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.diversified_research import Budget, Spec, etf_sim, load_bundle
from quant_core.recovery_research import RecoveryPolicy, grid, select, simulate

FILES=('quant_core/recovery_research.py','quant_core/diversified_research.py',
       'scripts/run_recovery_research.py','scripts/fetch_recovery_history.py',
       'docs/recovery-risk-protocol.md')
DEFAULT_OUTPUT=ROOT/'docs/reports/recovery-risk-2026'


def digest(raw):return hashlib.sha256(raw).hexdigest()
def fingerprints():return {p:digest((ROOT/p).read_bytes()) for p in FILES}
def write(path,obj):path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def pack(path,obj):
    raw=gzip.compress(json.dumps(obj,separators=(',',':'),allow_nan=False).encode(),mtime=0)
    path.write_bytes(raw)
    return digest(raw)


def develop(data,meta,out):
    if (out/'selection.json').exists():
        raise ValueError('Preserve the existing frozen selection; use a new output directory for a new study')
    train={'etf':{s:[r for r in rows if r['date']<'2026-01-01'] for s,rows in data['etf'].items()}}
    trials=[]
    for policy in grid():
        r=simulate(train,policy,'2022-01-01','2025-12-31',48)
        trials.append(dict(id=policy.id,policy=asdict(policy),metrics=r['metrics'],monthly=r['monthly'],gap_stress=r['gap_stress']))
        print(policy.id,json.dumps(r['metrics']),flush=True)
    selected,diagnostic=select(trials)
    policy=next(p for p in grid() if p.id==(selected if selected!='CASH' else diagnostic))
    rerun=simulate(train,policy,'2022-01-01','2025-12-31',48,record=True,cash_only=selected=='CASH')
    ledger_hash=pack(out/'development-ledger.json.gz',rerun)
    selection=dict(frozen_at=datetime.now(timezone.utc).isoformat(),code_sha256=fingerprints(),
                   base_data_sha256=meta['data_sha256'],development='2022-01-01/2025-12-31 continuous',
                   selected=selected,diagnostic_candidate=diagnostic,policy=asdict(policy),trials=trials,
                   development_ledger_sha256=ledger_hash,
                   seen_period='2026-01/2026-09: already inspected; diagnostic only',
                   additional_period='2026-10: download only after this selection; continue the same account')
    write(out/'selection.json',selection)
    print(json.dumps({k:selection[k] for k in ('selected','diagnostic_candidate','frozen_at')}),flush=True)


def load_selection(out,meta):
    selection=json.loads((out/'selection.json').read_text())
    if selection['code_sha256']!=fingerprints() or selection['base_data_sha256']!=meta['data_sha256']:
        raise ValueError('Frozen selection code/data mismatch')
    return selection


def summarize(r):
    daily={}
    for p in r['trace']:
        day=datetime.fromtimestamp(p['t'],timezone.utc).date().isoformat()
        daily[day]=dict(date=day,equity=p['equity'],peak=p.get('peak'),state=p.get('state'))
    return dict(metrics=r['metrics'],monthly=r['monthly'],daily=list(daily.values()),
                gap_stress=r.get('gap_stress'),config=r.get('config'),transitions=r.get('transitions',[]))


def evaluate(data,meta,out,extended):
    if (out/'report.json').exists():
        raise ValueError('Do not overwrite evaluated evidence; use a separate output for a new study')
    selection=load_selection(out,meta)
    selection_hash=digest((out/'selection.json').read_bytes())
    extra_meta=None
    if (extended/'manifest.json').exists():
        extra_meta=json.loads((extended/'manifest.json').read_text())
        raw=(extended/'prices.json.gz').read_bytes()
        if (extra_meta['data_sha256']!=digest(raw) or extra_meta['selection_sha256']!=selection_hash
                or extra_meta['base_data_sha256']!=meta['data_sha256']):
            raise ValueError('October dataset provenance mismatch')
        expanded=json.loads(gzip.decompress(raw))
        for symbol,rows in data['etf'].items():
            if expanded['etf'][symbol][:len(rows)]!=rows:
                raise ValueError('Historical data was rewritten')
        data=expanded
    end='2026-10-31' if extra_meta else '2026-09-30'
    policy=RecoveryPolicy(**selection['policy'])
    ledgers={}
    for name,permanent,cost in (('selected_recovery',False,.0005),('matched_permanent',True,.0005),
                                ('selected_cost_stress',False,.001)):
        ledgers[name]=simulate(data,policy,'2026-01-01',end,12,Budget(fee=cost,slip=cost),
                               permanent=permanent,record=True,cash_only=selection['selected']=='CASH')
    baseline=etf_sim(data,Spec('etf',252,1),2026,Budget(loss_budget_thb=800_000),record=True)
    baseline['config']=dict(budget=asdict(Budget(loss_budget_thb=800_000)),strategy='original ETF with 800k trigger')
    m=baseline['metrics']
    m['risk_pass']=m['adverse_dd']<=1_000_000 and m['adverse_dd_pct']<=10
    m['target_pass']=m['risk_pass'] and m['hits']==m['months']
    ledgers['old_etf_baseline']=baseline
    ledger_hash=pack(out/'evaluation-ledgers.json.gz',ledgers)
    cases={name:summarize(r) for name,r in ledgers.items()}
    for name,c in cases.items():print(name,json.dumps(c['metrics']),flush=True)
    report=dict(created_at=datetime.now(timezone.utc).isoformat(),selection_sha256=selection_hash,
                code_sha256=fingerprints(),ledger_sha256=ledger_hash,base_dataset=meta['data_sha256'],
                additional_dataset=extra_meta,selected=selection['selected'],policy=selection['policy'],
                period_end=end,target=dict(capital=10_000_000,monthly=250_000,max_drawdown=1_000_000,max_drawdown_pct=10),
                scope='Offline total-return ETF simulation; no withdrawals, no live orders',
                seen_period='2026-01 through 2026-09: diagnostic, not unseen',
                additional_period='2026-10: one additional retrospective month, same account' if extra_meta else 'Unavailable; not simulated',
                cases=cases)
    write(out/'report.json',report)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/diversified-profit-2026')
    p.add_argument('--extended-cache',type=Path,default=Path.home()/'.vibe-trading/research/recovery-risk-2026')
    p.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    p.add_argument('--phase',choices=('develop','evaluate'),required=True)
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    data,meta=load_bundle(a.cache)
    if a.phase=='develop':develop(data,meta,a.output)
    else:evaluate(data,meta,a.output,a.extended_cache)


if __name__=='__main__':main()
