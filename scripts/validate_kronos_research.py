#!/usr/bin/env python3
"""Independent ledger replay for fixed exposure; does not call the trading engine.

Ledger arithmetic is carried forward from the frozen recovery auditor, with the
prespecified exposure cap changed here. The earlier auditor remains unchanged.
"""
import argparse
from collections import defaultdict
import copy
from datetime import datetime,timezone
import gzip
import json
from pathlib import Path
import statistics
import struct
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
from run_kronos_research import DEFAULT,fingerprints,load,sha,write
from quant_core.kronos_research import ASSETS,FRACTIONS,MODES,digest,windows


def close(a,b,tol=.001):
    if abs(a-b)>tol:raise AssertionError((a,b,tol))


def f32(value):
    """Reproduce the upstream float32 ratio rounding without importing torch."""
    return struct.unpack('f',struct.pack('f',value))[0]


def audit(result,data):
    cfg=result['config'];a=cfg['budget'];fx=a['fx'];new='policy' in cfg
    quotes={f'etf:{s}':{t:(r,field) for r in rows for t,field in
                       ((r['open_t'],'o'),(r['close_t']-1,'c'),(r['close_t'],'c'))}
            for s,rows in data['etf'].items()}
    cash=a['capital']/fx;positions={};realized=fees=slippage=opex=0.
    cursor=0;events=result['events'];peak=cash;dd=dd_pct=adverse=adverse_pct=0.
    monthly=defaultdict(float);state='ACTIVE';hard=False;expense_count=0
    snapshots={0:(cash,{},expense_count)}

    def consume(event):
        nonlocal cash,realized,fees,slippage,opex,state,expense_count
        month=datetime.fromtimestamp(event['t'],timezone.utc).strftime('%Y-%m')
        kind=event['kind']
        if kind=='state':
            assert new and event['previous']==state
            assert state!='DEAD' or event['state']=='DEAD'
            state=event['state']
            return
        if kind=='expense':
            amount=5000/fx;close(amount,event['amount'])
            expense_count+=1;cash-=amount;realized-=amount;opex+=amount
            monthly[month]-=amount*fx
            return
        assert kind=='trade'
        key=event['key'];delta=event['delta'];row,field=quotes[key][event['t']]
        ref=row[field];fill=ref*(1+a['slip'] if delta>0 else 1-a['slip'])
        fee=round(abs(delta)*fill*a['fee'],2)
        close(event['reference'],ref);close(event['fill'],fill);close(event['fee'],fee)
        if new and delta>0:assert state in ('ACTIVE','RECOVERY')
        old=positions.get(key,dict(q=0.,entry=fill));q=old['q'];entry=old['entry']
        assert q+delta>=-1e-7
        gain=min(q,-delta)*(fill-entry) if delta<0 else 0.
        close(event['realized_before_fee'],gain)
        cash-=delta*fill+fee;realized+=gain-fee;fees+=fee
        slippage+=abs(delta)*abs(fill-ref);monthly[month]+=(gain-fee)*fx
        assert cash>=-1e-5
        qty=q+delta
        if abs(qty)<1e-7:positions.pop(key,None)
        else:
            if delta>0:entry=(q*entry+delta*fill)/qty
            positions[key]=dict(q=qty,entry=entry)

    def advance():
        nonlocal cursor
        consume(events[cursor]);cursor+=1
        snapshots[cursor]=(cash,copy.deepcopy(positions),expense_count)

    def matches(point):
        return (abs(point['cash']-cash)<1e-5 and set(point['positions'])==set(positions)
                and all(abs(p[k]-point['positions'][key][k])<1e-7 for key,p in positions.items() for k in ('q','entry')))

    for p in result['trace']:
        t=p['t']
        if new:
            assert cursor<=p['event_cursor']<=len(events)
            while cursor<p['event_cursor']:
                assert events[cursor]['t']<=t
                advance()
        else:
            while cursor<len(events) and events[cursor]['t']<t:advance()
            while not matches(p) and cursor<len(events) and events[cursor]['t']==t:advance()
        assert matches(p),(t,cash,p['cash'])
        equity=cash;low_equity=cash;has_worst=False
        for key,pos in positions.items():
            row,field=quotes[key][t];price=row[field]
            equity+=pos['q']*price
            low_equity+=pos['q']*row['l']
            low_equity-=(pos['q']*row['l']*a['slip']+round(pos['q']*row['l']*(1-a['slip'])*a['fee'],2)
                         if new else pos['q']*row['l']*(a['fee']+a['slip']))
            has_worst=has_worst or t==row['close_t']-1
        if not has_worst:low_equity=equity
        close(p['equity'],equity*fx);close(p['realized'],realized*fx)
        previous_peak=peak;peak=max(peak,equity)
        loss=max(0.,peak-equity);gap=max(loss,previous_peak-low_equity,0.)
        dd=max(dd,loss);adverse=max(adverse,gap)
        dd_pct=max(dd_pct,100*loss/peak)
        adverse_pct=max(adverse_pct,100*loss/peak,100*max(0.,previous_peak-low_equity)/previous_peak)
        if gap>=(1_000_000 if new else a['loss_budget_thb'])/fx:hard=True
        if new:
            for key,price in p['prices'].items():
                row,field=quotes[key][t];close(price,row[field])
                if p['worst'] is not None:close(p['worst'][key],row['l'])
            close(p['peak'],peak*fx);close(p['floor'],peak*fx-1_000_000)
            close(p['prior_peak'],previous_peak*fx)
            close(p['expense_reserve'],max(0,cfg['planned_months']-expense_count)*5000)
            assert p['state']==state
            close(p['observed_dd'],dd*fx);close(p['adverse_dd'],adverse*fx)
    assert cursor==len(events) and not positions
    metrics=result['metrics']
    for v,key in ((cash,'final'),(realized,'pnl'),(fees,'fees'),(slippage,'slippage'),
                  (opex,'opex'),(dd,'close_dd'),(adverse,'adverse_dd')):close(v*fx,metrics[key])
    close(dd_pct,metrics['close_dd_pct']);close(adverse_pct,metrics['adverse_dd_pct'])
    assert hard==metrics['hard_halt']
    assert metrics['risk_pass']==(dd*fx<=1_000_000 and adverse*fx<=1_000_000 and max(dd_pct,adverse_pct)<=10)
    assert len(result['monthly'])==metrics['months']==expense_count
    for row in result['monthly']:
        close(row['pnl'],monthly[row['month']]);close(row['realized'],monthly[row['month']])
    hits=sum(m['pnl']>=250_000 and m['realized']>=250_000 for m in result['monthly'])
    assert hits==metrics['hits']
    assert metrics['target_pass']==(hits==metrics['months'] and metrics['risk_pass'])
    close(sum(m['pnl'] for m in result['monthly']),metrics['pnl'])

    worst_snapshots={str(p):0. for p in (10,20,50,100)}
    if new:
        for d in result['decisions']:
            bc,bp,bn=snapshots[d['event_start']];ac,ap,an=snapshots[d['event_end']]
            def value(c,p):return c+sum(v['q']*quotes[k][d['t']][0]['o'] for k,v in p.items())
            before=value(bc,bp);after=value(ac,ap);gross=after-ac
            close(d['before_equity'],before*fx);close(d['after_equity'],after*fx)
            close(d['projected_cost'],(before-after)*fx)
            reserve=max(0,cfg['planned_months']-an)*5000
            cap=max(0.,min(cfg['fraction']*after*fx,after*fx-reserve-50_000))
            close(d['reserve'],reserve);close(d['cap'],cap);close(d['gross'],gross*fx)
            assert gross*fx<=cap+.001
            if not d['allow_increase']:assert gross<=value(0,bp)+1e-5
            if ap:
                for drop in worst_snapshots:
                    eq=ac
                    for key,pos in ap.items():
                        fill=quotes[key][d['t']][0]['o']*(1-int(drop)/100)*(1-a['slip'])
                        eq+=pos['q']*fill-round(pos['q']*fill*a['fee'],2)
                    worst_snapshots[drop]=max(worst_snapshots[drop],d['peak']-eq*fx,0.)
        for drop,loss in worst_snapshots.items():close(loss,result['gap_stress'][drop]['loss_thb'])
        assert metrics['resumes']==sum(x['reason']=='cooldown_complete' for x in result['transitions'])
        close(metrics['final_peak'],peak*fx)
    return dict(events=len(events),marks=len(result['trace']),decisions=len(result.get('decisions',[])),
                months=metrics['months'],cash_positions_costs_monthly_risk_reconciled=True,gap_snapshots_reconciled=new)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=DEFAULT)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/recovery-risk-2026')
    a=p.parse_args();out=a.directory;data,meta=load(a.cache)
    report=json.loads((out/'report.json').read_text());plan=json.loads((out/'frozen.json').read_text())
    pred=json.loads((out/'forecasts.json').read_text())
    assert sha((out/'frozen.json').read_bytes())==report['frozen_sha256']==pred['frozen_sha256']
    assert sha((out/'forecasts.json').read_bytes())==report['forecasts_sha256']
    assert report['code_sha256']==plan['code_sha256']==fingerprints()
    assert meta==report['dataset'] and meta['data_sha256']==plan['data_sha256']
    assert plan['frozen_at']<pred['created_at']<report['created_at']
    raw=(out/'inputs.json.gz').read_bytes();assert sha(raw)==plan['inputs_sha256']==pred['inputs_sha256']
    inputs=json.loads(gzip.decompress(raw));assert inputs==windows(data)
    forecasts={r['date']:r for r in pred['predictions']}
    assert list(forecasts)==plan['forecast_dates'] and len(forecasts)==len(inputs)==49
    assert len(report['cases'])==18
    for w in inputs:
        f=forecasts[w['date']];assert f['input_sha256']==digest(w)
        assert f['asof']==w['asof'] and f['asof_t']==w['asof_t'] and f['asof']<f['date']
        for symbol in ASSETS:
            ratio=f32(f32(f['paths'][symbol][-1]['close'])/f32(w['histories'][symbol][-1]['close']))
            close(f['returns'][symbol],f32(ratio-1),1e-12)
    raw=(out/'ledgers.json.gz').read_bytes();assert sha(raw)==report['ledger_sha256']
    ledgers=json.loads(gzip.decompress(raw));checks={}
    dates={r['date']:i for i,r in enumerate(data['etf']['SPY'])}
    from quant_core.diversified_research import Spec,etf_plan
    for name,r in ledgers.items():
        assert r['metrics']==report['cases'][name]['metrics'] and r['monthly']==report['cases'][name]['monthly']
        assert r['config']['fraction'] in FRACTIONS and r['config']['mode'] in MODES
        checks[name]=audit(r,data)
        base={};month=None
        for row in r['plans']:
            day=row['date'];mode=r['config']['mode']
            if day[:7]!=month:base=etf_plan(data,dates[day],Spec('etf',252,1));month=day[:7]
            if mode=='momentum':expected={s:v/sum(base.values()) for s,v in base.items()}
            else:
                f=forecasts[day];assert f['asof_t']<row['t']
                eligible=sorted([s for s in ASSETS if f['returns'][s]>.002],key=lambda s:(-f['returns'][s],s))
                if mode=='kronos_top1':expected={eligible[0]:1.} if eligible else {}
                else:expected={s:v/sum(base.values()) for s,v in base.items() if s=='SGOV' or s in eligible}
            assert expected==row['weights'],(name,day)
        # Costs may change halts, but not the forecast or scheduled signal plan.
        if name.endswith('double_cost'):
            assert r['plans']==ledgers[name.replace('double_cost','base')]['plans']
    for symbol,m in report['forecast_metrics'].items():
        rows={r['date']:r for r in data['etf'][symbol]};observations=m['observations']
        for x in observations:
            f=forecasts[x['date']]
            actual=rows[f['future_dates'][-1]]['c']/rows[f['asof']]['c']-1
            close(x['actual'],actual,1e-12);close(x['predicted'],f['returns'][symbol],1e-12)
        close(m['mae_return_pct'],100*statistics.mean(abs(x['predicted']-x['actual']) for x in observations))
        close(m['naive_flat_mae_return_pct'],100*statistics.mean(abs(x['actual']) for x in observations))
    result=dict(checks=checks,source_and_model_fingerprints_frozen=True,past_only_input_bundle_verified=True,
                forecast_inputs=245,signal_plans_rebuilt=True,same_signal_plans_in_cost_stress=True,
                forecast_metrics_rebuilt=True,validator_sha256=sha(Path(__file__).read_bytes()))
    write(out/'validation.json',result)
    print(json.dumps({'cases':len(checks),'marks':sum(x['marks'] for x in checks.values()),
                      'events':sum(x['events'] for x in checks.values()),'decisions':sum(x['decisions'] for x in checks.values()),
                      'past_only_input_bundle_verified':True,'signal_plans_rebuilt':True},indent=2))


if __name__=='__main__':main()
