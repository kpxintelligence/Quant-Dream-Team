#!/usr/bin/env python3
"""Freeze ETF research, select on 2022–2025, and diagnose 2026 separately."""
import argparse
from dataclasses import asdict
from datetime import datetime,timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
from quant_core.diversified_research import Budget
from quant_core.etf_research import FRACTIONS,UNIVERSE,choose,simulate,strategies
from fetch_etf_history import BASE,CACHE,DEFAULT,load
from validate_etf_research import audit

FILES=('quant_core/etf_research.py','scripts/run_etf_research.py','scripts/fetch_etf_history.py',
       'scripts/validate_etf_research.py','docs/etf-research-protocol.md',
       'quant_core/kronos_research.py','quant_core/recovery_research.py','quant_core/diversified_research.py',
       'scripts/validate_kronos_research.py','scripts/fetch_dream_team_history.py','requirements/test.lock')
COSTS={'base':.0005,'double_cost':.001}


def sha(raw):return hashlib.sha256(raw).hexdigest()
def stamp():return datetime.now(timezone.utc).isoformat()
def read(path):return json.loads(path.read_text())
def write(path,obj):path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def fingerprints():return {f:sha((ROOT/f).read_bytes()) for f in FILES}
def packed(value):return gzip.compress(json.dumps(value,separators=(',',':'),allow_nan=False).encode(),mtime=0)


def check_freeze(out):
    f=read(out/'frozen.json')
    if f['code_sha256']!=fingerprints():raise ValueError('Frozen research code changed')
    return f


def prepare(out):
    out.mkdir(parents=True,exist_ok=True)
    if (out/'frozen.json').exists():raise ValueError('Keep frozen evidence; choose a new study directory')
    base=read(BASE/'manifest.json')
    write(out/'frozen.json',dict(frozen_at=stamp(),code_sha256=fingerprints(),
          base_data_sha256=base['data_sha256'],universe=list(UNIVERSE),
          strategies=[asdict(s) for s in strategies()],fractions=list(FRACTIONS),costs=COSTS,
          development='2022-01-01/2025-12-31 continuous',diagnostic='2026-01-01/2026-10-30 fresh account',
          target=dict(capital=10_000_000,monthly_profit=250_000,max_drawdown=1_000_000,max_drawdown_pct=10),
          status='Previously seen 2026; no live orders or withdrawals'))
    print('Frozen before downloading the additional ETF history',flush=True)


def inputs(cache,out):
    f=check_freeze(out);data,meta=load(cache)
    if meta['frozen_sha256']!=sha((out/'frozen.json').read_bytes()) or meta['base_data_sha256']!=f['base_data_sha256']:
        raise ValueError('Input provenance differs from freeze')
    if read(out/'input-manifest.json')!=meta:raise ValueError('Stored input manifest differs')
    return data,meta


def summarize(result,daily=False):
    summary={k:result[k] for k in ('metrics','monthly','config','gap_stress')}
    if daily:
        summary['daily']=[dict(date=datetime.fromtimestamp(p['t'],timezone.utc).date().isoformat(),equity=p['equity'],state=p['state'])
                          for p in result['trace'] if p['phase']=='close_after_settlement']
    return summary


def develop(data,meta,out):
    if (out/'selection.json').exists():raise ValueError('Development already recorded')
    training={'etf':{s:[r for r in rs if r['date']<'2026-01-01'] for s,rs in data['etf'].items()}}
    cases={};checks={};started=time.monotonic()
    for strategy in strategies():
        for fraction in FRACTIONS:
            key=f'{strategy.id}-{int(fraction*100)}';cases[key]={};reference=None
            for name,cost in COSTS.items():
                result=simulate(training,strategy,fraction,'2022-01-01','2025-12-31',48,Budget(fee=cost,slip=cost))
                if reference is not None and reference!=result['plans']:raise ValueError('Cost stress changed signal plans')
                reference=result['plans']
                checks[key+'-'+name]=dict(**audit(result,training),ledger_sha256=sha(packed(result)))
                cases[key][name]=summarize(result)
            print(key,json.dumps({k:dict(pnl=v['metrics']['pnl'],hits=v['metrics']['hits'],risk_pass=v['metrics']['risk_pass']) for k,v in cases[key].items()}),flush=True)
    choice=choose(cases)
    family_picks={s.id:choose({k:v for k,v in cases.items() if k.rsplit('-',1)[0]==s.id}) for s in strategies()}
    write(out/'development.json',dict(cases=cases,checks=checks,seconds=time.monotonic()-started))
    selection=dict(frozen_at=stamp(),**choice,family_picks=family_picks,
                   development_sha256=sha((out/'development.json').read_bytes()),data_sha256=meta['data_sha256'],
                   frozen_sha256=sha((out/'frozen.json').read_bytes()))
    write(out/'selection.json',selection)
    print(json.dumps(dict(selected=choice['selected'],diagnostic=choice['diagnostic'],eligible=len(choice['eligible']))),flush=True)


def evaluate(data,meta,out):
    if (out/'report.json').exists():raise ValueError('Keep evaluated evidence; choose another directory')
    selection=read(out/'selection.json');development=read(out/'development.json')
    if selection['frozen_sha256']!=sha((out/'frozen.json').read_bytes()) or selection['data_sha256']!=meta['data_sha256'] or selection['development_sha256']!=sha((out/'development.json').read_bytes()):
        raise ValueError('Development selection changed')
    if choose(development['cases'])['selected']!=selection['selected']:raise ValueError('Selection does not reproduce')
    candidate=selection['selected'] if selection['selected']!='CASH' else selection['diagnostic']
    retained={candidate,'spy-99','jepi-99'}
    cases={};checks={};ledgers={};started=time.monotonic()
    for strategy in strategies():
        for fraction in FRACTIONS:
            key=f'{strategy.id}-{int(fraction*100)}';reference=None
            for name,cost in COSTS.items():
                full_key=key+'-'+name
                result=simulate(data,strategy,fraction,'2026-01-01','2026-10-30',10,Budget(fee=cost,slip=cost))
                if reference is not None and reference!=result['plans']:raise ValueError('Cost stress changed signal plans')
                reference=result['plans']
                checks[full_key]=dict(**audit(result,data),ledger_sha256=sha(packed(result)))
                cases[full_key]=summarize(result,True)
                if key in retained:ledgers[full_key]=result
            m=cases[key+'-base']['metrics']
            print(key,json.dumps({k:m[k] for k in ('pnl','average_monthly','hits','adverse_dd','risk_pass')}),flush=True)
    raw=packed(ledgers);(out/'selected-ledgers.json.gz').write_bytes(raw)
    # Retrospective ranking is shown as diagnostic only and cannot change selection.
    safe=[k for k in development['cases'] if all(cases[k+'-'+c]['metrics']['risk_pass'] for c in COSTS)]
    ranked=sorted(safe,key=lambda k:(-min(cases[k+'-'+c]['metrics']['hits'] for c in COSTS),
                                    -min(cases[k+'-'+c]['metrics']['pnl'] for c in COSTS),k))
    report=dict(created_at=stamp(),selection_sha256=sha((out/'selection.json').read_bytes()),
                data_sha256=meta['data_sha256'],ledger_sha256=sha(raw),cases=cases,checks=checks,
                retained_ledgers=sorted(ledgers),candidate=candidate,selected=selection['selected'],
                retrospective_best_risk_pass=ranked[0] if ranked else None,
                seconds=time.monotonic()-started,period='2026-01-01/2026-10-30',
                goal_pass=selection['selected']!='CASH' and all(cases[candidate+'-'+c]['metrics']['target_pass'] for c in COSTS),
                any_case_goal_pass=any(all(cases[k+'-'+c]['metrics']['target_pass'] for c in COSTS) for k in development['cases']),
                status='Previously seen diagnostic; new 2026 accounts, no withdrawals or live orders')
    write(out/'report.json',report)
    print(json.dumps({k:report[k] for k in ('selected','candidate','retrospective_best_risk_pass','goal_pass','any_case_goal_pass')}),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase',choices=('prepare','develop','evaluate'),required=True)
    p.add_argument('--directory',type=Path,default=DEFAULT);p.add_argument('--cache',type=Path,default=CACHE)
    a=p.parse_args()
    if a.phase=='prepare':prepare(a.directory)
    else:
        data,meta=inputs(a.cache,a.directory)
        (develop if a.phase=='develop' else evaluate)(data,meta,a.directory)


if __name__=='__main__':main()
