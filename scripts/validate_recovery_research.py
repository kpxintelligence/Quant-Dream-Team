#!/usr/bin/env python3
"""Replay cash, positions, costs and risk independently from source bars and events."""
import argparse
from collections import defaultdict
import copy
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
from run_recovery_research import DEFAULT_OUTPUT, digest, fingerprints, write


def close(a,b,tol=.001):
    if abs(a-b)>tol:raise AssertionError((a,b,tol))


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
            cap=max(0.,min(.9*after*fx,cfg['policy']['multiple']*max(0.,after*fx-d['floor']-reserve-50_000)))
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
    p.add_argument('--output',type=Path,default=DEFAULT_OUTPUT)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/recovery-risk-2026')
    p.add_argument('--base-cache',type=Path,default=Path.home()/'.vibe-trading/research/diversified-profit-2026')
    a=p.parse_args();out=a.output
    sraw=(out/'selection.json').read_bytes();selection=json.loads(sraw);report=json.loads((out/'report.json').read_text())
    assert digest(sraw)==report['selection_sha256']
    assert selection['code_sha256']==report['code_sha256']==fingerprints()
    assert selection['frozen_at']<report['created_at']
    from quant_core.diversified_research import load_bundle
    base,base_meta=load_bundle(a.base_cache)
    assert base_meta['data_sha256']==selection['base_data_sha256']==report['base_dataset']
    data=base
    if report['additional_dataset']:
        raw=(a.cache/'prices.json.gz').read_bytes();meta=json.loads((a.cache/'manifest.json').read_text())
        assert meta==report['additional_dataset'] and digest(raw)==meta['data_sha256']
        assert meta['selection_sha256']==digest(sraw)
        data=json.loads(gzip.decompress(raw))
        for symbol,rows in base['etf'].items():assert data['etf'][symbol][:len(rows)]==rows
        for source in meta['sources']:
            assert source['fetched_at']>=selection['frozen_at']
            symbol=source['url'].rsplit('/',1)[-1]
            assert digest((a.cache/f'yahoo-{symbol}.json').read_bytes())==source['sha256']
        assert len(meta['new_dates'])==22
    expected=[f'{y}-{m:02d}' for y in range(2022,2026) for m in range(1,13)]
    trials=selection['trials'];assert len(trials)==12
    for r in trials:
        assert [m['month'] for m in r['monthly']]==expected
        close(sum(m['pnl'] for m in r['monthly']),r['metrics']['pnl'])
    eligible=[r for r in trials if r['metrics']['risk_pass'] and r['metrics']['pnl']>0]
    rank=sorted(eligible,key=lambda r:(-r['metrics']['hits'],-r['metrics']['pnl'],r['id']))
    assert selection['selected']==(rank[0]['id'] if rank else 'CASH')
    development_raw=(out/'development-ledger.json.gz').read_bytes()
    assert digest(development_raw)==selection['development_ledger_sha256']
    checks={'development':audit(json.loads(gzip.decompress(development_raw)),base)}
    raw=(out/'evaluation-ledgers.json.gz').read_bytes();assert digest(raw)==report['ledger_sha256']
    ledgers=json.loads(gzip.decompress(raw))
    for name,r in ledgers.items():
        assert r['metrics']==report['cases'][name]['metrics'] and r['monthly']==report['cases'][name]['monthly']
        checks[name]=audit(r,data)
    recovered=ledgers['selected_recovery'];parked=ledgers['matched_permanent']
    park=next((r['t'] for r in parked['transitions'] if r['state']=='PARKED'),None)
    if park:
        for kind in ('trade','expense'):
            assert [e for e in recovered['events'] if e['t']<=park and e['kind']==kind]==[e for e in parked['events'] if e['t']<=park and e['kind']==kind]
    # October may extend a test, but may not revise any January-September decision.
    from quant_core.recovery_research import RecoveryPolicy, simulate
    prefix=simulate(base,RecoveryPolicy(**selection['policy']),'2026-01-01','2026-09-30',12,
                    record=True,cash_only=selection['selected']=='CASH')
    cutoff=1790812800
    for key in ('trace','events','decisions'):
        assert prefix[key]==[r for r in recovered[key] if r['t']<cutoff],key
    result=dict(checks=checks,selection_rebuilt=True,source_hashes_verified=True,
                historical_prefix_unchanged=True,october_same_account_verified=bool(report['additional_dataset']),
                permanent_comparator_identical_before_pause=True,validator_sha256=digest(Path(__file__).read_bytes()))
    write(out/'validation.json',result);print(json.dumps(result,indent=2))


if __name__=='__main__':main()
