"""Long-only ETF rules; historical prices only, no model or broker calls."""
from dataclasses import asdict, dataclass
import math
import statistics

from quant_core.diversified_research import Budget, ETFS
from quant_core.kronos_research import ExposureAccount, FRACTIONS

SECTORS = ('XLB','XLC','XLE','XLF','XLI','XLK','XLP','XLRE','XLU','XLV','XLY')
EXTRA = SECTORS + ('IWM','JEPI')
UNIVERSE = ETFS + EXTRA
MULTI = ('SPY','QQQ','IWM','GLD','TLT','DBC')
BALANCED = {'SPY':.4,'QQQ':.2,'GLD':.2,'TLT':.2}


@dataclass(frozen=True)
class Strategy:
    family: str
    window: int = 0
    count: int = 0

    def __post_init__(self):
        allowed = [('spy',0,0),('jepi',0,0),('balanced',0,0),('multi',126,2)]
        allowed += [('sector',w,n) for w in (63,126) for n in (1,3)]
        if (self.family,self.window,self.count) not in allowed:
            raise ValueError('Strategy outside the prespecified comparison')

    @property
    def id(self):
        return f'{self.family}-{self.window}-{self.count}' if self.window else self.family


def strategies():
    return [Strategy('spy'),Strategy('jepi'),Strategy('balanced'),Strategy('multi',126,2)] + [
        Strategy('sector',w,n) for w in (63,126) for n in (1,3)]


def above_trend(data,symbol,index):
    history = data['etf'][symbol][:index]
    if len(history)<201:raise ValueError('Missing completed trend history')
    return history[-1]['c'] > statistics.mean(r['c'] for r in history[-200:])


def monthly_weights(data,index,strategy):
    if strategy.family in ('spy','jepi'):return {strategy.family.upper():1.}
    if strategy.family=='balanced':
        weights = {s:w for s,w in BALANCED.items() if above_trend(data,s,index)}
    else:
        symbols = SECTORS if strategy.family=='sector' else MULTI
        def momentum(s):
            rows = data['etf'][s]
            return rows[index-1]['c']/rows[index-1-strategy.window]['c']-1
        hurdle = max(0.,momentum('SGOV'))
        scores = {s:momentum(s) for s in symbols}
        eligible = [s for s in symbols if scores[s]>hurdle and above_trend(data,s,index)]
        chosen = sorted(eligible,key=lambda s:(-scores[s],s))[:strategy.count]
        weights = {s:1/strategy.count for s in chosen}
    # Covariance is represented by the observed returns of the proposed basket.
    returns = [sum(w*(data['etf'][s][i]['c']/data['etf'][s][i-1]['c']-1)
                   for s,w in weights.items()) for i in range(index-20,index)]
    vol = statistics.pstdev(returns)*math.sqrt(252)
    scale = min(1.,.15/vol) if vol else 1.
    weights = {s:w*scale for s,w in weights.items()}
    cash = max(0.,1-sum(weights.values()))
    if cash>1e-12:weights['SGOV']=cash
    return weights


def signal(data,index,strategy,previous,monthly):
    if monthly:return monthly_weights(data,index,strategy),'monthly'
    if strategy.family in ('spy','jepi'):return dict(previous),'carry'
    weights = dict(previous)
    exited = [s for s in weights if s!='SGOV' and not above_trend(data,s,index)]
    for s in exited:weights['SGOV']=weights.get('SGOV',0.)+weights.pop(s)
    return weights,('trend_exit' if exited else 'carry')


def simulate(data,strategy,fraction,start,end,months,budget=None):
    rows = data['etf']['SPY']
    indices = [i for i,r in enumerate(rows) if start<=r['date']<=end]
    if not indices or indices[0]<201:raise ValueError('Missing history or evaluation period')
    account = ExposureAccount(fraction,budget or Budget(),True)
    account.planned_months = months
    weights = {};plans=[]
    for n,i in enumerate(indices):
        row = rows[i]
        monthly = n==0 or row['date'][:7]!=rows[i-1]['date'][:7]
        weights,reason = signal(data,i,strategy,weights,monthly)
        plans.append(dict(date=row['date'],t=row['open_t'],asof=rows[i-1]['date'],
                          asof_t=rows[i-1]['close_t'],weights=dict(weights),reason=reason))
        prices = {field:{'etf:'+s:data['etf'][s][i][field] for s in UNIVERSE} for field in ('o','c','l')}
        account.mark(row['open_t'],prices['o'],'open')
        forced = account.liquidate_pending(prices['o'],row['open_t'],n)
        resumed = account.resume(n,row['open_t']) if not forced else False
        if not forced:
            account.resize(prices['o'],weights,row['open_t'],monthly or resumed or reason=='trend_exit')
        account.mark(row['open_t'],prices['o'],'after_open_orders')
        if account.positions:account.invested_sessions+=1
        account.mark(row['close_t']-1,prices['c'],'close_before_settlement',prices['l'])
        if n==len(indices)-1 or rows[i+1]['date'][:7]!=row['date'][:7]:
            account.close(prices['c'],row['close_t'],'monthly_realization')
            account.month_end(row['close_t'],prices['c'])
        account.mark(row['close_t'],prices['c'],'close_after_settlement')
        account.previous_close=account.value(prices['c'])
    result=account.result()
    if len(result['monthly'])!=months:raise ValueError('Incomplete evaluation months')
    result['config'].update(strategy=asdict(strategy),start=start,end=end,universe=list(UNIVERSE))
    result['plans']=plans
    return result


def choose(cases):
    """Select exclusively from the continuous 2022–2025 account at both costs."""
    expected=[f'{y}-{m:02}' for y in range(2022,2026) for m in range(1,13)]
    for pair in cases.values():
        if set(pair)!= {'base','double_cost'}:raise ValueError('Both cost levels are required')
        for case in pair.values():
            if [m['month'] for m in case['monthly']]!=expected:
                raise ValueError('Selection must use only 2022–2025')
    def rank(key):
        ms=[c['metrics'] for c in cases[key].values()]
        return (-min(m['hits'] for m in ms),-min(m['pnl'] for m in ms),key)
    ranked=sorted(cases,key=rank)
    eligible=[k for k in ranked if all(c['metrics']['risk_pass'] and c['metrics']['pnl']>0 for c in cases[k].values())]
    return dict(selected=eligible[0] if eligible else 'CASH',diagnostic=ranked[0],eligible=eligible,
                ranking=ranked,criterion='Both costs: risk pass, positive P&L; then worst-cost hits, P&L, ID')
