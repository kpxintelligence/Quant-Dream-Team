"""Offline, capital-aware ETF growth experiment. No broker integration.

Old frozen studies are deliberately unchanged. Monthly marks can carry open
positions; only realized P&L is available as modeled realized profit. Prices are
USD total-return units, not actual dividend cash flows or broker share counts.
"""
from dataclasses import asdict, dataclass
import math
import statistics

from quant_core.diversified_research import Account
from quant_core.etf_research import Strategy, UNIVERSE, signal, strategies
from quant_core.recovery_research import RecoveryAccount, RecoveryPolicy

FRACTIONS = (.10, .25, .50, .75, .99)
MODES = ('carry', 'monthly')


@dataclass(frozen=True)
class CapitalBudget:
    capital: float = 50_000_000
    loss_budget_thb: float = 1_000_000
    fx: float = 35
    fee: float = .0005
    slip: float = .0005
    monthly_opex_thb: float = 5_000

    def __post_init__(self):
        values = asdict(self).values()
        if (not all(math.isfinite(v) for v in values) or self.capital <= 0
                or not 0 < self.loss_budget_thb < self.capital or self.fx <= 0
                or not 0 <= self.fee < .1 or not 0 <= self.slip < .1
                or self.monthly_opex_thb < 0):
            raise ValueError('Invalid capital-study budget')

    @property
    def initial(self): return self.capital / self.fx

    @property
    def loss_limit(self): return self.loss_budget_thb / self.fx

    @property
    def opex(self): return self.monthly_opex_thb / self.fx


@dataclass(frozen=True)
class Candidate:
    rule: str
    fraction: float
    mode: str

    def __post_init__(self):
        if self.rule not in [s.id for s in strategies()] + ['qqq', 'sgov', 'cash']:
            raise ValueError('Unknown rule')
        if self.mode not in MODES or (self.fraction not in FRACTIONS and
                                      not (self.rule in ('sgov', 'cash') and self.fraction == 0)):
            raise ValueError('Candidate outside frozen grid')
        if self.rule in ('sgov', 'cash') and self.fraction != 0:
            raise ValueError('Defensive controls have no risky sleeve')

    @property
    def id(self): return f'{self.rule}-{round(100*self.fraction)}-{self.mode}'


def grid():
    rules = [s.id for s in strategies()] + ['qqq']
    return [Candidate(r, f, m) for r in rules for f in FRACTIONS for m in MODES] + [
        Candidate('sgov', 0, m) for m in MODES] + [Candidate('cash', 0, 'carry')]


def plans(data, rule, start, end):
    """Signals and liquidity denominators use only completed prior sessions."""
    rows = data['etf']['SPY']; weights = {}; output = []
    strategy = next((s for s in strategies() if s.id == rule), None)
    indices = [i for i, r in enumerate(rows) if start <= r['date'] <= end]
    if not indices or indices[0] < 201:
        raise ValueError('Missing completed warmup or evaluation period')
    for n, i in enumerate(indices):
        row = rows[i]; monthly = n == 0 or rows[i-1]['date'][:7] != row['date'][:7]
        if strategy is not None:
            weights, reason = signal(data, i, strategy, weights, monthly)
        else:
            weights = {} if rule == 'cash' else {rule.upper(): 1.}
            reason = 'monthly' if monthly else 'carry'
        adv = {s: statistics.mean(r['raw_close']*r['v'] for r in data['etf'][s][i-20:i])
               for s in UNIVERSE}
        if any(v <= 0 or not math.isfinite(v) for v in adv.values()):
            raise ValueError('Missing past dollar trading volume')
        output.append(dict(index=i, date=row['date'], t=row['open_t'],
                           asof=rows[i-1]['date'], asof_t=rows[i-1]['close_t'],
                           monthly=monthly, weights=dict(weights), reason=reason, adv20=adv))
    return output


class CapitalAccount(RecoveryAccount):
    def __init__(self, candidate, budget, months):
        # RecoveryAccount's constructor belongs to the immutable THB10m study.
        # Reuse its arithmetic helpers but initialize this separate protocol.
        Account.__init__(self, budget, True)
        if months < 1 or months != int(months):
            raise ValueError('A fixed positive expense horizon is required')
        self.candidate = candidate
        self.policy = RecoveryPolicy(6, 5)
        self.planned_months = months; self.permanent = False
        self.state = 'ACTIVE'; self.resume_index = None
        self.previous_close = budget.initial
        self.pauses = self.resumes = self.invested_sessions = 0
        self.decisions = []; self.transitions = []
        self.stress = {str(p): dict(loss_thb=0., date=None) for p in (10, 20, 50, 100)}
        self.risky_stress = {str(p): dict(loss_thb=0., date=None) for p in (10, 20)}

    def cap(self, equity):
        return max(0., min(.99*equity, equity-self.expense_reserve-50_000/self.a.fx))

    def risky_cap(self, equity):
        return max(0., self.candidate.fraction * equity)

    def mark(self, t, prices, phase, worst=None, signals=True):
        eq = self.value(prices); prior_peak = self.peak
        self.peak = max(self.peak, eq); loss = max(0., self.peak-eq)
        self.dd = max(self.dd, loss); self.dd_pct = max(self.dd_pct, 100*loss/self.peak)
        stress_eq = eq
        if worst is not None:
            stress_eq = self.value(worst)-sum(p['q']*worst[k]*self.a.slip +
                round(p['q']*worst[k]*(1-self.a.slip)*self.a.fee, 2)
                for k, p in self.positions.items())
        gap = max(loss, prior_peak-stress_eq, 0.)
        self.adverse = max(self.adverse, gap)
        self.adverse_pct = max(self.adverse_pct, 100*loss/self.peak,
                               100*max(0., prior_peak-stress_eq)/prior_peak)
        if signals:
            if gap >= self.a.loss_limit:
                self.halted = True; self.halt_at = self.halt_at or t
                self.pending = 'hard_floor'; self.transition('DEAD', t, 'hard_floor')
            elif self.state not in ('DEAD', 'PARKED', 'COOLDOWN', 'PAUSE_PENDING'):
                if self.state == 'RECOVERY' and loss <= .4*self.a.loss_limit:
                    self.transition('ACTIVE', t, 'drawdown_recovered')
                if self.previous_close-eq >= min(.02*self.previous_close, .2*self.a.loss_limit):
                    self.pending = 'daily_loss'
                elif self.state == 'ACTIVE' and loss >= .8*self.a.loss_limit:
                    self.pending = 'soft_drawdown'
                if self.pending: self.transition('PAUSE_PENDING', t, self.pending)
        self.trace.append(dict(t=t, phase=phase, equity=eq*self.a.fx, realized=self.realized*self.a.fx,
            peak=self.peak*self.a.fx, floor=self.floor*self.a.fx, state=self.state,
            observed_dd=self.dd*self.a.fx, adverse_dd=self.adverse*self.a.fx,
            observed_dd_pct=self.dd_pct, adverse_dd_pct=self.adverse_pct,
            event_cursor=len(self.events), cash=self.cash,
            positions={k: dict(p) for k, p in self.positions.items()}, prices=prices,
            worst=worst, prior_peak=prior_peak*self.a.fx,
            expense_reserve=self.expense_reserve*self.a.fx))
        return eq

    def resize(self, prices, weights, t, allow_increase):
        if self.state not in ('ACTIVE', 'RECOVERY'): return False
        eq = self.value(prices)
        gross = sum(p['q']*prices[k] for k, p in self.positions.items())
        risky = sum(p['q']*prices[k] for k, p in self.positions.items() if k != 'etf:SGOV')
        if not allow_increase and gross <= self.cap(eq)+1e-7 and risky <= self.risky_cap(eq)+1e-7:
            return False
        target = {s: w*self.candidate.fraction for s, w in weights.items() if s != 'SGOV'}
        if self.candidate.rule != 'cash':
            target['SGOV'] = max(0., .99-sum(target.values()))
        base = ({'etf:'+s: eq*w/prices['etf:'+s] for s, w in target.items()} if allow_increase
                else {k: p['q'] for k, p in self.positions.items()})

        def proposal(scale):
            desired = {k: math.floor(q*scale*1e8)/1e8 for k, q in base.items()}
            cost = self.projected_cost(desired, prices)
            gross = sum(q*prices[k] for k, q in desired.items())
            risk = sum(q*prices[k] for k, q in desired.items() if k != 'etf:SGOV')
            return desired, cost, gross, risk

        lo, hi = 0., 1.
        for _ in range(55):
            mid = (lo+hi)/2; _, cost, value, risky = proposal(mid)
            if value <= self.cap(eq-cost)+1e-8 and risky <= self.risky_cap(eq-cost)+1e-8:
                lo = mid
            else: hi = mid
        desired, cost, _, _ = proposal(lo); before = len(self.events)
        deltas = {k: desired.get(k, 0.)-self.positions.get(k, {}).get('q', 0.)
                  for k in set(desired) | set(self.positions)}
        for k in sorted(deltas, key=lambda k: (deltas[k] > 0, k)):
            self.trade(k, deltas[k], prices[k], t, 'growth_rebalance' if allow_increase else 'cap_reduce')
        actual = self.value(prices); gross = actual-self.cash
        risky = sum(p['q']*prices[k] for k, p in self.positions.items() if k != 'etf:SGOV')
        if self.cash < -1e-6 or gross > self.cap(actual)+1e-5 or risky > self.risky_cap(actual)+1e-5:
            raise ValueError('Cost-aware capital or no-borrowing invariant failed')
        self.decisions.append(dict(t=t, allow_increase=allow_increase, before_equity=eq*self.a.fx,
            after_equity=actual*self.a.fx, projected_cost=cost*self.a.fx, gross=gross*self.a.fx,
            risky=risky*self.a.fx, cap=self.cap(actual)*self.a.fx, risky_cap=self.risky_cap(actual)*self.a.fx,
            peak=self.peak*self.a.fx, floor=self.floor*self.a.fx, reserve=self.expense_reserve*self.a.fx,
            state=self.state, weights=dict(weights), target=target, event_start=before, event_end=len(self.events)))
        self.snapshot_stress(t, prices)
        return True

    def snapshot_stress(self, t, prices):
        super().snapshot_stress(t, prices)
        for drop, result in self.risky_stress.items():
            value = self.cash
            for k, p in self.positions.items():
                fill = prices[k]*(1 if k == 'etf:SGOV' else 1-int(drop)/100)*(1-self.a.slip)
                value += p['q']*fill-round(p['q']*fill*self.a.fee, 2)
            loss = max(0., self.peak-value)*self.a.fx
            if loss > result['loss_thb']: result.update(loss_thb=loss, date=t)

    def result(self):
        result = Account.result(self); m = result['metrics']
        limit = self.a.loss_budget_thb; pct = 100*limit/self.a.capital
        risk = max(m['close_dd'], m['adverse_dd']) <= limit+1e-5 and max(
            m['close_dd_pct'], m['adverse_dd_pct']) <= pct+1e-9
        m.update(risk_pass=risk, target_pass=risk and m['hits'] == m['months'],
                 equity_hits=sum(r['pnl'] >= 250_000 for r in self.monthly),
                 losing_months=sum(r['pnl'] < 0 for r in self.monthly),
                 pauses=self.pauses, resumes=self.resumes, final_state=self.state,
                 final_peak=self.peak*self.a.fx, invested_sessions=self.invested_sessions)
        result.update(decisions=self.decisions, transitions=self.transitions, gap_stress=self.stress,
            risky_gap_stress=self.risky_stress, config=dict(candidate=asdict(self.candidate),
                budget=asdict(self.a), planned_months=self.planned_months, cooldown=5))
        return result


def simulate(data, candidate, budget, start, end, months, prepared=None):
    schedule = prepared if prepared is not None else plans(data, candidate.rule, start, end)
    account = CapitalAccount(candidate, budget, months); rows = data['etf']['SPY']
    if candidate.rule == 'cash': account.transition('PARKED', schedule[0]['t'], 'cash_control')
    for n, plan in enumerate(schedule):
        i = plan['index']; row = rows[i]
        prices = {f: {'etf:'+s: data['etf'][s][i][f] for s in UNIVERSE} for f in ('o', 'c', 'l')}
        account.mark(row['open_t'], prices['o'], 'open')
        forced = account.liquidate_pending(prices['o'], row['open_t'], n)
        resumed = account.resume(n, row['open_t']) if not forced else False
        if not forced:
            account.resize(prices['o'], plan['weights'], row['open_t'],
                           plan['monthly'] or resumed or plan['reason'] == 'trend_exit')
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
    result['plans'] = schedule; result['config'].update(start=start, end=end, universe=list(UNIVERSE))
    # Past-volume screen is diagnostic: orders are not artificially truncated to
    # make risk exits look executable. A failure disqualifies a selection.
    by_t = {t: p for p in schedule for t in (rows[p['index']]['open_t'], rows[p['index']]['close_t'])}
    capacity = []
    for e in result['events']:
        if e['kind'] == 'trade':
            participation = abs(e['delta'])*e['reference']/by_t[e['t']]['adv20'][e['key'][4:]]
            capacity.append(dict(t=e['t'], symbol=e['key'][4:], fraction=participation))
    max_participation = max((r['fraction'] for r in capacity), default=0.)
    result['capacity'] = dict(max_participation=max_participation,
        violations=[r for r in capacity if r['fraction'] > .01], threshold=.01,
        method='Order reference notional / prior 20-session raw-close dollar volume; not a fill model')
    result['metrics']['capacity_pass'] = max_participation <= .01
    result['metrics']['max_participation_pct'] = 100*max_participation
    return result


def choose(cases):
    expected = [f'{y}-{m:02}' for y in range(2022, 2026) for m in range(1, 13)]
    for pair in cases.values():
        if set(pair) != {'base', 'double_cost'}: raise ValueError('Both cost levels required')
        if any([m['month'] for m in c['monthly']] != expected for c in pair.values()):
            raise ValueError('Selection must use continuous 2022–2025 only')
    eligible = [k for k, pair in cases.items() if all(c['metrics']['risk_pass'] and
                c['metrics']['capacity_pass'] and c['metrics']['pnl'] > 0 for c in pair.values())]
    ranked = sorted(eligible, key=lambda k: (-cases[k]['base']['metrics']['pnl'],
                    -cases[k]['double_cost']['metrics']['pnl'], cases[k]['base']['metrics']['adverse_dd'], k))
    return dict(selected=ranked[0] if ranked else 'cash-0-carry', eligible=ranked,
        criterion='Both costs positive P&L, historical risk and capacity screen pass; maximize base net P&L, then stress net P&L, lower drawdown, ID')
