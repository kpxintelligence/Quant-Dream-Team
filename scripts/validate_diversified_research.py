#!/usr/bin/env python3
"""Independent source-price, wallet, monthly income and portfolio-budget audit."""
import argparse
from collections import defaultdict
from datetime import datetime,timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.diversified_research import load_bundle


def close(a,b,tol=.0001):
    if abs(a-b)>tol:raise AssertionError((a,b,tol))


def validate(report,selection,ledgers,data):
    for p,h in report['code_sha256'].items():assert hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h,p
    assert report['code_sha256']==selection['code_sha256']
    assert report['dataset']['data_sha256']==selection['data_sha256']
    assert selection['frozen_at']<report['created_at']
    def pick(rows,risk):
        for r in rows:assert set(r['years'])=={'2022','2023','2024','2025'}
        valid=[r for r in rows if (not risk or all(m['risk_pass'] for m in r['years'].values())) and sum(m['pnl'] for m in r['years'].values())>0]
        def key(r):
            m=list(r['years'].values());return (-sum(v['hits'] for v in m),-min(v['pnl'] for v in m),-sum(v['pnl'] for v in m),r['id'])
        return sorted(valid,key=key)[0]['id'] if valid else 'CASH'
    assert len(selection['component_trials'])==18 and len(selection['portfolio_trials'])==35
    for f,picked in selection['component_selection'].items():assert pick([r for r in selection['component_trials'] if r['spec']['family']==f],False)==picked
    picked=pick(selection['portfolio_trials'],True)
    assert selection['portfolio_id']==(picked if picked!='CASH' else 'weights-0-0-0-100')
    for r in selection['component_trials']+selection['portfolio_trials']:
        for year,m in r['years'].items():
            monthly=r['monthly'][year];assert len(monthly)==12
            close(sum(v['pnl'] for v in monthly),m['pnl'],.01)
            assert m['hits']==sum(v['pnl']>=250000 and v['realized']>=250000 for v in monthly)
    crypto={s:{k:{r['t']:r for r in rows} for k,rows in markets.items()} for s,markets in data['crypto'].items()}
    etf={}
    for s,rows in data['etf'].items():
        etf[s]={t:(r,phase) for r in rows for t,phase in ((r['open_t'],'o'),(r['close_t']-1,'c'),(r['close_t'],'c'))}
    def quote(key,t,execution=False):
        market,s=key.split(':')
        if market=='etf':return etf[s][t]
        base=t-t%14400;row=crypto[s]['spot' if market=='spot' else 'trade' if execution else 'mark'][base]
        return row,'o' if t%14400==0 else 'c'
    checks=[]
    for name,parts in ledgers.items():
        if name=='previous_breakout':continue
        for p in parts:
            a=p['budget'];r=p['result'];fx=a['fx'];cash=a['capital']/fx;positions={};realized=0.
            fees=slip=fund=opex=0.;cursor=0;events=r['events'];monthly_realized=defaultdict(float)
            peak=cash;dd=dd_pct=adverse=adverse_pct=0.;hard=False
            def consume(e):
                nonlocal cash,realized,fees,slip,fund,opex
                month=datetime.fromtimestamp(e['t'],timezone.utc).strftime('%Y-%m')
                change=0.
                if e['kind']=='expense':
                    amount=5000*(a['capital']/10_000_000)/fx;close(amount,e['amount'])
                    cash-=amount;realized-=amount;opex+=amount;change=-amount
                elif e['kind']=='funding':
                    key=e['key'];s=key.split(':')[1];pos=positions[key]
                    rate=crypto[s]['funding'][e['t']]['rate'];mark=crypto[s]['mark'][e['t']]['o']
                    close(e['rate'],rate);close(e['mark'],mark)
                    amount=-pos['q']*mark*rate;close(amount,e['amount'])
                    cash+=amount;realized+=amount;fund+=amount;change=amount
                else:
                    key=e['key'];delta=e['delta'];row,field=quote(key,e['t'],True)
                    close(e['reference'],row[field])
                    fill=row[field]*(1+a['slip'] if delta>0 else 1-a['slip']);fee=round(abs(delta)*fill*a['fee'],2)
                    close(e['fill'],fill);close(e['fee'],fee)
                    old=positions.get(key,{'q':0.,'entry':fill});q=old['q'];entry=old['entry']
                    closed=min(abs(q),abs(delta)) if q*delta<0 else 0.
                    gain=closed*(1 if q>0 else -1)*(fill-entry)
                    close(e['realized_before_fee'],gain)
                    if key.startswith(('spot:','etf:')):
                        assert q+delta>=-1e-7;cash-=delta*fill+fee
                    else:cash+=gain-fee
                    realized+=gain-fee;change=gain-fee;fees+=fee;slip+=abs(delta)*abs(fill-row[field])
                    new=q+delta
                    if abs(new)<1e-7:positions.pop(key,None)
                    else:
                        if q*delta>=0:entry=(abs(q)*entry+abs(delta)*fill)/abs(new)
                        positions[key]={'q':new,'entry':entry}
                monthly_realized[month]+=change*fx
            def matches(point):
                if abs(cash-point['cash'])>1e-5 or set(positions)!=set(point['positions']):return False
                return all(abs(p[k]-point['positions'][s][k])<1e-7 for s,p in positions.items() for k in ('q','entry'))
            for point in r['trace']:
                t=point['t']
                # Open snapshots can precede same-timestamp entries; forced exits
                # and funding precede them. Reconcile the actual ordered ledger.
                while cursor<len(events) and events[cursor]['t']<t:
                    consume(events[cursor]);cursor+=1
                while not matches(point) and cursor<len(events) and events[cursor]['t']==t:
                    consume(events[cursor]);cursor+=1
                assert matches(point),(name,p['family'],t)
                eq=cash;stress=cash
                has_worst=False
                for key,pos in positions.items():
                    row,field=quote(key,t);px=row[field]
                    is_spot=key.startswith(('spot:','etf:'))
                    eq+=pos['q']*px if is_spot else pos['q']*(px-pos['entry'])
                    worst=row['l'] if pos['q']>=0 else row['h']
                    stress+=pos['q']*worst if is_spot else pos['q']*(worst-pos['entry'])
                    stress-=abs(pos['q'])*worst*(a['fee']+a['slip'])
                    has_worst=has_worst or (t%14400==14398 if not key.startswith('etf:') else t==row['close_t']-1)
                if not has_worst:stress=eq
                close(point['equity'],eq*fx,.001);close(point['realized'],realized*fx,.001)
                old_peak=peak;peak=max(peak,eq);loss=max(0,peak-eq)
                dd=max(dd,loss);dd_pct=max(dd_pct,100*loss/peak)
                gap=max(loss,old_peak-stress,0);adverse=max(adverse,gap)
                adverse_pct=max(adverse_pct,100*loss/peak,100*max(0,old_peak-stress)/old_peak)
                if gap>=(a['loss_budget_thb'] if a.get('loss_budget_thb') is not None else a['capital']*.1)/fx:hard=True
            assert cursor==len(events) and not positions
            m=r['metrics'];close(cash*fx,m['final'],.001);close(realized*fx,m['pnl'],.001)
            for observed,key in ((fees,'fees'),(slip,'slippage'),(fund,'funding'),(opex,'opex'),(dd,'close_dd'),(adverse,'adverse_dd')):close(observed*fx,m[key],.001)
            close(dd_pct,m['close_dd_pct']);close(adverse_pct,m['adverse_dd_pct']);assert hard==m['hard_halt']
            assert len(r['monthly'])==9
            for month in r['monthly']:
                close(month['realized'],monthly_realized[month['month']],.001)
                close(month['pnl'],month['realized'],.001)
            checks.append(dict(case=name,sleeve=p['family'],events=len(events),marks=len(r['trace']),ledger_prices_funding_and_drawdowns=True))
        capital=sum(p['budget']['capital'] for p in parts);close(capital,10_000_000)
        c=report['cases'][name];m=c['metrics']
        close(sum(p['result']['metrics']['pnl'] for p in parts),m['pnl'],.001)
        close(sum(p['result']['metrics']['adverse_dd'] for p in parts),m['adverse_dd'],.001)
        close(sum(p['result']['metrics']['opex'] for p in parts),45000,.001)
        current={i:p['budget']['capital'] for i,p in enumerate(parts)};points=defaultdict(list)
        for i,p in enumerate(parts):
            for point in p['result']['trace']:points[point['t']].append((i,point['equity']))
        peak=capital;dd=dd_pct=0
        for _,updates in sorted(points.items()):
            for i,eq in updates:current[i]=eq
            eq=sum(current.values());peak=max(peak,eq);dd=max(dd,peak-eq);dd_pct=max(dd_pct,100*(peak-eq)/peak)
        close(dd,m['close_dd'],.001);close(dd_pct,m['close_dd_pct'])
        hits=sum(x['pnl']>=250000 and x['realized']>=250000 for x in c['monthly'])
        assert hits==m['hits'] and m['risk_pass']==(m['adverse_dd']<=1_000_000 and dd_pct<=10)
        assert m['target_pass']==(m['risk_pass'] and hits==9)
        if name.startswith('selected'):
            active=[p for p in parts if p['id']!='CASH']
            close(sum(p['budget']['loss_budget_thb'] for p in active),800000 if active else 0)
            for p in parts:close(p['budget']['capital'],10_000_000*selection['weights'][p['family']])
    # Legacy comparator: independent final futures wallet/settlement check.
    old=ledgers['previous_breakout'];cash=10_000_000/35;pos={}
    for e in old['events']:
        s=e.get('symbol');kind=e['kind']
        if kind=='entry':pos[s]=dict(q=e['q'],side=e['side'],entry=e['fill']);cash-=e['fee']
        elif kind=='exit':
            p=pos[s];pnl=e['q']*p['side']*(e['fill']-p['entry']);close(pnl,e['pnl_before_fee']);cash+=pnl-e['fee'];p['q']-=e['q']
            if p['q']<1e-7:del pos[s]
        elif kind=='funding':
            amount=-pos[s]['q']*pos[s]['side']*crypto[s]['mark'][e['t']]['o']*crypto[s]['funding'][e['t']]['rate'];close(amount,e['payment']);cash+=amount
        else:cash-=e['amount']
    assert not pos
    close(cash*35,old['metrics']['final_thb'],.001)
    close(cash*35-10_000_000,report['cases']['previous_breakout']['metrics']['pnl'],.001)
    return dict(selection_rebuilt=True,new_sleeve_checks=checks,legacy_final_wallet_reconciles=True,
                capital_not_double_counted=True,monthly_expense_not_duplicated=True,holdout_months=9,
                october_unvalidated=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/diversified-profit-2026')
    p.add_argument('--report',type=Path,default=ROOT/'docs/reports/diversified-profit-2026/report.json')
    a=p.parse_args();data,meta=load_bundle(a.cache);r=json.loads(a.report.read_text());out=a.report.parent
    raw=(out/'selection.json').read_bytes();assert hashlib.sha256(raw).hexdigest()==r['selection_sha256']
    packed=(out/'ledgers.json.gz').read_bytes();assert hashlib.sha256(packed).hexdigest()==r['ledger_sha256']
    assert meta['data_sha256']==r['dataset']['data_sha256']
    result=validate(r,json.loads(raw),json.loads(gzip.decompress(packed)),data)
    result['validator_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (out/'validation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
