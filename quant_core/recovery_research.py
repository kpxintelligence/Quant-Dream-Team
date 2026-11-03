"""Offline ETF drawdown-budget experiment. No broker or runtime integrations.

The old research engine is deliberately left unchanged so its frozen evidence
remains reproducible. Prices and ledger balances here use USD total-return units;
reported profit and risk use THB at the Budget's fixed exchange rate.
"""
from dataclasses import asdict, dataclass
from datetime import date
import math

from quant_core.diversified_research import Account, Budget, ETFS, Spec, etf_plan


@dataclass(frozen=True)
class RecoveryPolicy:
    multiple: int
    cooldown: int

    def __post_init__(self):
        if self.multiple not in (1, 2, 4, 6) or self.cooldown not in (0, 5, 20):
            raise ValueError('Policy outside the prespecified grid')

    @property
    def id(self):
        return f'cushion-{self.multiple}-wait-{self.cooldown}'


def grid():
    return [RecoveryPolicy(m, c) for m in (1, 2, 4, 6) for c in (0, 5, 20)]


class RecoveryAccount(Account):
    def __init__(self, policy, budget=None, planned_months=12, permanent=False, record=False):
        super().__init__(budget or Budget(), record)
        if planned_months < 1 or planned_months != int(planned_months):
            raise ValueError('A positive, fixed expense horizon is required')
        if self.a.capital != 10_000_000 or self.a.loss_limit * self.a.fx != 1_000_000:
            raise ValueError('This protocol fixes initial capital and absolute risk budget')
        self.policy = policy
        self.planned_months = planned_months
        self.permanent = permanent
        self.state = 'ACTIVE'
        self.resume_index = None
        self.previous_close = self.a.initial
        self.pauses = self.resumes = self.invested_sessions = 0
        self.decisions = []
        self.transitions = []
        self.stress = {str(p): dict(loss_thb=0., date=None) for p in (10, 20, 50, 100)}

    @property
    def floor(self):
        return self.peak - self.a.loss_limit

    @property
    def expense_reserve(self):
        return max(0, self.planned_months - len(self.monthly)) * self.a.opex

    def cap(self, equity):
        cushion = max(0., equity - self.floor - self.expense_reserve - 50_000 / self.a.fx)
        return max(0., min(.9 * equity, self.policy.multiple * cushion))

    def transition(self, state, t, reason):
        if state == self.state:
            return
        row = dict(t=t, previous=self.state, state=state, reason=reason,
                   peak_thb=self.peak*self.a.fx, floor_thb=self.floor*self.a.fx)
        self.transitions.append(row)
        if self.record:
            self.events.append(dict(kind='state', **row))
        self.state = state

    def mark(self, t, prices, phase, worst=None, signals=True):
        eq = self.value(prices)
        prior_peak = self.peak
        self.peak = max(self.peak, eq)
        loss = max(0., self.peak - eq)
        self.dd = max(self.dd, loss)
        self.dd_pct = max(self.dd_pct, 100 * loss / self.peak)
        # The earlier intraday low must not be compared to a later close's HWM.
        stress_eq = eq
        if worst is not None:
            stress_eq = self.value(worst) - sum(
                p['q'] * worst[k] * self.a.slip
                + round(p['q'] * worst[k] * (1-self.a.slip) * self.a.fee, 2)
                for k, p in self.positions.items())
        gap = max(loss, prior_peak - stress_eq, 0.)
        self.adverse = max(self.adverse, gap)
        self.adverse_pct = max(self.adverse_pct, 100*loss/self.peak,
                               100*max(0., prior_peak-stress_eq)/prior_peak)
        if signals:
            if gap >= self.a.loss_limit:
                self.halted = True
                self.halt_at = self.halt_at or t
                self.pending = 'hard_floor'
                self.transition('DEAD', t, 'hard_floor')
            elif self.state not in ('DEAD', 'PARKED', 'COOLDOWN', 'PAUSE_PENDING'):
                if self.state == 'RECOVERY' and loss <= 400_000/self.a.fx:
                    self.transition('ACTIVE', t, 'drawdown_recovered')
                daily_loss = self.previous_close - eq
                if daily_loss >= min(.02*self.previous_close, 200_000/self.a.fx):
                    self.pending = 'daily_loss'
                elif self.state == 'ACTIVE' and loss >= 800_000/self.a.fx:
                    self.pending = 'soft_drawdown'
                if self.pending:
                    self.transition('PAUSE_PENDING', t, self.pending)
        row = dict(t=t, phase=phase, equity=eq*self.a.fx, realized=self.realized*self.a.fx,
                   peak=self.peak*self.a.fx, floor=self.floor*self.a.fx, state=self.state,
                   observed_dd=self.dd*self.a.fx, adverse_dd=self.adverse*self.a.fx,
                   observed_dd_pct=self.dd_pct, adverse_dd_pct=self.adverse_pct)
        if self.record:
            row.update(event_cursor=len(self.events), cash=self.cash,
                       positions={k:dict(p) for k,p in self.positions.items()}, prices=prices,
                       worst=worst, prior_peak=prior_peak*self.a.fx,
                       expense_reserve=self.expense_reserve*self.a.fx)
        self.trace.append(row)
        return eq

    def liquidate_pending(self, prices, t, index):
        if not self.pending:
            return False
        reason = self.pending
        self.close(prices, t, reason)
        self.pending = None
        if self.state != 'DEAD':
            self.pauses += 1
            self.resume_index = index + max(1, self.policy.cooldown)
            self.transition('PARKED' if self.permanent else 'COOLDOWN', t, reason)
        return True

    def resume(self, index, t):
        if self.state == 'COOLDOWN' and index >= self.resume_index:
            self.resumes += 1
            self.transition('RECOVERY', t, 'cooldown_complete')
            return True
        return False

    def projected_cost(self, desired, prices):
        cost = 0.
        for k in sorted(set(desired) | set(self.positions)):
            delta = desired.get(k, 0.) - self.positions.get(k, {}).get('q', 0.)
            if abs(delta) < 1e-10:
                continue
            fill = prices[k] * (1+self.a.slip if delta > 0 else 1-self.a.slip)
            cost += abs(delta)*abs(fill-prices[k]) + round(abs(delta)*fill*self.a.fee, 2)
        return cost

    def resize(self, prices, weights, t, allow_increase):
        if self.state not in ('ACTIVE', 'RECOVERY'):
            return False
        eq = self.value(prices)
        gross = sum(p['q']*prices[k] for k,p in self.positions.items())
        if not allow_increase and gross <= self.cap(eq) + 1e-7:
            return False
        base = ({'etf:'+s:eq*w/prices['etf:'+s] for s,w in weights.items()}
                if allow_increase else {k:p['q'] for k,p in self.positions.items()})

        def proposal(scale):
            desired = {k:math.floor(q*scale*1e8)/1e8 for k,q in base.items()}
            cost = self.projected_cost(desired, prices)
            value = sum(q*prices[k] for k,q in desired.items())
            return desired, cost, value, self.cap(eq-cost)

        lo, hi = 0., 1.
        for _ in range(55):
            mid = (lo+hi)/2
            _, _, value, cap = proposal(mid)
            if value <= cap - 1e-7:
                lo = mid
            else:
                hi = mid
        desired, cost, _, _ = proposal(lo)
        before = len(self.events)
        deltas = {k:desired.get(k, 0.)-self.positions.get(k, {}).get('q', 0.)
                  for k in set(desired) | set(self.positions)}
        for k in sorted(deltas, key=lambda k:(deltas[k] > 0, k)):
            self.trade(k, deltas[k], prices[k], t, 'budget_rebalance' if allow_increase else 'budget_reduce')
        actual_eq = self.value(prices)
        actual_gross = sum(p['q']*prices[k] for k,p in self.positions.items())
        if self.cash < -1e-6 or actual_gross > self.cap(actual_eq) + 1e-5:
            raise ValueError('Cost-aware exposure cap or no-borrowing invariant failed')
        row = dict(t=t, allow_increase=allow_increase, before_equity=eq*self.a.fx,
                   after_equity=actual_eq*self.a.fx, projected_cost=cost*self.a.fx,
                   gross=actual_gross*self.a.fx, cap=self.cap(actual_eq)*self.a.fx,
                   peak=self.peak*self.a.fx, floor=self.floor*self.a.fx,
                   reserve=self.expense_reserve*self.a.fx, state=self.state,
                   weights=weights, event_start=before, event_end=len(self.events))
        if self.record:
            self.decisions.append(row)
        self.snapshot_stress(t, prices)
        return True

    def snapshot_stress(self, t, prices):
        if not self.positions:
            return
        for drop, result in self.stress.items():
            liquidation = self.cash
            for k,p in self.positions.items():
                fill = prices[k] * (1-int(drop)/100) * (1-self.a.slip)
                liquidation += p['q']*fill - round(p['q']*fill*self.a.fee, 2)
            loss = max(0., self.peak-liquidation)*self.a.fx
            if loss > result['loss_thb']:
                result.update(loss_thb=loss, date=t)

    def result(self):
        result = super().result()
        m = result['metrics']
        risk = (m['close_dd'] <= 1_000_000+1e-5 and m['adverse_dd'] <= 1_000_000+1e-5
                and m['close_dd_pct'] <= 10+1e-9 and m['adverse_dd_pct'] <= 10+1e-9)
        m.update(risk_pass=risk, target_pass=risk and m['hits']==m['months'],
                 pauses=self.pauses, resumes=self.resumes, final_state=self.state,
                 final_peak=self.peak*self.a.fx, invested_sessions=self.invested_sessions)
        result.update(decisions=self.decisions, transitions=self.transitions, gap_stress=self.stress,
                      config=dict(policy=asdict(self.policy), budget=asdict(self.a),
                                  planned_months=self.planned_months, permanent=self.permanent))
        return result


def simulate(data, policy, start, end, planned_months, budget=None, permanent=False, record=False, cash_only=False):
    """One continuous account; monthly realization never resets its high watermark."""
    rows = data['etf']['SPY']
    indices = [i for i,r in enumerate(rows) if start <= r['date'] <= end]
    if not indices or indices[0] < 201:
        raise ValueError('Missing period or momentum warmup')
    acc = RecoveryAccount(policy, budget, planned_months, permanent, record)
    if cash_only:
        acc.transition('PARKED', rows[indices[0]]['open_t'], 'cash_selection')
    weights = {}
    for n,i in enumerate(indices):
        r = rows[i]
        op = {'etf:'+s:data['etf'][s][i]['o'] for s in ETFS}
        cl = {'etf:'+s:data['etf'][s][i]['c'] for s in ETFS}
        worst = {'etf:'+s:data['etf'][s][i]['l'] for s in ETFS}
        # Known overnight gap is evaluated before any sizing or new entry.
        acc.mark(r['open_t'], op, 'open')
        forced = acc.liquidate_pending(op, r['open_t'], n)
        resumed = acc.resume(n, r['open_t']) if not forced else False
        monthly = n == 0 or rows[i-1]['date'][:7] != r['date'][:7]
        weekly = n == 0 or date.fromisoformat(rows[i-1]['date']).isocalendar()[:2] != date.fromisoformat(r['date']).isocalendar()[:2]
        if monthly:
            weights = etf_plan(data, i, Spec('etf', 252, 1))
        if not forced:
            acc.resize(op, weights, r['open_t'], monthly or weekly or resumed)
        acc.mark(r['open_t'], op, 'after_open_orders')
        if acc.positions:
            acc.invested_sessions += 1
        acc.mark(r['close_t']-1, cl, 'close_before_settlement', worst)
        # Experiments end at a scheduled month end; end points are fixed in advance.
        if n == len(indices)-1 or rows[i+1]['date'][:7] != r['date'][:7]:
            acc.close(cl, r['close_t'], 'monthly_realization')
            acc.month_end(r['close_t'], cl)
        acc.mark(r['close_t'], cl, 'close_after_settlement')
        acc.previous_close = acc.value(cl)
    result = acc.result()
    result['config'].update(start=start, end=end, cash_only=cash_only)
    return result


def select(trials):
    expected = [f'{y}-{m:02d}' for y in range(2022, 2026) for m in range(1, 13)]
    if any([m['month'] for m in r['monthly']] != expected for r in trials):
        raise ValueError('Selection requires exactly continuous 2022-2025 months')
    ranked = sorted(trials, key=lambda r:(-r['metrics']['hits'], -r['metrics']['pnl'], r['id']))
    eligible = [r for r in ranked if r['metrics']['risk_pass'] and r['metrics']['pnl'] > 0]
    return (eligible[0]['id'] if eligible else 'CASH'), ranked[0]['id']
