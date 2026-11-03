"""Bounded hypotheses for the Vibe/Kronos offline research experiment."""
from dataclasses import asdict, dataclass
import math

from quant_core.diversified_research import Budget, ETFS
from quant_core.kronos_research import ASSETS, ExposureAccount, scheduled


@dataclass(frozen=True)
class Proposal:
    min_forecast_return: float
    min_hold_sessions: int
    trend_filter: str
    switch_margin: float

    def __post_init__(self):
        if type(self.min_forecast_return) not in (int,float) or self.min_forecast_return not in (.002,.005,.01,.02):
            raise ValueError('Return threshold outside the declared menu')
        if type(self.min_hold_sessions) is not int or self.min_hold_sessions not in (5,10,20):
            raise ValueError('Holding interval outside the declared menu')
        if self.trend_filter not in ('none','sma60','sma60_and_mom20'):
            raise ValueError('Unknown trend rule')
        if type(self.switch_margin) not in (int,float) or self.switch_margin not in (0,.005,.01):
            raise ValueError('Switch margin outside the declared menu')


def eligible(data,index,forecast,policy):
    values={}
    for symbol in ASSETS:
        value=forecast.get('returns',{}).get(symbol)
        if value is None or not math.isfinite(value) or value<=policy.min_forecast_return:continue
        past=data['etf'][symbol][:index]
        if len(past)<60:raise ValueError('Insufficient trend history')
        if policy.trend_filter!='none' and past[-1]['c']<=sum(r['c'] for r in past[-60:])/60:continue
        if policy.trend_filter=='sma60_and_mom20' and past[-1]['c']<=past[-21]['c']:continue
        values[symbol]=value
    return values


def decide(data,index,forecast,policy,current,held_since):
    """Only completed prices. Holding limits switches, never a loss/risk exit."""
    options=eligible(data,index,forecast,policy)
    ordered=sorted(options,key=lambda s:(-options[s],s))
    top=ordered[0] if ordered else None
    if current in options and top!=current:
        if index-held_since<policy.min_hold_sessions or options[top]-options[current]<=policy.switch_margin:
            return current,held_since
    return top,(index if top!=current else held_since)


def simulate_proposal(data,forecasts,policy,budget=None):
    rows=data['etf']['SPY']
    indices=[i for i,r in enumerate(rows) if '2026-01-01'<=r['date']<='2026-10-30']
    if not indices or indices[0]<253:raise ValueError('Missing evaluation history')
    account=ExposureAccount(.5,budget or Budget(),True)
    current=None;held_since=indices[0];weights={};plans=[]
    for n,i in enumerate(indices):
        row=rows[i];t=row['open_t'];update=scheduled(rows,i,n==0)
        op={'etf:'+s:data['etf'][s][i]['o'] for s in ETFS}
        cl={'etf:'+s:data['etf'][s][i]['c'] for s in ETFS}
        low={'etf:'+s:data['etf'][s][i]['l'] for s in ETFS}
        if update:
            forecast=forecasts.get(row['date'])
            if not forecast or forecast['asof_t']>=t or forecast['asof']!=rows[i-1]['date']:
                raise ValueError('Missing or non-causal forecast')
            current,held_since=decide(data,i,forecast,policy,current,held_since)
            weights={current:1.} if current else {}
            plans.append(dict(t=t,date=row['date'],weights=weights,held_since=held_since,
                              forecast_date=forecast['date']))
        account.mark(t,op,'open')
        forced=account.liquidate_pending(op,t,n)
        resumed=account.resume(n,t) if not forced else False
        if not forced:account.resize(op,weights,t,update or resumed)
        account.mark(t,op,'after_open_orders')
        if account.positions:account.invested_sessions+=1
        account.mark(row['close_t']-1,cl,'close_before_settlement',low)
        if n==len(indices)-1 or rows[i+1]['date'][:7]!=row['date'][:7]:
            account.close(cl,row['close_t'],'monthly_realization');account.month_end(row['close_t'],cl)
        account.mark(row['close_t'],cl,'close_after_settlement')
        account.previous_close=account.value(cl)
    result=account.result()
    result['config'].update(mode='vibe_proposal',proposal=asdict(policy),start='2026-01-01',end='2026-10-30')
    result['plans']=plans
    return result
