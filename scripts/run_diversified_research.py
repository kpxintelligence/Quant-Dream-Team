#!/usr/bin/env python3
"""Freeze 2022–25 component/portfolio selection before the 2026 partial holdout."""
import argparse
from dataclasses import asdict
from datetime import datetime,timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.diversified_research import (Budget,Spec,cash_sim,choose,combine,crypto_sim,etf_sim,
                                            grid,load_bundle,prepare_crypto,weights)
from quant_core.profit_research import Candidate,simulate as original_simulate

FILES=('quant_core/diversified_research.py','scripts/fetch_diversified_history.py',
       'scripts/run_diversified_research.py','docs/diversified-profit-protocol.md','quant_core/profit_research.py')


def fingerprints():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in FILES}


def write(path,value):path.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')


def run(data,spec,year,capital=10_000_000,cost=.0005,record=False,features=None,loss_budget=None):
    a=Budget(capital=capital,fee=cost,slip=cost,loss_budget_thb=loss_budget)
    if spec is None:return cash_sim(data,year,a,record)
    if spec.family=='etf':return etf_sim(data,spec,year,a,record)
    return crypto_sim(data,spec,year,a,features,record)


def develop(data,meta,out):
    cutoff=1767225600 # 2026-01-01
    train={'crypto':{s:{k:[r for r in rows if r['t']<cutoff] for k,rows in market.items()} for s,market in data['crypto'].items()},
           'etf':{s:[r for r in rows if r['date']<'2026-01-01'] for s,rows in data['etf'].items()}}
    trials=[];feature_cache={};by_id={s.id:s for s in grid()}
    for n,s in enumerate(grid(),1):
        f=prepare_crypto(train,s) if s.family!='etf' else None
        feature_cache[s.id]=f
        results={str(y):run(train,s,y,features=f) for y in (2022,2023,2024,2025)}
        trials.append(dict(id=s.id,spec=asdict(s),years={y:r['metrics'] for y,r in results.items()},monthly={y:r['monthly'] for y,r in results.items()}))
        print(f'Development mechanism {n}/18: {s.id}',flush=True)
    selected={family:choose([r for r in trials if r['spec']['family']==family],require_risk=False) for family in ('carry','pair','etf')}
    cache={}
    def get_part(family,fraction,year,loss_budget):
        selected_id=selected.get(family,'CASH');key=(selected_id,fraction,year,loss_budget)
        if key not in cache:cache[key]=run(train,by_id.get(selected_id),year,10_000_000*fraction,features=feature_cache.get(selected_id),loss_budget=loss_budget)
        return cache[key]
    portfolios=[]
    for n,w in enumerate(weights(),1):
        years={};monthly={}
        active=sum(v>0 and selected.get(f,'CASH')!='CASH' for f,v in zip(('carry','pair','etf','cash'),w))
        for y in (2022,2023,2024,2025):
            parts=[get_part(f,v,y,800_000/active if active and selected.get(f,'CASH')!='CASH' else None) for f,v in zip(('carry','pair','etf','cash'),w) if v>0]
            result=combine(parts);years[str(y)]=result['metrics'];monthly[str(y)]=result['monthly']
        id_='weights-'+'-'.join(str(int(v*100)) for v in w)
        portfolios.append(dict(id=id_,weights=dict(zip(('carry','pair','etf','cash'),w)),years=years,monthly=monthly))
        print(f'Development portfolio {n}/35: {id_}',flush=True)
    picked=choose(portfolios)
    chosen=next((p for p in portfolios if p['id']==picked),next(p for p in portfolios if p['id']=='weights-0-0-0-100'))
    selection=dict(frozen_at=datetime.now(timezone.utc).isoformat(),code_sha256=fingerprints(),data_sha256=meta['data_sha256'],
                   component_selection=selected,component_trials=trials,portfolio_trials=portfolios,
                   portfolio_id=chosen['id'],weights=chosen['weights'],train_years=[2022,2023,2024,2025],
                   holdout='2026-01-01/2026-09-30',monthly_target_thb=250_000)
    write(out/'selection.json',selection)
    return selection


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/diversified-profit-2026')
    p.add_argument('--output',type=Path,default=ROOT/'docs/reports/diversified-profit-2026')
    p.add_argument('--phase',choices=('develop','holdout','all'),default='all')
    a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
    data,meta=load_bundle(a.cache);path=a.output/'selection.json'
    selection=develop(data,meta,a.output) if a.phase=='develop' or a.phase=='all' and not path.exists() else json.loads(path.read_text())
    if selection['code_sha256']!=fingerprints() or selection['data_sha256']!=meta['data_sha256']:raise ValueError('Frozen selection fingerprint mismatch')
    print(json.dumps({k:selection[k] for k in ('component_selection','portfolio_id','weights','frozen_at')},indent=2),flush=True)
    if a.phase=='develop':return
    by_id={s.id:s for s in grid()};feature_cache={}
    for family,id_ in selection['component_selection'].items():
        if id_!='CASH' and family!='etf':feature_cache[id_]=prepare_crypto(data,by_id[id_])
    cases={};ledgers={}
    def add_case(name,parts,config):
        r=combine([p['result'] for p in parts]);ledgers[name]=parts
        # One end-of-day value is sufficient for the report graph; audit has all marks.
        daily={}
        for point in r['trace']:
            day=datetime.fromtimestamp(point['t'],timezone.utc).date().isoformat();daily[day]=point['equity']
        cases[name]=dict(config=config,metrics=r['metrics'],monthly=r['monthly'],daily=[dict(date=d,equity=v) for d,v in daily.items()])
        print(name,json.dumps(r['metrics']),flush=True)
    for cost,name in ((.0005,'selected_portfolio'),(.001,'selected_cost_stress')):
        parts=[]
        active=sum(v>0 and selection['component_selection'].get(f,'CASH')!='CASH' for f,v in selection['weights'].items())
        for family,fraction in selection['weights'].items():
            if fraction<=0:continue
            id_=selection['component_selection'].get(family,'CASH');s=by_id.get(id_)
            loss_budget=800_000/active if active and id_!='CASH' else None
            r=run(data,s,2026,10_000_000*fraction,cost,True,feature_cache.get(id_),loss_budget)
            parts.append(dict(family=family,id=id_,budget=asdict(Budget(capital=10_000_000*fraction,fee=cost,slip=cost,loss_budget_thb=loss_budget)),result=r))
        add_case(name,parts,selection['weights'])
    for family,id_ in selection['component_selection'].items():
        r=run(data,by_id.get(id_),2026,record=True,features=feature_cache.get(id_))
        add_case(family,[dict(family=family,id=id_,budget=asdict(Budget()),result=r)],{'component_id':id_})
    legacy=original_simulate(data['crypto'],Candidate('breakout',40,200,.75,True),2026,record=True)
    m=legacy['metrics'];monthly=[dict(month=v['month'],pnl=v['net_pnl_thb'],realized=v['realized_net_thb']) for v in legacy['monthly']]
    hits=sum(v['pnl']>=250_000 and v['realized']>=250_000 for v in monthly)
    baseline=dict(initial=m['initial_thb'],final=m['final_thb'],pnl=m['net_pnl_thb'],average_monthly=m['average_monthly_thb'],hits=hits,
                  months=m['months'],close_dd=m['max_close_drawdown_thb'],close_dd_pct=m['max_close_drawdown_pct'],
                  adverse_dd=m['max_adverse_drawdown_thb'],adverse_dd_pct=m['max_adverse_drawdown_pct'],risk_pass=m['risk_pass'],
                  hard_halt=m['hard_halted'],target_pass=m['risk_pass'] and hits==len(monthly),fees=m['fees_thb'],slippage=m['slippage_thb'],
                  funding=m['funding_net_thb'],opex=m['operating_expenses_thb'])
    cases['previous_breakout']=dict(config={'id':'breakout-40-200-r0.75-both'},metrics=baseline,monthly=monthly,
                                    daily=[dict(date=r['date'],equity=r['equity_thb']) for r in legacy['daily']])
    ledgers['previous_breakout']=legacy
    packed=gzip.compress(json.dumps(ledgers,separators=(',',':'),allow_nan=False).encode(),mtime=0)
    (a.output/'ledgers.json.gz').write_bytes(packed)
    report=dict(created_at=datetime.now(timezone.utc).isoformat(),selection_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                ledger_sha256=hashlib.sha256(packed).hexdigest(),code_sha256=fingerprints(),dataset=meta,
                selection={'component_selection':selection['component_selection'],'weights':selection['weights'],'portfolio_id':selection['portfolio_id']},
                target=dict(monthly=250000,capital=10000000,max_drawdown=1000000,max_drawdown_pct=10),cases=cases)
    write(a.output/'report.json',report)


if __name__=='__main__':main()
