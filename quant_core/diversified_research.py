"""Offline, separately funded carry, relative-value and multi-asset experiments."""
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
import statistics

STEP = 14400
CRYPTO = ('BTCUSDT', 'ETHUSDT')
ETFS = ('SPY', 'QQQ', 'GLD', 'TLT', 'DBC', 'SGOV')


@dataclass(frozen=True)
class Spec:
    family: str
    window: int
    trigger: float

    @property
    def id(self):
        return f'{self.family}-{self.window}-{self.trigger:g}'


@dataclass(frozen=True)
class Budget:
    capital: float = 10_000_000
    fx: float = 35
    fee: float = .0005
    slip: float = .0005
    loss_budget_thb: float | None = None

    def __post_init__(self):
        if not all(math.isfinite(v) for v in (self.capital, self.fx, self.fee, self.slip)) or self.capital <= 0 or self.fx <= 0 or not 0 <= self.fee < .1 or not 0 <= self.slip < .1:
            raise ValueError('Invalid research budget')
        if self.loss_budget_thb is not None and (not math.isfinite(self.loss_budget_thb) or not 0 < self.loss_budget_thb <= min(self.capital,1_000_000)):
            raise ValueError('Invalid absolute sleeve loss budget')

    @property
    def initial(self):
        return self.capital / self.fx

    @property
    def opex(self):
        return 5000 * (self.capital / 10_000_000) / self.fx

    @property
    def loss_limit(self):
        return (self.loss_budget_thb if self.loss_budget_thb is not None else self.capital*.1)/self.fx


def grid():
    return ([Spec('carry', w, t) for w in (21, 63) for t in (.00005, .0001, .00015)]
            + [Spec('pair', w, t) for w in (60, 180, 360) for t in (1.5, 2.)]
            + [Spec('etf', w, n) for w in (63, 126, 252) for n in (1, 2)])


def weights():
    return [(c/4, p/4, e/4, (4-c-p-e)/4) for c in range(5) for p in range(5-c) for e in range(5-c-p)]


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat()


def load_bundle(cache):
    meta = json.loads((cache/'manifest.json').read_text())
    raw = (cache/'prices.json.gz').read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta['data_sha256']:
        raise ValueError('Dataset fingerprint mismatch')
    data = json.loads(gzip.decompress(raw))
    expected = list(range(1609459200, 1790812800, STEP))
    for s in CRYPTO:
        for kind in ('spot', 'trade', 'mark'):
            if [r['t'] for r in data['crypto'][s][kind]] != expected:
                raise ValueError('Incomplete or duplicate crypto bars')
        if [r['t'] for r in data['crypto'][s]['funding']] != expected[::2]:
            raise ValueError('Incomplete funding events')
    dates = [r['date'] for r in data['etf']['SPY']]
    for s in ETFS:
        if [r['date'] for r in data['etf'][s]] != dates:
            raise ValueError('ETF calendars do not match')
    return data, meta


def corr(x, y):
    mx, my = statistics.mean(x), statistics.mean(y)
    a = sum((v-mx)**2 for v in x); b = sum((v-my)**2 for v in y)
    return sum((u-mx)*(v-my) for u, v in zip(x, y))/math.sqrt(a*b) if a*b else 0.


def prepare_crypto(data, spec):
    d = data['crypto']; times = [r['t'] for r in d[CRYPTO[0]]['trade']]
    if spec.family == 'carry':
        events = {s: {r['t']:r for r in d[s]['funding']} for s in CRYPTO}
        history = {s:[] for s in CRYPTO}; streak = {s:0 for s in CRYPTO}; output=[]
        for i, t in enumerate(times):
            current = {}
            for s in CRYPTO:
                if t in events[s]:
                    rate=events[s][t]['rate']; history[s].append(rate)
                    streak[s]=streak[s]+1 if rate<0 else 0
                h=history[s][-spec.window:]
                current[s] = dict(rate=statistics.mean(h) if len(h)==spec.window else None,
                                  streak=streak[s], basis=d[s]['trade'][i]['c']/d[s]['spot'][i]['c']-1)
            output.append(current)
        return output
    ratios=[math.log(e['c']/b['c']) for e,b in zip(d['ETHUSDT']['trade'],d['BTCUSDT']['trade'])]
    returns={s:[0.]+[math.log(b['c']/a['c']) for a,b in zip(d[s]['trade'],d[s]['trade'][1:])] for s in CRYPTO}
    out=[]
    for i,r in enumerate(ratios):
        old=ratios[max(0,i-spec.window):i]
        sd=statistics.pstdev(old) if len(old)>=2 else 0.
        ready=len(old)==spec.window and sd>0
        out.append(dict(z=(r-statistics.mean(old))/sd if ready else None,
                        corr=corr(returns[CRYPTO[0]][i-spec.window+1:i+1],returns[CRYPTO[1]][i-spec.window+1:i+1]) if ready else 0.))
    return out


def etf_plan(data, index, spec):
    """Plan at next open using closes ending index-1 only; cash SGOV is defensive."""
    if index < max(201, spec.window+1):
        return {'SGOV': .9}
    e=data['etf']; j=index-1
    score={s:e[s][j]['c']/e[s][j-spec.window]['c']-1 for s in ETFS}
    available=[s for s in ETFS if s!='SGOV' and score[s]>max(0,score['SGOV']) and e[s][j]['c']>statistics.mean(r['c'] for r in e[s][j-199:j+1])]
    chosen=sorted(available,key=lambda s:(-score[s],s))[:int(spec.trigger)]
    w={s:.9/int(spec.trigger) for s in chosen}
    w['SGOV']=.9-sum(w.values())
    if chosen:
        basket=[]
        for k in range(j-19,j+1):
            basket.append(sum(w[s]*(e[s][k]['c']/e[s][k-1]['c']-1) for s in chosen))
        vol=statistics.pstdev(basket)*math.sqrt(252)
        scale=min(1.,.15/vol) if vol else 1.
        for s in chosen:
            w[s]*=scale
        w['SGOV']=.9-sum(w[s] for s in chosen)
    return {s:v for s,v in w.items() if v>0}


class Account:
    def __init__(self, budget, record=False):
        self.a=budget; self.cash=budget.initial; self.positions={}; self.realized=0.
        self.fees=self.slippage=self.funding=self.expenses=0.
        self.record=record; self.events=[]; self.trace=[]; self.monthly=[]
        self.peak=budget.initial; self.dd=self.dd_pct=self.adverse=self.adverse_pct=0.
        self.halted=False; self.halt_at=None; self.pending=None
        self.day=None; self.day_start=budget.initial; self.day_halt=False
        self.month_start=budget.initial; self.realized_start=0.

    def value(self, prices):
        value=self.cash
        for k,p in self.positions.items():
            value += p['q']*prices[k] if k.startswith(('spot:', 'etf:')) else p['q']*(prices[k]-p['entry'])
        return value

    def trade(self, key, delta, ref, t, reason):
        if abs(delta)<1e-10:return
        fill=ref*(1+self.a.slip if delta>0 else 1-self.a.slip)
        fee=round(abs(delta)*fill*self.a.fee,2)
        old=self.positions.get(key,dict(q=0.,entry=fill)); q=old['q']; entry=old['entry']
        if q*delta<0 and abs(delta)>abs(q)+1e-7:
            raise ValueError('Close before reversing a position')
        closed=min(abs(q),abs(delta)) if q*delta<0 else 0.
        gain=closed*(1 if q>0 else -1)*(fill-entry)
        if key.startswith(('spot:', 'etf:')):
            if q+delta < -1e-7:raise ValueError('Spot borrowing is not modeled')
            self.cash -= delta*fill+fee
        else:self.cash += gain-fee
        self.realized += gain-fee; self.fees+=fee; self.slippage+=abs(delta)*abs(fill-ref)
        new=q+delta
        if abs(new)<1e-7:self.positions.pop(key,None)
        else:
            if q*delta>=0:entry=(abs(q)*entry+abs(delta)*fill)/abs(new)
            self.positions[key]=dict(q=new,entry=entry)
        if self.record:self.events.append(dict(kind='trade',t=t,key=key,delta=delta,reference=ref,fill=fill,fee=fee,realized_before_fee=gain,reason=reason))

    def settle(self,key,rate,mark,t):
        if key not in self.positions:return
        amount=-self.positions[key]['q']*mark*rate
        self.cash+=amount;self.realized+=amount;self.funding+=amount
        if self.record:self.events.append(dict(kind='funding',t=t,key=key,rate=rate,mark=mark,amount=amount))

    def close(self, prices,t,reason):
        for k,p in list(self.positions.items()):self.trade(k,-p['q'],prices[k],t,reason)

    def soft(self,equity):
        return self.peak-equity>=self.a.loss_limit*.5

    def observe(self,t,prices,worst=None):
        eq=self.value(prices)
        if eq<=0:raise ValueError('Insolvent path needs a liquidation model')
        prior_peak=self.peak
        self.peak=max(self.peak,eq)
        loss=max(0,self.peak-eq);self.dd=max(self.dd,loss);self.dd_pct=max(self.dd_pct,100*loss/self.peak)
        stress=eq if worst is None else self.value(worst)-sum(abs(p['q'])*worst[k]*(self.a.fee+self.a.slip) for k,p in self.positions.items())
        gap=max(loss,prior_peak-stress,0);self.adverse=max(self.adverse,gap)
        self.adverse_pct=max(self.adverse_pct,100*loss/self.peak,100*max(0,prior_peak-stress)/prior_peak)
        if gap>=self.a.loss_limit:
            self.halted=True;self.halt_at=self.halt_at or t;self.pending='hard_halt'
        if self.day_start-eq>=min(.02*self.day_start,.02*self.a.initial):
            self.day_halt=True;self.pending=self.pending or 'daily_halt'
        # Trace is needed to combine asynchronous, separately funded sleeves.
        point=dict(t=t,equity=eq*self.a.fx,realized=self.realized*self.a.fx)
        if self.record:point.update(cash=self.cash,positions={k:dict(p) for k,p in self.positions.items()})
        self.trace.append(point)
        return eq

    def new_day(self,t,prices):
        day=iso(t)[:10]
        if day!=self.day:
            self.day=day;self.day_start=self.value(prices);self.day_halt=False

    def month_end(self,t,prices):
        self.cash-=self.a.opex;self.realized-=self.a.opex;self.expenses+=self.a.opex
        if self.record:self.events.append(dict(kind='expense',t=t,amount=self.a.opex))
        eq=self.value(prices)
        self.monthly.append(dict(month=iso(t)[:7],pnl=(eq-self.month_start)*self.a.fx,
                                 realized=(self.realized-self.realized_start)*self.a.fx))
        self.month_start=eq;self.realized_start=self.realized

    def result(self):
        end=self.trace[-1]['equity'];a=self.a
        risk=self.adverse<=a.loss_limit
        hits=sum(m['pnl']>=250000 and m['realized']>=250000 for m in self.monthly)
        return dict(metrics=dict(initial=a.capital,final=end,pnl=end-a.capital,average_monthly=(end-a.capital)/len(self.monthly),
                                 hits=hits,months=len(self.monthly),close_dd=self.dd*a.fx,close_dd_pct=self.dd_pct,
                                 adverse_dd=self.adverse*a.fx,adverse_dd_pct=self.adverse_pct,risk_pass=risk,
                                 hard_halt=self.halted,halt_at=self.halt_at,target_pass=risk and hits==len(self.monthly),
                                 fees=self.fees*a.fx,slippage=self.slippage*a.fx,funding=self.funding*a.fx,opex=self.expenses*a.fx),
                    monthly=self.monthly,trace=self.trace,events=self.events)


def crypto_sim(data,spec,year,budget=None,features=None,record=False):
    a=budget or Budget();acc=Account(a,record);d=data['crypto']; features=features or prepare_crypto(data,spec)
    ts=[r['t'] for r in d[CRYPTO[0]]['trade']];idx=[i for i,t in enumerate(ts) if iso(t).startswith(str(year))]
    if not idx or idx[0]==0:raise ValueError('Missing year/warmup')
    funding={s:{r['t']:r for r in d[s]['funding']} for s in CRYPTO}
    carry_s=None;cooldown=0;pair_sign=0;entered=0;entry_equity=0.;entry_realized=0.
    for i in idx:
        t=ts[i];last=i==idx[-1]
        trade={f'{market}:{s}':d[s]['spot' if market=='spot' else 'trade'][i] for market in ('spot','perp') for s in CRYPTO}
        marks={**{f'spot:{s}':d[s]['spot'][i] for s in CRYPTO},**{f'perp:{s}':d[s]['mark'][i] for s in CRYPTO}}
        op={k:r['o'] for k,r in trade.items()};mo={k:r['o'] for k,r in marks.items()};cl={k:r['c'] for k,r in marks.items()}
        acc.new_day(t,mo)
        for s in CRYPTO:
            if t in funding[s]:acc.settle('perp:'+s,funding[s][t]['rate'],mo['perp:'+s],t)
        exited=False
        if acc.pending:
            acc.close(op,t,acc.pending);acc.pending=None;exited=True
            if carry_s:cooldown=t+3*86400
            carry_s=None;pair_sign=0
        acc.observe(t,mo)
        if acc.halted and acc.positions:
            acc.close(op,t,'hard_halt_open');carry_s=None;pair_sign=0;exited=True
        signal=features[i-1]
        if spec.family=='carry' and carry_s:
            f=signal[carry_s]
            if f['streak']>=3 or f['rate'] is not None and f['rate']<=0:
                acc.close(op,t,'funding_guard');carry_s=None;cooldown=t+3*86400;exited=True
        if spec.family=='pair' and pair_sign:
            z=signal['z'];net=acc.value(mo)-entry_equity
            if z is None or abs(z)<=.25 or z*pair_sign<=0 or abs(z)>=3.5 or i-entered>=spec.window//2 or net<=-.01*entry_equity:
                acc.close(op,t,'spread_exit');pair_sign=0;exited=True
        # Reduce both legs in proportion, never release hedge collateral to another sleeve.
        if acc.positions:
            eq=acc.value(mo);gross=sum(abs(p['q'])*mo[k] for k,p in acc.positions.items())
            if gross>.9*eq:
                factor=.89*eq/gross
                for k,p in list(acc.positions.items()):
                    target=math.floor(abs(p['q'])*factor*1000)/1000*(1 if p['q']>0 else -1)
                    acc.trade(k,target-p['q'],op[k],t,'gross_cap')
        if not acc.positions and not exited and not acc.halted and not acc.day_halt:
            eq=acc.value(mo);scale=.5 if acc.soft(eq) else 1.
            if spec.family=='carry' and t>=cooldown:
                options=[s for s in CRYPTO if signal[s]['rate'] is not None and signal[s]['rate']>=spec.trigger and signal[s]['rate']*90>1.25*4*(a.fee+a.slip) and signal[s]['basis']>=0]
                if options:
                    s=max(options,key=lambda s:(signal[s]['rate'],s))
                    q=math.floor(min(.9*scale*eq/((op['spot:'+s]+op['perp:'+s])*(1+4*(a.fee+a.slip))),
                                     d[s]['spot'][i-1]['v']*.01,d[s]['trade'][i-1]['v']*.01)*1000)/1000
                    if q>0:
                        acc.trade('spot:'+s,q,op['spot:'+s],t,'carry_entry');acc.trade('perp:'+s,-q,op['perp:'+s],t,'carry_entry');carry_s=s
            elif spec.family=='pair':
                z=signal['z']
                if z is not None and spec.trigger<=abs(z)<3.5 and signal['corr']>=.5:
                    quantities={s:math.floor(min(.25*scale*eq/(op['perp:'+s]*(1+4*(a.fee+a.slip))),d[s]['trade'][i-1]['v']*.01)*1000)/1000 for s in CRYPTO}
                    if all(q>0 for q in quantities.values()):
                        pair_sign=1 if z>0 else -1;entered=i;entry_equity=eq;entry_realized=acc.realized
                        for s in CRYPTO:
                            sign=pair_sign if s=='BTCUSDT' else -pair_sign
                            acc.trade('perp:'+s,sign*quantities[s],op['perp:'+s],t,'pair_entry')
        worst={k:r['l'] if acc.positions.get(k,{}).get('q',0)>=0 else r['h'] for k,r in marks.items()}
        if carry_s and 'perp:'+carry_s in acc.positions:
            p=acc.positions['perp:'+carry_s];margin=acc.cash+p['q']*(marks['perp:'+carry_s]['h']-p['entry'])
            if margin<=.1*abs(p['q'])*marks['perp:'+carry_s]['h']:acc.pending='margin_guard'
        # Observe intra-bar envelope before end-of-period liquidations.
        acc.observe(t+STEP-2,cl,worst)
        if last or iso(t+STEP)[:7]!=iso(t)[:7]:
            acc.close({k:r['c'] for k,r in trade.items()},t+STEP-1,'period_end' if last else 'monthly_realization')
            carry_s=None;pair_sign=0
            acc.month_end(t+STEP-1,cl)
        acc.observe(t+STEP-1,cl)
    return acc.result()


def etf_sim(data,spec,year,budget=None,record=False):
    a=budget or Budget();acc=Account(a,record);e=data['etf'];rows=e['SPY'];idx=[i for i,r in enumerate(rows) if r['date'].startswith(str(year))]
    for i in idx:
        r=rows[i];t=r['open_t'];last=i==idx[-1]
        op={'etf:'+s:e[s][i]['o'] for s in ETFS};cl={'etf:'+s:e[s][i]['c'] for s in ETFS};worst={'etf:'+s:e[s][i]['l'] for s in ETFS}
        acc.new_day(t,op);forced=bool(acc.pending)
        if forced:acc.close(op,t,acc.pending);acc.pending=None
        acc.observe(t,op)
        if acc.halted and acc.positions:acc.close(op,t,'hard_halt_open')
        monthly=i==idx[0] or r['date'][:7]!=rows[i-1]['date'][:7]
        if monthly and not forced and not acc.halted and not acc.day_halt:
            eq=acc.value(op);w=etf_plan(data,i,spec)
            if acc.soft(eq):
                for s in list(w):
                    if s!='SGOV':w[s]*=.5
                w['SGOV']=.9-sum(v for s,v in w.items() if s!='SGOV')
            desired={'etf:'+s:math.floor(eq*w.get(s,0)/op['etf:'+s]/(1+2*(a.fee+a.slip))*1e8)/1e8 for s in ETFS}
            deltas={k:q-acc.positions.get(k,{}).get('q',0) for k,q in desired.items()}
            for buying in (False,True):
                for k,delta in deltas.items():
                    if (delta>0)!=buying or abs(delta)<1e-8:continue
                    if buying:delta=min(delta,math.floor(max(0,acc.cash)/(op[k]*(1+a.slip)*(1+a.fee))*1e8)/1e8)
                    acc.trade(k,delta,op[k],t,'monthly_rotation')
        acc.observe(r['close_t']-1,cl,worst)
        if last or rows[i+1]['date'][:7]!=r['date'][:7]:
            acc.close(cl,r['close_t'],'period_end' if last else 'monthly_realization')
            acc.month_end(r['close_t'],cl)
        acc.observe(r['close_t'],cl)
    return acc.result()


def cash_sim(data,year,budget=None,record=False):
    a=budget or Budget();acc=Account(a,record)
    rows=[r for r in data['crypto'][CRYPTO[0]]['trade'] if iso(r['t']).startswith(str(year))]
    for i,r in enumerate(rows):
        t=r['t'];end=t+STEP-1
        if i==len(rows)-1 or iso(t+STEP)[:7]!=iso(t)[:7]:acc.month_end(end,{})
        acc.observe(end,{})
    return acc.result()


def combine(parts,capital=10_000_000):
    """No resizing/borrowing: parts must already be rerun at their actual budgets."""
    if abs(sum(p['metrics']['initial'] for p in parts)-capital)>.001:raise ValueError('Capital counted twice or missing')
    current={i:p['metrics']['initial'] for i,p in enumerate(parts)}
    events=defaultdict(list)
    for i,p in enumerate(parts):
        for r in p['trace']:events[r['t']].append((i,r['equity']))
    peak=capital;dd=dd_pct=0.;trace=[]
    for t,updates in sorted(events.items()):
        for i,equity in updates:current[i]=equity
        eq=sum(current.values());peak=max(peak,eq);dd=max(dd,peak-eq);dd_pct=max(dd_pct,100*(peak-eq)/peak)
        trace.append(dict(t=t,equity=eq))
    months=sorted({m['month'] for p in parts for m in p['monthly']});monthly=[]
    for month in months:
        matches=[m for p in parts for m in p['monthly'] if m['month']==month]
        if len(matches)!=len(parts):raise ValueError('Sleeve months differ')
        monthly.append(dict(month=month,pnl=sum(m['pnl'] for m in matches),realized=sum(m['realized'] for m in matches)))
    adverse=sum(p['metrics']['adverse_dd'] for p in parts)
    halted=any(p['metrics']['hard_halt'] for p in parts)
    # Sum of individual maximum declines bounds portfolio peak-to-trough decline.
    # Dividing by initial capital is conservative because aggregate peak >= initial.
    risk=adverse<=capital*.1 and dd_pct<=10
    pnl=sum(p['metrics']['pnl'] for p in parts);hits=sum(m['pnl']>=250000 and m['realized']>=250000 for m in monthly)
    metrics=dict(initial=capital,final=capital+pnl,pnl=pnl,average_monthly=pnl/len(monthly),hits=hits,months=len(monthly),
                 close_dd=dd,close_dd_pct=dd_pct,adverse_dd=adverse,adverse_dd_pct=100*adverse/capital,
                 hard_halt=halted,risk_pass=risk,target_pass=risk and hits==len(monthly),
                 fees=sum(p['metrics']['fees'] for p in parts),slippage=sum(p['metrics']['slippage'] for p in parts),
                 funding=sum(p['metrics']['funding'] for p in parts),opex=sum(p['metrics']['opex'] for p in parts))
    return dict(metrics=metrics,monthly=monthly,trace=trace)


def choose(trials,require_risk=True):
    for r in trials:
        if set(r['years'])!={'2022','2023','2024','2025'}:raise ValueError('Selection must use development years only')
    def key(r):
        m=list(r['years'].values())
        return (-sum(v['hits'] for v in m),-min(v['pnl'] for v in m),-sum(v['pnl'] for v in m),r['id'])
    eligible=[r for r in sorted(trials,key=key) if (not require_risk or all(v['risk_pass'] for v in r['years'].values())) and sum(v['pnl'] for v in r['years'].values())>0]
    return eligible[0]['id'] if eligible else 'CASH'
