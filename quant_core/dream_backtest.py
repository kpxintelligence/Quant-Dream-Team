"""Offline component research, NOT a replay of every Dream Team engine.

No live account/state access. Missing historical AI/order-book inputs are never
replaced by invented strategy profits. Each scenario has its own initial capital.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Assumptions:
    capital_thb:float=10_000_000
    thb_per_usd:float=35
    fee:float=.001
    slippage:float=.001
    core_fraction:float=.85
    core_spot_fraction:float=1/3
    margin_exit_ratio:float=.10
    etf_invested_fraction:float=.99

    def __post_init__(self):
        for k in ('capital_thb','thb_per_usd'):
            if not math.isfinite(getattr(self,k)) or getattr(self,k)<=0: raise ValueError(k)
        for k in ('fee','slippage'):
            if not math.isfinite(getattr(self,k)) or not 0<=getattr(self,k)<1: raise ValueError(k)
        for k in ('core_fraction','core_spot_fraction','margin_exit_ratio','etf_invested_fraction'):
            if not math.isfinite(getattr(self,k)) or not 0<getattr(self,k)<1: raise ValueError(k)


def iso(t):
    return datetime.fromtimestamp(t,timezone.utc).isoformat()


def guard_exit(rate,hours,negative_streak):
    return negative_streak>=3 or rate*8/hours<=-.00025


def metrics(initial,final,daily,fees,slippage,max_dd,**extra):
    return {'initial_thb':round(initial,2),'final_thb':round(final,2),
            'net_pnl_thb':round(final-initial,2),'return_pct':round(100*(final/initial-1),4),
            'max_drawdown_pct':round(max_dd,4),'fees_thb':round(fees,2),
            'slippage_thb':round(slippage,2),'days':len(daily),**extra}


def yield_core(data,a=None):
    a=a or Assumptions(); fx=a.thb_per_usd
    spot={r['t']:r for r in data['spot']}; perp={r['t']:r for r in data['perp']}; mark={r['t']:r for r in data['mark']}
    times=sorted(spot)
    if len(times)<2 or set(spot)!=set(perp) or set(spot)!=set(mark): raise ValueError('Unaligned markets')
    if any(y-x!=3600 for x,y in zip(times,times[1:])): raise ValueError('Missing hourly prices')
    funding={r['t']:r for r in data['funding']}
    if len(funding)!=len(data['funding']) or not set(funding)<=set(times): raise ValueError('Invalid funding alignment')
    initial=a.capital_thb/fx; core=initial*a.core_fraction
    idle=initial-core; margin=core; qty=0.; entry_perp=0.
    entry_at=times[1]; pending=None; closed=False; streak=0
    fees=slip=funding_sum=0.; peak=initial; max_dd=0.; min_margin_ratio=None
    daily=[]; ledger=[]; funding_ledger=[]; exit_reason=None; exit_at=None

    def fill(t,market,side,q,price,reason):
        nonlocal fees,slip
        filled=price*(1+a.slippage if side=='buy' else 1-a.slippage)
        fee=round(q*filled*a.fee,2)
        impact=q*abs(filled-price)
        fees+=fee;slip+=impact
        ledger.append({'time':iso(t),'market':market,'side':side,'qty':q,'reference':price,
                       'fill':filled,'fee_usd':fee,'slippage_usd':impact,'reason':reason})
        return filled,fee

    def value(s,p):
        return idle+margin+qty*(s*(1-a.slippage)*(1-a.fee)+entry_perp-p*(1+a.slippage)*(1+a.fee))

    def observe(s,p):
        nonlocal peak,max_dd
        equity=value(s,p);peak=max(peak,equity)
        dd=100*(1-equity/peak);max_dd=max(max_dd,dd)
        return equity,dd

    def close(t,s,p,reason):
        nonlocal margin,qty,closed,exit_reason,exit_at
        sf,sfee=fill(t,'spot','sell',qty,s,reason)
        pf,pfee=fill(t,'perp','buy',qty,p,reason)
        margin+=qty*sf-sfee+qty*(entry_perp-pf)-pfee
        qty=0.;closed=True;exit_reason=reason;exit_at=iso(t)

    for t in times:
        s,p,m=spot[t],perp[t],mark[t]
        if pending and t>=pending and qty:
            close(t,s['o'],p['o'],'funding_guard')
        # Settlement is credited only to positions that already existed.
        event=funding.get(t)
        if event:
            if not math.isfinite(event['rate']) or not math.isfinite(event['hours']) or event['hours']<=0:
                raise ValueError('Invalid funding')
            streak=streak+1 if event['rate']<0 else 0
            if qty:
                payment=qty*m['o']*event['rate']
                margin+=payment;funding_sum+=payment
                funding_ledger.append({'time':iso(t),'qty':qty,'rate':event['rate'],
                                       'mark_hour_open':m['o'],'payment_usd':payment,
                                       'payment_thb':round(payment*fx,2)})
                if guard_exit(event['rate'],event['hours'],streak): pending=t+3600
        if t==entry_at and not closed:
            qty=math.floor(core*a.core_spot_fraction/(s['o']*(1+a.slippage)*(1+a.fee))*1000)/1000
            if qty<=0: raise ValueError('Capital below modeled 0.001 BTC lot')
            sf,sfee=fill(t,'spot','buy',qty,s['o'],'initial_entry')
            entry_perp,pfee=fill(t,'perp','sell',qty,p['o'],'initial_entry')
            margin-=qty*sf+sfee+pfee
        observe(s['o'],m['o'])
        if qty:
            ratio=(margin+qty*(entry_perp-m['h']))/(qty*m['h'])
            min_margin_ratio=ratio if min_margin_ratio is None else min(min_margin_ratio,ratio)
            if ratio<=a.margin_exit_ratio:
                close(t+3599,s['l'],max(p['h'],m['h']),'margin_stress_exit')
        if t==times[-1] and qty:
            close(t+3599,s['c'],p['c'],'end_of_test')
        equity,dd=observe(s['c'],m['c'])
        if t==times[-1] or iso(t)[:10]!=iso(t+3600)[:10]:
            daily.append({'date':iso(t)[:10],'equity_thb':round(equity*fx,2),'drawdown_pct':dd})
    final=(idle+margin)*fx
    basis=(final-a.capital_thb)/fx-funding_sum+fees+slip
    return {'metrics':metrics(a.capital_thb,final,daily,fees*fx,slip*fx,max_dd,
                funding_thb=round(funding_sum*fx,2),basis_pnl_thb=round(basis*fx,2),
                min_margin_ratio_pct=None if min_margin_ratio is None else round(100*min_margin_ratio,4),
                exit_reason=exit_reason,exit_time=exit_at,execution_legs=len(ledger),
                funding_payments=len(funding_ledger)),
            'daily':daily,'trades':ledger,'funding':funding_ledger}


def etf_engine():
    """Private analysis-only module; suppress its runtime writer and data fetcher."""
    path=ROOT/'executors/etf_barbell_engine.py'
    spec=importlib.util.spec_from_file_location('qdt_offline_etf_analysis',path)
    engine=importlib.util.module_from_spec(spec)
    sys.path.insert(0,str(ROOT/'executors'))
    try: spec.loader.exec_module(engine)
    finally: sys.path.pop(0)
    engine.atomic_json=lambda *args,**kwargs:None
    return engine


def etf_allocation(engine,series,before):
    def historical(symbol,**kwargs):
        rows=[r for r in series[symbol.replace('%5E','^')] if r['date']<before]
        if not rows: raise ValueError('No past data')
        return {'closes':[r['c'] for r in rows],'highs':[r['h'] for r in rows],
                'volumes':[r['v'] for r in rows],'updated_at':rows[-1]['date']+'T21:00:00+00:00'}
    engine.fetch_yahoo_chart=historical
    result=engine.analyze_etf_barbell()
    if result['data_status']!='fresh': raise ValueError('Incomplete prior ETF inputs')
    return result['recommended_allocation_pct'],result['macro_regime']


def etf_barbell(series,a=None,*,buy_hold_spy=False):
    a=a or Assumptions();fx=a.thb_per_usd;engine=etf_engine()
    symbols=('SPY','GLD','SGOV','TQQQ')
    bydate={s:{r['date']:r for r in series[s]} for s in (*symbols,'^VIX')}
    dates=sorted(d for d in bydate['SPY'] if d.startswith('2024-'))
    if not dates or any({d for d in bydate[s] if d.startswith('2024-')}!=set(dates) for s in bydate):
        raise ValueError('Unaligned ETF sessions')
    cash=a.capital_thb/fx; qty={s:0. for s in symbols}
    fees=slip=max_dd=0.;peak=cash;last_month=None
    daily=[];ledger=[];selections=[]

    def fill(day,s,side,q,reference,reason):
        nonlocal cash,fees,slip
        price=reference*(1+a.slippage if side=='buy' else 1-a.slippage)
        fee=round(q*price*a.fee,2)
        impact=q*abs(price-reference)
        if side=='buy':cash-=q*price+fee;qty[s]+=q
        else:cash+=q*price-fee;qty[s]-=q
        fees+=fee;slip+=impact
        if cash<-.011 or qty[s]<-1e-8: raise ValueError('Overspent simulated account')
        ledger.append({'date':day,'symbol':s,'side':side,'qty':q,'reference':reference,
                       'fill':price,'fee_usd':fee,'slippage_usd':impact,'reason':reason,
                       'quantity_units':'adjusted_total_return_units'})

    for day in dates:
        current={s:bydate[s][day]['adjusted_close'] for s in symbols}
        if last_month is None or (not buy_hold_spy and day[:7]!=last_month):
            if buy_hold_spy:
                allocation={'SPY_QQQ':100,'GLD':0,'SGOV_CASH_SHIELD':0,'ALPHA_ETF':0}
                regime='SPY buy-and-hold benchmark'
            else:
                allocation,regime=etf_allocation(engine,series,day)
            prior=max(d for d in bydate['SPY'] if d<day)
            prices={s:bydate[s][prior]['adjusted_close'] for s in symbols}
            equity=cash+sum(qty[s]*prices[s] for s in symbols)
            owned={s:{'qty':qty[s],'price':prices[s],'value':qty[s]*prices[s]} for s in symbols}
            # Both target amounts and sell quantities are fixed before the fill day.
            plan=engine.rebalance_plan(allocation,equity*a.etf_invested_fraction,owned)
            selections.append({'month':day[:7],'decision_date':prior,'fill_date':day,
                               'regime':regime,'allocation':allocation,'planned_orders':plan})
            for order in plan:
                s=order['symbol'];side=order['side']
                if side=='sell': q=min(qty[s],float(order['qty']))
                else:
                    notional=min(order['usd'],max(0,cash-.01)/(1+a.fee))
                    q=math.floor(notional/(current[s]*(1+a.slippage))*1e9)/1e9
                if q>0: fill(day,s,side,q,current[s],'monthly_rebalance')
            last_month=day[:7]
        if day==dates[-1]:
            for s in symbols:
                if qty[s]>0:fill(day,s,'sell',qty[s],current[s],'end_of_test')
        equity=cash+sum(qty[s]*current[s]*(1-a.slippage)*(1-a.fee) for s in symbols)
        peak=max(peak,equity);dd=100*(1-equity/peak);max_dd=max(max_dd,dd)
        daily.append({'date':day,'equity_thb':round(equity*fx,2),'drawdown_pct':dd})
    return {'metrics':metrics(a.capital_thb,cash*fx,daily,fees*fx,slip*fx,max_dd,
                              execution_legs=len(ledger),rebalance_months=len(selections)),
            'daily':daily,'trades':ledger,'selection':selections}


def load_data(cache):
    manifest=json.loads((cache/'manifest.json').read_text())
    raw=(cache/'prices.json.gz').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=manifest['data_sha256']: raise ValueError('Input hash mismatch')
    data=json.loads(gzip.decompress(raw))
    return data,manifest
