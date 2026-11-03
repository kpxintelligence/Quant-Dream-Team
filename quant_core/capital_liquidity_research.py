"""Second, disclosed capital experiment: cap holdings using past liquidity.

The first grid's development accounts could not pass both risk and liquidity.
This execution change leaves signals and the THB1m risk limit unchanged. It
keeps uninvestable money in cash instead of assuming a full fill in thin ETFs.
"""
import math

from quant_core.capital_research import CapitalAccount, plans
from quant_core.etf_research import UNIVERSE

HOLDING_ADV_FRACTION = .009  # 90% buffer inside the 1% order participation screen.


class LiquidityAccount(CapitalAccount):
    def resize(self, prices, weights, t, allow_increase, adv):
        if self.state not in ('ACTIVE', 'RECOVERY'): return False
        eq = self.value(prices)
        gross = sum(p['q']*prices[k] for k, p in self.positions.items())
        risky = sum(p['q']*prices[k] for k, p in self.positions.items() if k != 'etf:SGOV')
        caps = {'etf:'+s: HOLDING_ADV_FRACTION*v/prices['etf:'+s] for s, v in adv.items()}
        if (not allow_increase and gross <= self.cap(eq)+1e-7 and risky <= self.risky_cap(eq)+1e-7
                and all(p['q'] <= caps[k]+1e-8 for k, p in self.positions.items())):
            return False
        target = {s: w*self.candidate.fraction for s, w in weights.items() if s != 'SGOV'}
        if self.candidate.rule != 'cash': target['SGOV'] = max(0., .99-sum(target.values()))
        base = ({'etf:'+s: eq*w/prices['etf:'+s] for s, w in target.items()} if allow_increase
                else {k: p['q'] for k, p in self.positions.items()})
        base = {k: min(q, caps[k]) for k, q in base.items()}

        def proposal(scale):
            desired = {k: math.floor(q*scale*1e8)/1e8 for k, q in base.items()}
            cost = self.projected_cost(desired, prices)
            value = sum(q*prices[k] for k, q in desired.items())
            risk = sum(q*prices[k] for k, q in desired.items() if k != 'etf:SGOV')
            return desired, cost, value, risk

        lo, hi = 0., 1.
        for _ in range(55):
            mid = (lo+hi)/2; _, cost, value, risk = proposal(mid)
            if value <= self.cap(eq-cost)+1e-8 and risk <= self.risky_cap(eq-cost)+1e-8: lo = mid
            else: hi = mid
        desired, cost, _, _ = proposal(lo); before = len(self.events)
        deltas = {k: desired.get(k, 0.)-self.positions.get(k, {}).get('q', 0.)
                  for k in set(desired) | set(self.positions)}
        for k in sorted(deltas, key=lambda k: (deltas[k] > 0, k)):
            self.trade(k, deltas[k], prices[k], t, 'growth_rebalance' if allow_increase else 'cap_reduce')
        actual = self.value(prices); gross = actual-self.cash
        risky = sum(p['q']*prices[k] for k, p in self.positions.items() if k != 'etf:SGOV')
        if (self.cash < -1e-6 or gross > self.cap(actual)+1e-5 or risky > self.risky_cap(actual)+1e-5
                or any(p['q'] > caps[k]+1e-7 for k, p in self.positions.items())):
            raise ValueError('Cost-aware capital, liquidity or no-borrowing invariant failed')
        self.decisions.append(dict(t=t, allow_increase=allow_increase, before_equity=eq*self.a.fx,
            after_equity=actual*self.a.fx, projected_cost=cost*self.a.fx, gross=gross*self.a.fx,
            risky=risky*self.a.fx, cap=self.cap(actual)*self.a.fx, risky_cap=self.risky_cap(actual)*self.a.fx,
            peak=self.peak*self.a.fx, floor=self.floor*self.a.fx, reserve=self.expense_reserve*self.a.fx,
            state=self.state, weights=dict(weights), target=target, event_start=before, event_end=len(self.events),
            holding_adv_fraction=HOLDING_ADV_FRACTION, scale=lo))
        self.snapshot_stress(t, prices)
        return True


def simulate(data, candidate, budget, start, end, months, prepared=None):
    schedule = prepared if prepared is not None else plans(data, candidate.rule, start, end)
    account = LiquidityAccount(candidate, budget, months); rows = data['etf']['SPY']
    if candidate.rule == 'cash': account.transition('PARKED', schedule[0]['t'], 'cash_control')
    for n, plan in enumerate(schedule):
        i = plan['index']; row = rows[i]
        prices = {f: {'etf:'+s: data['etf'][s][i][f] for s in UNIVERSE} for f in ('o', 'c', 'l')}
        account.mark(row['open_t'], prices['o'], 'open')
        forced = account.liquidate_pending(prices['o'], row['open_t'], n)
        resumed = account.resume(n, row['open_t']) if not forced else False
        if not forced:
            account.resize(prices['o'], plan['weights'], row['open_t'],
                           plan['monthly'] or resumed or plan['reason'] == 'trend_exit', plan['adv20'])
        account.mark(row['open_t'], prices['o'], 'after_open_orders')
        if account.positions: account.invested_sessions += 1
        account.mark(row['close_t']-1, prices['c'], 'close_before_settlement', prices['l'])
        final = n == len(schedule)-1
        if final or rows[i+1]['date'][:7] != row['date'][:7]:
            if final or candidate.mode == 'monthly':
                account.close(prices['c'], row['close_t'], 'final_liquidation' if final else 'monthly_realization')
            account.month_end(row['close_t'], prices['c'])
        account.mark(row['close_t'], prices['c'], 'close_after_settlement')
        account.previous_close = account.value(prices['c'])
    result = account.result()
    if len(result['monthly']) != months: raise ValueError('Incomplete study months')
    result['plans'] = schedule
    result['config'].update(start=start, end=end, universe=list(UNIVERSE), holding_adv_fraction=HOLDING_ADV_FRACTION)
    by_t = {t: p for p in schedule for t in (rows[p['index']]['open_t'], rows[p['index']]['close_t'])}
    capacity = []
    for e in result['events']:
        if e['kind'] == 'trade':
            part = abs(e['delta'])*e['reference']/by_t[e['t']]['adv20'][e['key'][4:]]
            capacity.append(dict(t=e['t'], symbol=e['key'][4:], fraction=part))
    max_part = max((r['fraction'] for r in capacity), default=0.)
    result['capacity'] = dict(max_participation=max_part, violations=[r for r in capacity if r['fraction'] > .01],
        threshold=.01, method='Order reference notional / prior 20-session raw-close dollar volume; not a fill model')
    result['metrics'].update(capacity_pass=max_part <= .01, max_participation_pct=100*max_part)
    return result
