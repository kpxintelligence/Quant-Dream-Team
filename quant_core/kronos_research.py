"""Offline concentration comparison and causal inputs for optional Kronos inference."""
from datetime import date
import hashlib
import json
import math

from quant_core.diversified_research import Budget, ETFS, Spec, etf_plan
from quant_core.recovery_research import RecoveryAccount, RecoveryPolicy

ASSETS=tuple(s for s in ETFS if s!='SGOV')
FRACTIONS=(.5,.75,.99)
MODES=('momentum','kronos_gate','kronos_top1')
HURDLE=.002
LOOKBACK=128
HORIZON=5


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def scheduled(rows,index,first=False):
    if first:return True
    previous,current=date.fromisoformat(rows[index-1]['date']),date.fromisoformat(rows[index]['date'])
    return previous.month!=current.month or previous.isocalendar()[:2]!=current.isocalendar()[:2]


def window(data,index):
    rows=data['etf']['SPY']
    if index<LOOKBACK or index+HORIZON>len(rows):raise ValueError('Insufficient history or scheduled future dates')
    histories={}
    for symbol in ASSETS:
        past=data['etf'][symbol][index-LOOKBACK:index]
        if [r['date'] for r in past]!=[r['date'] for r in rows[index-LOOKBACK:index]]:
            raise ValueError('Input calendars differ')
        histories[symbol]=[dict(date=r['date'],open=r['o'],high=r['h'],low=r['l'],close=r['c'],volume=r['v']) for r in past]
        for r in histories[symbol]:
            if not all(math.isfinite(r[k]) for k in ('open','high','low','close','volume')) or r['volume']<0 or not 0<r['low']<=min(r['open'],r['close'])<=max(r['open'],r['close'])<=r['high']:
                raise ValueError('Invalid historical OHLCV')
    return dict(date=rows[index]['date'],asof=rows[index-1]['date'],asof_t=rows[index-1]['close_t'],
                future_dates=[r['date'] for r in rows[index:index+HORIZON]],histories=histories)


def windows(data,start='2026-01-01',end='2026-10-31'):
    rows=data['etf']['SPY'];indices=[i for i,r in enumerate(rows) if start<=r['date']<=end]
    if not indices:raise ValueError('Empty evaluation period')
    return [window(data,i) for i in indices if scheduled(rows,i,i==indices[0])]


def weights_for(mode,base,forecast):
    if mode not in MODES:raise ValueError('Unknown research strategy')
    total=sum(base.values())
    normalized={s:w/total for s,w in base.items()} if total else {}
    if mode=='momentum':return normalized
    def predicted(symbol):
        value=forecast.get('returns',{}).get(symbol)
        return value if value is not None and math.isfinite(value) else -math.inf
    if mode=='kronos_gate':
        # A rejected slice becomes cash; do not renormalize into another asset.
        return {s:w for s,w in normalized.items() if s=='SGOV' or predicted(s)>HURDLE}
    eligible=[s for s in ASSETS if predicted(s)>HURDLE]
    chosen=sorted(eligible,key=lambda s:(-predicted(s),s))
    return {chosen[0]:1.} if chosen else {}


class ExposureAccount(RecoveryAccount):
    def __init__(self,fraction,budget=None,record=False):
        if fraction not in FRACTIONS:raise ValueError('Fraction outside prespecified comparison')
        super().__init__(RecoveryPolicy(6,5),budget or Budget(),12,False,record)
        self.fraction=fraction

    def cap(self,equity):
        return max(0.,min(self.fraction*equity,equity-self.expense_reserve-50_000/self.a.fx))

    def resize(self,prices,weights,t,allow_increase):
        return super().resize(prices,{s:w*self.fraction for s,w in weights.items()},t,allow_increase)

    def result(self):
        result=super().result()
        result['config'].update(sizing='fixed_fraction',fraction=self.fraction)
        gross=[];risk=[]
        if self.record:
            for p in self.trace:
                if p['phase']=='after_open_orders':
                    g=sum(v['q']*p['prices'][k]*self.a.fx for k,v in p['positions'].items())
                    x=sum(v['q']*p['prices'][k]*self.a.fx for k,v in p['positions'].items() if k!='etf:SGOV')
                    gross.append(g/p['equity']*100);risk.append(x/p['equity']*100)
            result['metrics'].update(max_posttrade_exposure_pct=max(gross),mean_posttrade_exposure_pct=sum(gross)/len(gross),
                                     mean_risky_exposure_pct=sum(risk)/len(risk))
        return result


def simulate(data,forecasts,mode,fraction,budget=None,record=False,start='2026-01-01',end='2026-10-31'):
    rows=data['etf']['SPY'];indices=[i for i,r in enumerate(rows) if start<=r['date']<=end]
    if not indices or indices[0]<253:raise ValueError('Missing momentum history or evaluation period')
    account=ExposureAccount(fraction,budget,record);base={};forecast={};weights={};plans=[]
    for n,i in enumerate(indices):
        r=rows[i];t=r['open_t'];is_scheduled=scheduled(rows,i,n==0)
        op={'etf:'+s:data['etf'][s][i]['o'] for s in ETFS}
        cl={'etf:'+s:data['etf'][s][i]['c'] for s in ETFS}
        low={'etf:'+s:data['etf'][s][i]['l'] for s in ETFS}
        monthly=n==0 or r['date'][:7]!=rows[i-1]['date'][:7]
        if monthly:base=etf_plan(data,i,Spec('etf',252,1))
        if is_scheduled:
            if mode!='momentum':
                forecast=forecasts.get(r['date'])
                if not forecast or forecast['asof_t']>=t or forecast['asof']!=rows[i-1]['date']:
                    raise ValueError('Missing or non-causal forecast')
            weights=weights_for(mode,base,forecast)
            if record:plans.append(dict(t=t,date=r['date'],weights=weights,forecast_date=forecast.get('date')))
        account.mark(t,op,'open')
        forced=account.liquidate_pending(op,t,n)
        resumed=account.resume(n,t) if not forced else False
        if not forced:account.resize(op,weights,t,is_scheduled or resumed)
        account.mark(t,op,'after_open_orders')
        if account.positions:account.invested_sessions+=1
        account.mark(r['close_t']-1,cl,'close_before_settlement',low)
        if n==len(indices)-1 or rows[i+1]['date'][:7]!=r['date'][:7]:
            account.close(cl,r['close_t'],'monthly_realization');account.month_end(r['close_t'],cl)
        account.mark(r['close_t'],cl,'close_after_settlement')
        account.previous_close=account.value(cl)
    result=account.result();result['config'].update(mode=mode,start=start,end=end,hurdle=HURDLE)
    result['plans']=plans
    return result
