#!/usr/bin/env python3
"""Independently reconcile component trades, reserve flows, monthly P&L and NAV."""
import argparse
from collections import defaultdict
from datetime import datetime,timedelta
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.dream_backtest import load_data
from quant_core.day_backtest import load_data as load_day_data, market_fill, Assumptions as DayAssumptions


def close(one,two,tolerance=.011):
    if abs(one-two)>tolerance:raise AssertionError((one,two))


def verify(report,dream_cache,day_cache):
    for path,digest in report['code_sha256'].items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest()==digest,path
    data,manifest=load_data(dream_cache)
    assert manifest['data_sha256']==report['datasets']['dream']['data_sha256']
    bars,_,meta=load_day_data(day_cache,interval=1)
    assert meta['minute_bars_sha256']==report['datasets']['day']['minute_bars_sha256']
    day_quotes={(s,b.t):b for symbols in bars.values() for s,rows in symbols.items() for b in rows}
    etfs={s:{r['date']:r for r in rows} for s,rows in data['etf'].items()}
    crypto={k:{r['t']:r for r in data[k]} for k in ('spot','perp','mark','funding')}
    component_checks=[]
    for key,c in report['components'].items():
        engine=c['engine'];r=c['result'];m=r['metrics'];a=c['assumptions'];fx=a['thb_per_usd']
        initial=c['capital_thb'];balance=initial/fx;fees=slip=0.;positions=defaultdict(float)
        assert m['initial_thb']==initial and c['expected_dates']==[d['date'] for d in r['daily']]
        if engine in ('etf_barbell','spy_buy_hold'):
            for t in r['trades']:
                close(t['reference'],etfs[t['symbol']][t['date']]['adjusted_close'],1e-8)
                close(t['fill'],t['reference']*(1+a['slippage'] if t['side']=='buy' else 1-a['slippage']),1e-8)
                close(t['fee_usd'],round(t['qty']*t['fill']*a['fee'],2))
                sign=-1 if t['side']=='buy' else 1
                balance+=sign*t['qty']*t['fill']-t['fee_usd'];positions[t['symbol']]-=sign*t['qty']
                fees+=t['fee_usd'];slip+=t['qty']*abs(t['fill']-t['reference'])
            assert all(abs(q)<1e-8 for q in positions.values())
            assert all(v['decision_date']<v['fill_date'] for v in r['selection'])
        elif engine=='yield_core':
            trades=r['trades'];assert len(trades)==4
            start,end=trades[0]['time'],trades[-1]['time'];short_entry=None
            for t in trades:
                stamp=int(datetime.fromisoformat(t['time']).timestamp());bar=crypto[t['market']][stamp-stamp%3600]
                # Guard executions use the observed hourly open; end-of-test uses close.
                if t['reason'] in ('initial_entry','funding_guard'):close(t['reference'],bar['o'],1e-8)
                close(t['fill'],t['reference']*(1+a['slippage'] if t['side']=='buy' else 1-a['slippage']),1e-8)
                close(t['fee_usd'],round(t['qty']*t['fill']*a['fee'],2))
                if t['market']=='spot':balance+=(-1 if t['side']=='buy' else 1)*t['qty']*t['fill']
                elif t['side']=='sell':short_entry=t['fill']
                else:balance+=t['qty']*(short_entry-t['fill'])
                balance-=t['fee_usd'];fees+=t['fee_usd'];slip+=t['qty']*abs(t['fill']-t['reference'])
            for f in r['funding']:
                stamp=int(datetime.fromisoformat(f['time']).timestamp())
                assert start<f['time']<end
                close(f['rate'],crypto['funding'][stamp]['rate'],1e-12)
                close(f['mark_hour_open'],crypto['mark'][stamp]['o'],1e-8)
                payment=f['qty']*f['mark_hour_open']*f['rate'];close(payment,f['payment_usd'],1e-8);balance+=payment
            close(sum(f['payment_usd'] for f in r['funding'])*fx,m['funding_thb'])
        else:
            assert engine=='day_trader'
            assumptions=DayAssumptions(**a)
            for t in r['trades']:
                entry=int(datetime.fromisoformat(t['entry_time']).timestamp());exit_=int(datetime.fromisoformat(t['exit_time']).timestamp())
                quote=day_quotes[t['symbol'],entry].o
                assert market_fill(quote,'buy',assumptions)==t['entry']
                if t['reason'] in ('target','target_gap'):exit_ref=t['target']
                elif t['reason']=='stop':exit_ref=t['stop']
                else:
                    candidates=[day_quotes[t['symbol'],stamp].o for stamp in (exit_,exit_-60) if (t['symbol'],stamp) in day_quotes]
                    exit_ref=next(q for q in candidates if market_fill(q,'sell',assumptions)==t['exit'])
                assert market_fill(exit_ref,'sell',assumptions)==t['exit']
                profit=t['qty']*(t['exit']-t['entry'])-t['entry_fee_usd']-t['exit_fee_usd']
                close(profit*fx,t['pnl_thb']);balance+=profit
                fees+=t['entry_fee_usd']+t['exit_fee_usd'];slip+=t['qty']*(t['entry']-quote+exit_ref-t['exit'])
                assert t['planned_risk_usd']<=t['risk_budget_usd']+.0001
            assert all(s['training_end']<s['month']+'-01' for s in r['selection'])
        close(balance*fx,m['final_thb']);close(fees*fx,m['fees_thb']);close(slip*fx,m['slippage_thb'])
        close(m['final_thb']-initial,m['net_pnl_thb']);close(r['daily'][-1]['equity_thb'],m['final_thb'])
        component_checks.append({'component':key,'trade_records':len(r['trades']),'ledger_cash_fees_slippage_and_prices_reconcile':True})
    scenario_checks=[]
    for name,case in report['scenarios'].items():
        r=case['result'];m=r['metrics'];initial=m['initial_thb'];allocation=case['allocation_thb'];components=[report['components'][k] for k in case['component_ids']]
        close(sum(allocation.values()),initial)
        close(sum(c['result']['metrics']['net_pnl_thb'] for c in components)-m['operating_expenses_thb'],m['net_pnl_thb'])
        close(m['final_thb']+m['withdrawal_paid_thb']-initial,m['net_pnl_thb'])
        reserve=allocation['reserve'];expense=expense_paid=paid=0.;swept=defaultdict(float);events=defaultdict(list)
        for e in r['cash_ledger']:events[e['date']].append(e)
        prices={c['engine']:{v['date']:v['equity_thb'] for v in c['result']['daily']} for c in components}
        marks={c['engine']:c['capital_thb'] for c in components}
        prev=initial;nav=peak=1.;max_dd=0.;month_paid=defaultdict(float)
        for d in r['daily']:
            day=d['date'];today_paid=0
            for engine,values in prices.items():
                if day in values:marks[engine]=values[day]
            for e in events[day]:
                kind=e['kind'];amount=e['amount_thb']
                if kind=='expense_accrual':expense+=amount
                else:
                    reserve+=amount
                    if kind=='expense_payment':expense_paid-=amount
                    elif kind=='withdrawal':paid-=amount;today_paid-=amount;month_paid[day[:7]]-=amount
                    elif kind=='profit_transfer':
                        source=next(c for c in components if c['engine']==e['component'])
                        expected=(datetime.fromisoformat(source['closed_on'])+timedelta(days=case['assumptions']['transfer_delay_days'])).date().isoformat()
                        assert day==expected
                        close(amount,max(0,source['result']['metrics']['final_thb']-source['capital_thb']))
                        swept[e['component']]+=amount
                    else:raise AssertionError(kind)
                close(reserve,e['reserve_after_thb']);assert reserve>=-.001
            for engine,value in marks.items():close(value-swept[engine],d['component_equity_thb'][engine])
            equity=reserve+sum(marks.values())-sum(swept.values())-(expense-expense_paid)
            close(equity,d['equity_thb']);close(reserve,d['reserve_thb']);close(paid,d['withdrawn_to_date_thb'])
            close(expense-expense_paid,d['expense_payable_thb'])
            nav*=(equity+today_paid)/prev;peak=max(peak,nav);max_dd=max(max_dd,100*(1-nav/peak));prev=equity
            close(nav,d['unit_nav'],1e-10);close(d['units']*nav,equity)
        close(reserve,m['reserve_final_thb']);close(paid,m['withdrawal_paid_thb'])
        close(round(max_dd,4),m['max_eod_drawdown_pct'],.00001)
        close(round(100*(nav-1),4),m['cashflow_adjusted_return_pct'],.00001)
        close(sum(v['investment_pnl_thb'] for v in r['monthly']),m['net_pnl_thb'])
        for v in r['monthly']:
            close(v['withdrawal_paid_thb'],month_paid[v['month']])
            close(v['start_equity_thb']+v['investment_pnl_thb']-v['withdrawal_paid_thb'],v['end_equity_thb'])
        scenario_checks.append({'scenario':name,'days':len(r['daily']),'months':len(r['monthly']),
                                'single_capital_and_component_profit_reconcile':True,'daily_cash_and_liabilities_rebuilt':True,
                                'independent_time_weighted_nav_and_drawdown_rebuilt':True,'monthly_cashflows_reconcile':True})
    return {'components':component_checks,'scenarios':scenario_checks,'code_and_data_fingerprints_match':True}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--report',type=Path,default=ROOT/'docs/reports/income-withdrawal-2024/report.json')
    p.add_argument('--dream-cache',type=Path,default=Path.home()/'.vibe-trading/research/dream-team-2024')
    p.add_argument('--day-cache',type=Path,default=Path.home()/'.vibe-trading/research/day-trader-2024')
    args=p.parse_args();r=json.loads(args.report.read_text())
    checks=verify(r,args.dream_cache,args.day_cache)
    print(json.dumps(checks,indent=2))


if __name__=='__main__':main()
