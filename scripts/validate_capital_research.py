#!/usr/bin/env python3
"""Independent quotes, signals, ledger, monthly marks and capital-limit audit."""
from collections import defaultdict
import copy
from datetime import datetime, timezone
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]


def near(a, b, tol=.002):
    if not math.isfinite(a) or not math.isfinite(b) or abs(a-b) > tol:
        raise AssertionError((a, b, tol))


def rebuild_plans(data, rule, start, end):
    """No calls to trading-engine signal functions."""
    rows = data['etf']['SPY']; weights = {}; output = []
    fields = rule.split('-'); family = fields[0]
    window, count = (int(fields[1]), int(fields[2])) if len(fields) == 3 else (0, 0)
    for i, row in enumerate(rows):
        if not start <= row['date'] <= end: continue
        monthly = not output or row['date'][:7] != rows[i-1]['date'][:7]
        def trend(s):
            closes = [r['c'] for r in data['etf'][s][i-200:i]]
            assert len(closes) == 200
            return closes[-1] > sum(closes)/200
        reason = 'monthly' if monthly else 'carry'
        if family in ('spy', 'jepi', 'qqq', 'sgov', 'cash'):
            weights = {} if family == 'cash' else {family.upper(): 1.}
        elif monthly:
            if family == 'balanced':
                weights = {s: w for s, w in [('SPY', .4), ('QQQ', .2), ('GLD', .2), ('TLT', .2)] if trend(s)}
            else:
                symbols = ('XLB','XLC','XLE','XLF','XLI','XLK','XLP','XLRE','XLU','XLV','XLY') if family == 'sector' else ('SPY','QQQ','IWM','GLD','TLT','DBC')
                def score(s): return data['etf'][s][i-1]['c']/data['etf'][s][i-1-window]['c']-1
                ranked = sorted(((score(s), s) for s in symbols if trend(s) and
                                 score(s) > max(0, score('SGOV'))), key=lambda p: (-p[0], p[1]))
                weights = {s: 1/count for _, s in ranked[:count]}
            returns = [sum(w*(data['etf'][s][k]['c']/data['etf'][s][k-1]['c']-1)
                           for s, w in weights.items()) for k in range(i-20, i)]
            mean = sum(returns)/20
            vol = math.sqrt(sum((r-mean)**2 for r in returns)/20*252)
            scale = min(1, .15/vol) if vol else 1
            weights = {s: w*scale for s, w in weights.items()}
            remaining = max(0., 1-sum(weights.values()))
            if remaining > 1e-12: weights['SGOV'] = remaining
        else:
            for s in list(weights):
                if s != 'SGOV' and not trend(s):
                    weights['SGOV'] = weights.get('SGOV', 0.)+weights.pop(s); reason = 'trend_exit'
        adv = {s: sum(r['raw_close']*r['v'] for r in rs[i-20:i])/20 for s, rs in data['etf'].items()}
        output.append(dict(index=i, date=row['date'], t=row['open_t'], asof=rows[i-1]['date'],
            asof_t=rows[i-1]['close_t'], monthly=monthly, weights=dict(weights), reason=reason, adv20=adv))
    return output


def audit(result, data, reference=None):
    cfg = result['config']; a = cfg['budget']; c = cfg['candidate']; fx = a['fx']
    limit = a['loss_budget_thb']; pct_limit = 100*limit/a['capital']
    reference = reference if reference is not None else rebuild_plans(data, c['rule'], cfg['start'], cfg['end'])
    assert len(reference) == len(result['plans'])
    for expected, actual in zip(reference, result['plans']):
        for k in ('index', 'date', 't', 'asof', 'asof_t', 'monthly', 'reason'): assert expected[k] == actual[k]
        assert actual['asof_t'] < actual['t']
        for k in ('weights', 'adv20'):
            assert set(expected[k]) == set(actual[k])
            for symbol, v in expected[k].items(): near(v, actual[k][symbol], max(1e-10, abs(v)*1e-12))
    quotes = {f'etf:{s}': {t: (r, field) for r in rs for t, field in
               ((r['open_t'], 'o'), (r['close_t']-1, 'c'), (r['close_t'], 'c'))}
              for s, rs in data['etf'].items()}
    cash = a['capital']/fx; positions = {}; realized = fees = slip = expense = 0.
    peak = cash; dd = adverse = dd_pct = adverse_pct = 0.
    state = 'ACTIVE'; cursor = expense_count = 0; hard = False
    events = result['events']; snapshots = {0: (cash, {}, 0)}
    realized_monthly = defaultdict(float); month_close = {}; participation = []
    plans_by_t = {t: p for p in reference for t in (p['t'], data['etf']['SPY'][p['index']]['close_t'])}
    previous_close = cash

    def consume(e):
        nonlocal cash, realized, fees, slip, expense, state, expense_count
        month = datetime.fromtimestamp(e['t'], timezone.utc).strftime('%Y-%m')
        if e['kind'] == 'state':
            assert e['previous'] == state and state != 'DEAD'
            state = e['state']; return
        if e['kind'] == 'expense':
            near(e['amount'], a['monthly_opex_thb']/fx)
            expense_count += 1; cash -= e['amount']; realized -= e['amount']; expense += e['amount']
            realized_monthly[month] -= e['amount']*fx
            return
        assert e['kind'] == 'trade'
        key = e['key']; delta = e['delta']; r, field = quotes[key][e['t']]
        price = r[field]; fill = price*(1+a['slip'] if delta > 0 else 1-a['slip'])
        fee = round(abs(delta)*fill*a['fee'], 2)
        near(e['reference'], price); near(e['fill'], fill); near(e['fee'], fee)
        if delta > 0: assert state in ('ACTIVE', 'RECOVERY')
        old = positions.get(key, dict(q=0., entry=fill)); q = old['q']; entry = old['entry']
        assert q+delta >= -1e-7
        gain = min(q, -delta)*(fill-entry) if delta < 0 else 0.
        near(gain, e['realized_before_fee'])
        cash -= delta*fill+fee; realized += gain-fee; fees += fee
        slip += abs(delta)*abs(fill-price); realized_monthly[month] += (gain-fee)*fx
        assert cash >= -1e-5
        qty = q+delta
        if abs(qty) < 1e-7: positions.pop(key, None)
        else:
            if delta > 0: entry = (q*entry+delta*fill)/qty
            positions[key] = dict(q=qty, entry=entry)
        participation.append(dict(t=e['t'], symbol=key[4:],
            fraction=abs(delta)*price/plans_by_t[e['t']]['adv20'][key[4:]]))

    for point in result['trace']:
        t = point['t']; assert cursor <= point['event_cursor'] <= len(events)
        while cursor < point['event_cursor']:
            assert events[cursor]['t'] <= t
            consume(events[cursor]); cursor += 1
            snapshots[cursor] = (cash, copy.deepcopy(positions), expense_count)
        near(point['cash'], cash); assert set(positions) == set(point['positions'])
        for k, p in positions.items():
            for field in ('q', 'entry'): near(point['positions'][k][field], p[field], 1e-7)
        equity = cash; low = cash
        for k, p in positions.items():
            r, field = quotes[k][t]; equity += p['q']*r[field]
            low += p['q']*r['l']*(1-a['slip'])-round(p['q']*r['l']*(1-a['slip'])*a['fee'], 2)
        if point['phase'] != 'close_before_settlement': low = equity
        prior_peak = peak; peak = max(peak, equity); loss = max(0., peak-equity)
        gap = max(loss, prior_peak-low, 0.)
        dd = max(dd, loss); adverse = max(adverse, gap)
        dd_pct = max(dd_pct, 100*loss/peak)
        adverse_pct = max(adverse_pct, 100*loss/peak, 100*max(0., prior_peak-low)/prior_peak)
        if gap >= limit/fx: hard = True; assert state == 'DEAD'
        if hard: assert state == 'DEAD'
        if state in ('ACTIVE', 'RECOVERY'):
            assert previous_close-equity < min(.02*previous_close, .2*limit/fx)+1e-7
            if state == 'ACTIVE': assert loss < .8*limit/fx+1e-7
        for key, value in [('equity', equity*fx), ('realized', realized*fx), ('peak', peak*fx),
                           ('floor', peak*fx-limit), ('prior_peak', prior_peak*fx),
                           ('observed_dd', dd*fx), ('adverse_dd', adverse*fx)]: near(point[key], value)
        near(point['expense_reserve'], max(0, cfg['planned_months']-expense_count)*a['monthly_opex_thb'])
        assert point['state'] == state
        for key, price in point['prices'].items():
            r, field = quotes[key][t]; near(price, r[field])
            if point['worst'] is not None: near(point['worst'][key], r['l'])
        if point['phase'] == 'close_after_settlement':
            month = datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m')
            month_close[month] = equity*fx; previous_close = equity
    assert cursor == len(events) and not positions
    m = result['metrics']
    for value, key in [(cash*fx, 'final'), (realized*fx, 'pnl'), (fees*fx, 'fees'),
                       (slip*fx, 'slippage'), (expense*fx, 'opex'), (dd*fx, 'close_dd'),
                       (adverse*fx, 'adverse_dd'), (dd_pct, 'close_dd_pct'), (adverse_pct, 'adverse_dd_pct')]:
        near(value, m[key])
    assert hard == m['hard_halt']
    assert m['risk_pass'] == (max(dd, adverse)*fx <= limit+1e-5 and max(dd_pct, adverse_pct) <= pct_limit+1e-9)
    previous = a['capital']; assert len(result['monthly']) == expense_count == m['months']
    for row in result['monthly']:
        near(row['pnl'], month_close[row['month']]-previous)
        near(row['realized'], realized_monthly[row['month']]); previous = month_close[row['month']]
        if c['mode'] == 'monthly': near(row['pnl'], row['realized'])
    near(sum(r['pnl'] for r in result['monthly']), m['pnl'])
    near(sum(r['realized'] for r in result['monthly']), m['pnl'])
    near(m['average_monthly'], m['pnl']/m['months'])
    assert m['hits'] == sum(r['pnl'] >= 250_000 and r['realized'] >= 250_000 for r in result['monthly'])
    assert m['equity_hits'] == sum(r['pnl'] >= 250_000 for r in result['monthly'])
    assert m['losing_months'] == sum(r['pnl'] < 0 for r in result['monthly'])
    max_part = max((r['fraction'] for r in participation), default=0.)
    near(max_part, result['capacity']['max_participation'], 1e-10)
    assert m['capacity_pass'] == (max_part <= .01)
    expected_violations = [p for p in participation if p['fraction'] > .01]
    assert len(expected_violations) == len(result['capacity']['violations'])
    for expected, actual in zip(expected_violations, result['capacity']['violations']):
        assert expected['t'] == actual['t'] and expected['symbol'] == actual['symbol']
        near(expected['fraction'], actual['fraction'], 1e-10)

    stress = {kind: {str(d): 0. for d in drops} for kind, drops in
              [('gap_stress', (10, 20, 50, 100)), ('risky_gap_stress', (10, 20))]}
    for d in result['decisions']:
        bc, bp, bn = snapshots[d['event_start']]; ac, ap, an = snapshots[d['event_end']]
        def value(cash, ps): return cash+sum(p['q']*quotes[k][d['t']][0]['o'] for k, p in ps.items())
        before, after = value(bc, bp), value(ac, ap); gross = after-ac
        risky = sum(p['q']*quotes[k][d['t']][0]['o'] for k, p in ap.items() if k != 'etf:SGOV')
        reserve = max(0, cfg['planned_months']-an)*a['monthly_opex_thb']
        cap = max(0., min(.99*after*fx, after*fx-reserve-50_000))
        risk_cap = max(0., c['fraction']*after*fx)
        for key, val in [('before_equity', before*fx), ('after_equity', after*fx),
                         ('projected_cost', (before-after)*fx), ('gross', gross*fx), ('risky', risky*fx),
                         ('reserve', reserve), ('cap', cap), ('risky_cap', risk_cap)]: near(d[key], val)
        assert gross*fx <= cap+.002 and risky*fx <= risk_cap+.002
        plan = plans_by_t[d['t']]; assert d['weights'] == result['plans'][reference.index(plan)]['weights']
        target = {s: w*c['fraction'] for s, w in plan['weights'].items() if s != 'SGOV'}
        if c['rule'] != 'cash': target['SGOV'] = max(0., .99-sum(target.values()))
        assert set(target) == set(d['target'])
        for key, val in target.items(): near(val, d['target'][key], 1e-10)
        if not d['allow_increase']:
            assert all(p['q'] <= bp.get(k, {}).get('q', 0.)+1e-7 for k, p in ap.items())
        for kind, drops in stress.items():
            for drop in drops:
                val = ac
                for k, p in ap.items():
                    shocked = not (kind == 'risky_gap_stress' and k == 'etf:SGOV')
                    fill = quotes[k][d['t']][0]['o']*(1-int(drop)/100 if shocked else 1)*(1-a['slip'])
                    val += p['q']*fill-round(p['q']*fill*a['fee'], 2)
                drops[drop] = max(drops[drop], d['peak']-val*fx, 0.)
    for kind, drops in stress.items():
        for drop, value in drops.items(): near(value, result[kind][drop]['loss_thb'])
    return dict(events=len(events), marks=len(result['trace']), decisions=len(result['decisions']),
        months=m['months'], signal_days_independently_rebuilt=len(reference),
        cash_positions_costs_monthly_risk_reconciled=True, gap_snapshots_reconciled=True,
        prior_volume_capacity_reconciled=True)


def main():
    import argparse, gzip, json
    from run_capital_research import DEFAULT, CACHE, inputs, sha
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory', type=Path, default=DEFAULT); p.add_argument('--cache', type=Path, default=CACHE)
    args = p.parse_args(); data, meta, frozen = inputs(args.cache, args.directory)
    report = json.loads((args.directory/'report.json').read_text())
    assert report['data_sha256'] == meta['data_sha256']
    assert report['selection_sha256'] == sha((args.directory/'selection.json').read_bytes())
    raw = (args.directory/'selected-ledgers.json.gz').read_bytes()
    assert report['ledger_sha256'] == sha(raw)
    checks = {}
    for key, result in json.loads(gzip.decompress(raw)).items():
        checks[key] = audit(result, data)
        assert result['metrics'] == report['cases'][key]['metrics']
        assert result['monthly'] == report['cases'][key]['monthly']
    print(json.dumps(checks, indent=2))


if __name__ == '__main__': main()
