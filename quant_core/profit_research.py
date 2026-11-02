"""Offline price-strategy experiments. Never imports brokers, keys or live state."""
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math

STEP = 14400
SYMBOLS = ('BTCUSDT', 'ETHUSDT')


@dataclass(frozen=True)
class Candidate:
    family: str
    fast: int
    slow: int
    risk_pct: float
    short: bool

    @property
    def id(self):
        return f'{self.family}-{self.fast}-{self.slow}-r{self.risk_pct:.2f}-' + ('both' if self.short else 'long')


@dataclass(frozen=True)
class Assumptions:
    capital_thb: float = 10_000_000
    fx: float = 35
    target_monthly_thb: float = 250_000
    max_drawdown_thb: float = 1_000_000
    max_drawdown_pct: float = 10
    fee: float = .0005
    slippage: float = .0005
    monthly_opex_thb: float = 5000
    gross_fraction: float = .90
    symbol_fraction: float = .45
    participation: float = .01
    stop_atr: float = 3

    def __post_init__(self):
        values = asdict(self)
        if not all(math.isfinite(v) for v in values.values()):
            raise ValueError('Non-finite assumption')
        if min(self.capital_thb, self.fx, self.target_monthly_thb, self.max_drawdown_thb, self.max_drawdown_pct, self.stop_atr) <= 0:
            raise ValueError('Positive capital, target and risk limits required')
        if not 0 <= self.fee < .1 or not 0 <= self.slippage < .1 or self.monthly_opex_thb < 0:
            raise ValueError('Invalid cost')
        if not 0 < self.symbol_fraction <= self.gross_fraction <= 1 or not 0 < self.participation <= .01:
            raise ValueError('Invalid exposure/participation cap')


def candidates():
    return [Candidate(f, n, slow, risk, short)
            for f, n, slow in [('breakout', 20, 200), ('breakout', 40, 200), ('breakout', 80, 200),
                                ('trend', 20, 50), ('trend', 40, 100), ('trend', 80, 200)]
            for risk in (.25, .50, .75) for short in (False, True)]


def utc(stamp):
    return datetime.fromtimestamp(stamp, timezone.utc).isoformat()


def load_data(cache):
    meta = json.loads((cache / 'manifest.json').read_text())
    raw = (cache / 'prices.json.gz').read_bytes()
    if hashlib.sha256(raw).hexdigest() != meta['data_sha256']:
        raise ValueError('Research cache hash mismatch')
    data = json.loads(gzip.decompress(raw))
    stamps = [r['t'] for r in data[SYMBOLS[0]]['trade']]
    if not stamps or stamps != list(range(stamps[0], stamps[-1] + STEP, STEP)):
        raise ValueError('Incomplete 4-hour series')
    for symbol in SYMBOLS:
        for kind in ('trade', 'mark'):
            rows = data[symbol][kind]
            if [r['t'] for r in rows] != stamps:
                raise ValueError('Market timestamps do not match')
            for r in rows:
                if not all(math.isfinite(r[k]) for k in ('o', 'h', 'l', 'c', 'v')) or not 0 < r['l'] <= min(r['o'], r['c']) <= max(r['o'], r['c']) <= r['h'] or r['v'] < 0:
                    raise ValueError('Invalid OHLCV')
        funding = data[symbol]['funding']
        if [r['t'] for r in funding] != list(range(stamps[0], stamps[-1] + STEP, 28800)):
            raise ValueError('Incomplete funding series')
        if any(r['hours'] != 8 or not math.isfinite(r['rate']) for r in funding):
            raise ValueError('Unsupported funding data')
    return data, meta


def indicators(rows, candidate):
    """Each output uses its own closed bar and earlier rows only."""
    spans = {candidate.fast, candidate.slow, 200}
    emas = {n: rows[0]['c'] for n in spans} if rows else {}
    ranges = []
    out = []
    for i, row in enumerate(rows):
        for n in spans:
            emas[n] += 2 / (n + 1) * (row['c'] - emas[n])
        prev = rows[i - 1]['c'] if i else row['c']
        ranges.append(max(row['h'] - row['l'], abs(row['h'] - prev), abs(row['l'] - prev)))
        atr = sum(ranges[-14:]) / min(i + 1, 14)
        direction = 0
        exit_long = exit_short = False
        if i >= max(200, candidate.fast):
            if candidate.family == 'breakout':
                old = rows[i - candidate.fast:i]
                exit_rows = rows[i - candidate.fast // 2:i]
                if row['c'] > max(r['h'] for r in old) and row['c'] > emas[200]:
                    direction = 1
                elif row['c'] < min(r['l'] for r in old) and row['c'] < emas[200]:
                    direction = -1
                exit_long = row['c'] < min(r['l'] for r in exit_rows)
                exit_short = row['c'] > max(r['h'] for r in exit_rows)
            elif candidate.family == 'trend':
                up = emas[candidate.fast] > emas[candidate.slow] and row['c'] > emas[200]
                down = emas[candidate.fast] < emas[candidate.slow] and row['c'] < emas[200]
                direction = 1 if up else -1 if down else 0
                exit_long, exit_short = not up, not down
            else:
                raise ValueError('Unknown strategy family')
        if direction < 0 and not candidate.short:
            direction = 0
        out.append({'direction': direction, 'exit_long': exit_long, 'exit_short': exit_short, 'atr': atr})
    return out


def prepare(data, candidate):
    return {s: indicators(data[s]['trade'], candidate) for s in SYMBOLS}


def breach(peak, equity, assumptions, scale=1):
    loss = peak - equity
    return loss >= min(assumptions.max_drawdown_thb / assumptions.fx * scale,
                       peak * assumptions.max_drawdown_pct / 100 * scale) - 1e-8


def floor_qty(qty):
    return math.floor(max(0, qty) * 1000 + 1e-10) / 1000


def simulate(data, candidate, year, a=None, prepared=None, record=False, benchmark=False):
    """One fresh account/year. candidate=None means CASH unless benchmark=True.

    Futures wallet includes all collateral; notional isn't paid or created as cash.
    MTM + realized/funding - fees - expenses determine equity. There are no deposits
    or withdrawals. All risk-control executions happen at an observable next open.
    """
    a = a or Assumptions()
    if candidate and (candidate.risk_pct <= 0 or candidate.risk_pct > .75):
        raise ValueError('Outside frozen research risk grid')
    features = prepared or (prepare(data, candidate) if candidate else None)
    stamps = [r['t'] for r in data[SYMBOLS[0]]['trade']]
    indexes = [i for i, t in enumerate(stamps) if datetime.fromtimestamp(t, timezone.utc).year == year]
    if not indexes or indexes[0] == 0:
        raise ValueError('Year/warmup missing')
    funding = {s: {r['t']: r for r in data[s]['funding']} for s in SYMBOLS}
    cash = a.capital_thb / a.fx
    peak = cash
    positions = {}
    events, bars, daily, monthly = [], [], [], []
    totals = defaultdict(float)
    hard_halted = False
    hard_halt_time = None
    daily_halted = False
    pending_exit = None
    prior_day = None
    day_start = cash
    month_start = cash
    realized_month_start = 0.
    max_dd = max_dd_usd = max_adverse_dd = max_adverse_usd = 0.
    trades = 0
    gross_max = 0.
    soft_entries = 0

    def emit(event):
        if record:
            events.append(event)

    def equity(quotes, field='c'):
        return cash + sum(p['q'] * p['side'] * (quotes[s][field] - p['entry']) for s, p in positions.items())

    def close_position(s, qty, reference, t, reason, phase):
        nonlocal cash, trades
        p = positions[s]
        side = -p['side']
        fill = reference * (1 + side * a.slippage)
        fee = round(qty * fill * a.fee, 2)
        pnl = qty * p['side'] * (fill - p['entry'])
        cash += pnl - fee
        totals['realized'] += pnl - fee
        totals['fees'] += fee
        totals['slippage'] += qty * abs(fill - reference)
        emit({'kind': 'exit', 't': t, 'phase': phase, 'symbol': s, 'q': qty, 'side': side,
              'reference': reference, 'fill': fill, 'fee': fee, 'pnl_before_fee': pnl, 'reason': reason})
        if qty >= p['q'] - 1e-9:
            del positions[s]
        else:
            p['q'] -= qty
        trades += 1

    for i in indexes:
        t = stamps[i]
        day = utc(t)[:10]
        trade = {s: data[s]['trade'][i] for s in SYMBOLS}
        mark = {s: data[s]['mark'][i] for s in SYMBOLS}
        if day != prior_day:
            day_start = equity(mark, 'o')
            prior_day = day
            daily_halted = False
        # Pay positions held before this settlement. New entries are processed later.
        for s, p in list(positions.items()):
            if t in funding[s]:
                rate = funding[s][t]['rate']
                payment = -p['side'] * p['q'] * mark[s]['o'] * rate
                cash += payment
                totals['funding'] += payment
                totals['realized'] += payment
                emit({'kind': 'funding', 't': t, 'symbol': s, 'q': p['q'], 'side': p['side'],
                      'mark': mark[s]['o'], 'rate': rate, 'payment': payment})
        open_equity = equity(mark, 'o')
        peak = max(peak, open_equity)
        blocked_this_bar = set()
        if not benchmark and breach(peak, open_equity, a):
            hard_halted = True
            hard_halt_time = hard_halt_time or utc(t)
            pending_exit = 'hard_halt_gap'
        if pending_exit:
            for s, p in list(positions.items()):
                close_position(s, p['q'], trade[s]['o'], t, pending_exit, 'open')
                blocked_this_bar.add(s)
            pending_exit = None
        # Prior close's trail/exit decisions; opening gaps cannot fill at old stops.
        if candidate:
            for s, p in list(positions.items()):
                prev = data[s]['trade'][i - 1]
                f = features[s][i - 1]
                trail = prev['c'] - p['side'] * a.stop_atr * f['atr']
                p['stop'] = max(p['stop'], trail) if p['side'] > 0 else min(p['stop'], trail)
                gap = p['side'] * (trade[s]['o'] - p['stop']) <= 0
                signal_exit = f['exit_long'] if p['side'] > 0 else f['exit_short']
                if gap or signal_exit:
                    close_position(s, p['q'], trade[s]['o'], t, 'stop_gap' if gap else 'signal', 'open')
                    blocked_this_bar.add(s)
        # Clip previous holdings at the next available open when market moves over cap.
        if candidate and positions:
            eq = equity(mark, 'o')
            gross = sum(p['q'] * mark[s]['o'] for s, p in positions.items())
            factor = min(1., a.gross_fraction * max(0, eq) / gross)
            for s, p in list(positions.items()):
                allowed = floor_qty(min(p['q'] * factor, a.symbol_fraction * max(0, eq) / mark[s]['o']) / (1 + 4 * (a.fee + a.slippage)))
                # Do not churn holdings already below both caps.
                if factor < 1 or p['q'] * mark[s]['o'] > a.symbol_fraction * eq:
                    if allowed < p['q']:
                        close_position(s, round(p['q'] - allowed, 9), trade[s]['o'], t, 'exposure_cap', 'open')
                        blocked_this_bar.add(s)
        if candidate and breach(peak, equity(mark, 'o'), a):
            hard_halted = True
            hard_halt_time = hard_halt_time or utc(t)
            for s, p in list(positions.items()):
                close_position(s, p['q'], trade[s]['o'], t, 'hard_halt_after_costs', 'open')
        if candidate and not hard_halted and not daily_halted:
            for s in SYMBOLS:
                f = features[s][i - 1]
                if s in positions or s in blocked_this_bar or f['direction'] == 0 or f['atr'] <= 0:
                    continue
                eq = equity(mark, 'o')
                soft = breach(peak, eq, a, .5)
                budget = eq * candidate.risk_pct / 100 * (.5 if soft else 1)
                distance = a.stop_atr * f['atr']
                ref = trade[s]['o']
                if distance <= ref * a.slippage:
                    continue
                unit_risk = distance + 2 * ref * (a.fee + a.slippage)
                gross = sum(p['q'] * mark[k]['o'] for k, p in positions.items())
                open_risk = sum(p['q'] * (max(0, p['side'] * (mark[k]['o'] - p['stop'])) + mark[k]['o'] * (a.fee + a.slippage)) for k, p in positions.items())
                remaining_risk = max(0, eq * .02 - open_risk)
                qty = floor_qty(min(budget / unit_risk, remaining_risk / unit_risk,
                                    a.symbol_fraction * eq / (ref * (1 + 4 * (a.fee + a.slippage))),
                                    max(0, a.gross_fraction * eq - gross) / (ref * (1 + 4 * (a.fee + a.slippage))),
                                    data[s]['trade'][i - 1]['v'] * a.participation))
                if qty <= 0 or qty * ref < 10:
                    continue
                side = f['direction']
                fill = ref * (1 + side * a.slippage)
                fee = round(qty * fill * a.fee, 2)
                cash -= fee
                totals['fees'] += fee
                totals['realized'] -= fee
                totals['slippage'] += qty * abs(fill - ref)
                positions[s] = {'q': qty, 'side': side, 'entry': fill, 'stop': fill - side * distance}
                soft_entries += int(soft)
                emit({'kind': 'entry', 't': t, 'phase': 'open', 'symbol': s, 'q': qty, 'side': side,
                      'reference': ref, 'fill': fill, 'fee': fee, 'stop': positions[s]['stop'],
                      'signal_bar_t': stamps[i - 1], 'risk_budget': budget, 'planned_risk': qty * unit_risk,
                      'open_risk_before': open_risk, 'equity_before': eq})
        elif benchmark and i == indexes[0]:
            s = SYMBOLS[0]
            ref = trade[s]['o']
            fill = ref * (1 + a.slippage)
            qty = floor_qty(a.gross_fraction * cash / (fill * (1 + a.fee)))
            fee = round(qty * fill * a.fee, 2)
            cash -= fee
            totals['fees'] += fee
            totals['realized'] -= fee
            totals['slippage'] += qty * (fill - ref)
            positions[s] = {'q': qty, 'side': 1, 'entry': fill, 'stop': 0}
            emit({'kind': 'entry', 't': t, 'phase': 'open', 'symbol': s, 'q': qty, 'side': 1,
                  'reference': ref, 'fill': fill, 'fee': fee, 'stop': 0, 'benchmark': True})
        # Conservative envelope: correlated worst marks before intrabar stop execution.
        adverse = cash
        for s, p in positions.items():
            worst = mark[s]['l' if p['side'] > 0 else 'h']
            adverse += p['q'] * p['side'] * (worst - p['entry']) - p['q'] * worst * (a.fee + a.slippage)
        adverse_loss = max(0, peak - adverse)
        max_adverse_usd = max(max_adverse_usd, adverse_loss)
        max_adverse_dd = max(max_adverse_dd, adverse_loss / peak * 100)
        if candidate and breach(peak, adverse, a):
            hard_halted = True
            hard_halt_time = hard_halt_time or utc(t + STEP)
            pending_exit = 'hard_halt_adverse'
        if candidate:
            for s, p in list(positions.items()):
                hit = trade[s]['l'] <= p['stop'] if p['side'] > 0 else trade[s]['h'] >= p['stop']
                if hit:
                    close_position(s, p['q'], p['stop'], t, 'stop', 'intrabar')
        last = i == indexes[-1]
        if last:
            for s, p in list(positions.items()):
                close_position(s, p['q'], trade[s]['c'], t, 'year_end', 'close')
        month_end = last or utc(t + STEP)[:7] != day[:7]
        if month_end:
            cash -= a.monthly_opex_thb / a.fx
            totals['opex'] += a.monthly_opex_thb / a.fx
            totals['realized'] -= a.monthly_opex_thb / a.fx
            emit({'kind': 'expense', 't': t, 'phase': 'close', 'amount': a.monthly_opex_thb / a.fx})
        eq = equity(mark)
        if eq <= 0:
            raise ValueError('Insolvent research path; margin model required')
        peak = max(peak, eq)
        loss = max(0, peak - eq)
        max_dd = max(max_dd, loss / peak * 100)
        max_dd_usd = max(max_dd_usd, loss)
        # Include expenses and actual stop fills in the adverse bound as well.
        max_adverse_dd = max(max_adverse_dd, max_dd)
        max_adverse_usd = max(max_adverse_usd, max_dd_usd)
        if candidate and breach(peak, eq, a):
            hard_halted = True
            hard_halt_time = hard_halt_time or utc(t + STEP)
            pending_exit = 'hard_halt_close'
        if candidate and day_start - eq >= min(day_start * .02, a.capital_thb / a.fx * .02):
            daily_halted = True
            pending_exit = pending_exit or 'daily_halt'
        gross = sum(p['q'] * mark[s]['c'] for s, p in positions.items())
        gross_max = max(gross_max, gross / eq)
        if record:
            bars.append({'t': t, 'cash_usd': cash, 'equity_usd': eq, 'adverse_usd': adverse,
                         'peak_usd': peak, 'gross_usd': gross, 'hard_halted': hard_halted,
                         'positions': {s: dict(p) for s, p in positions.items()}})
        if last or utc(t + STEP)[:10] != day:
            daily.append({'date': day, 'equity_thb': eq * a.fx})
        if month_end:
            realized = (totals['realized'] - realized_month_start) * a.fx
            pnl = (eq - month_start) * a.fx
            monthly.append({'month': day[:7], 'net_pnl_thb': pnl, 'realized_net_thb': realized,
                            'unrealized_change_thb': pnl - realized, 'end_equity_thb': eq * a.fx,
                            'target_hit': pnl >= a.target_monthly_thb})
            month_start, realized_month_start = eq, totals['realized']
    final = cash * a.fx
    pnl = final - a.capital_thb
    risk_pass = max_adverse_dd <= a.max_drawdown_pct and max_adverse_usd * a.fx <= a.max_drawdown_thb and not hard_halted
    hits = sum(m['target_hit'] for m in monthly)
    metrics = {'initial_thb': a.capital_thb, 'final_thb': final, 'net_pnl_thb': pnl,
               'return_pct': pnl / a.capital_thb * 100, 'average_monthly_thb': pnl / len(monthly),
               'months_target_hit': hits, 'months': len(monthly), 'positive_months': sum(m['net_pnl_thb'] > 0 for m in monthly),
               'worst_month_thb': min(m['net_pnl_thb'] for m in monthly),
               'max_close_drawdown_pct': max_dd, 'max_close_drawdown_thb': max_dd_usd * a.fx,
               'max_adverse_drawdown_pct': max_adverse_dd, 'max_adverse_drawdown_thb': max_adverse_usd * a.fx,
               'hard_halted': hard_halted, 'hard_halt_time': hard_halt_time, 'risk_pass': risk_pass,
               'strict_target_pass': hits == 12 and len(monthly) == 12 and risk_pass,
               'annual_average_target_pass': pnl >= a.target_monthly_thb * 12 and risk_pass,
               'fees_thb': totals['fees'] * a.fx, 'slippage_thb': totals['slippage'] * a.fx,
               'funding_net_thb': totals['funding'] * a.fx, 'operating_expenses_thb': totals['opex'] * a.fx,
               'exit_fills': trades, 'soft_sized_entries': soft_entries, 'max_close_gross_fraction': gross_max}
    result = {'metrics': metrics, 'monthly': monthly, 'daily': daily}
    if record:
        result.update(events=events, bars=bars)
    return result


def select(training):
    """Training summaries only. Holdout data/results aren't accepted by this API."""
    expected = {2022, 2023, 2024}
    for row in training:
        if {int(y) for y in row['years']} != expected:
            raise ValueError('Selection requires exactly the frozen development years')
    def score(row):
        values = list(row['years'].values())
        return (-sum(m['months_target_hit'] for m in values),
                -min(m['net_pnl_thb'] for m in values), -sum(m['net_pnl_thb'] for m in values), row['id'])
    ranked = sorted(training, key=score)
    eligible = [r for r in ranked if all(m['risk_pass'] for m in r['years'].values())
                and sum(m['net_pnl_thb'] for m in r['years'].values()) > 0]
    return {'selected_id': eligible[0]['id'] if eligible else 'CASH',
            'diagnostic_id': ranked[0]['id'] if ranked else None,
            'eligible_count': len(eligible), 'trials': len(training),
            'selection_years': sorted(expected), 'holdout_year': 2025,
            'ranking': [r['id'] for r in ranked], 'eligible_ids': [r['id'] for r in eligible]}
