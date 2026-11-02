#!/usr/bin/env python3
"""Rebuild frozen research selection, fills, funding, wallet and drawdowns."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from quant_core.profit_research import STEP, SYMBOLS, load_data


def close(actual, expected, tolerance=1e-6):
    if abs(actual - expected) > tolerance:
        raise AssertionError((actual, expected, tolerance))


def verify(report, selection, selection_raw, data, manifest):
    for path, digest in report['code_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest, path
    assert report['selection_sha256'] == hashlib.sha256(selection_raw).hexdigest()
    assert report['selection'] == selection
    assert report['dataset']['data_sha256'] == manifest['data_sha256'] == selection['data_sha256']
    assert report['code_sha256'] == selection['code_sha256']
    assert len(manifest['sources']) == 360 + len(manifest['daily_supplements'])
    trials = selection['training']
    assert len(trials) == len({r['id'] for r in trials}) == 36
    for row in trials:
        assert set(row['years']) == {'2022', '2023', '2024'}
        for year, m in row['years'].items():
            months = row['monthly'][year]
            assert [r['month'] for r in months] == [f'{year}-{n:02}' for n in range(1, 13)]
            close(sum(r['net_pnl_thb'] for r in months), m['net_pnl_thb'])
            assert sum(r['net_pnl_thb'] >= 250_000 for r in months) == m['months_target_hit']
            assert m['risk_pass'] == (m['max_adverse_drawdown_pct'] <= 10 and m['max_adverse_drawdown_thb'] <= 1_000_000 and not m['hard_halted'])
    def score(row):
        ms = list(row['years'].values())
        return (-sum(m['months_target_hit'] for m in ms), -min(m['net_pnl_thb'] for m in ms),
                -sum(m['net_pnl_thb'] for m in ms), row['id'])
    ranked = sorted(trials, key=score)
    eligible = [r for r in ranked if all(m['risk_pass'] for m in r['years'].values()) and sum(m['net_pnl_thb'] for m in r['years'].values()) > 0]
    assert selection['selected_id'] == (eligible[0]['id'] if eligible else 'CASH')
    assert selection['diagnostic_id'] == ranked[0]['id']
    assert selection['ranking'] == [r['id'] for r in ranked]
    assert selection['eligible_ids'] == [r['id'] for r in eligible]
    assert selection['frozen_at'] < report['created_at']
    cases = report['holdout']
    assert cases['selected']['candidate_id'] == selection['selected_id']
    assert cases['selected_cost_stress']['candidate_id'] == selection['selected_id']
    if 'diagnostic' in cases:
        assert cases['diagnostic']['candidate_id'] == selection['diagnostic_id']
    source = {s: {k: {r['t']: r for r in rows} for k, rows in value.items()} for s, value in data.items()}
    stamps = [r['t'] for r in data[SYMBOLS[0]]['trade']]
    indexes = {t: i for i, t in enumerate(stamps)}
    expected_stamps = [t for t in stamps if datetime.fromtimestamp(t, timezone.utc).year == 2025]
    checks = []
    for name, case in cases.items():
        a = case['assumptions']
        result = case['result']
        m = result['metrics']
        eq_fx = a['fx']
        cash = a['capital_thb'] / eq_fx
        peak = cash
        positions = {}
        event_map = defaultdict(list)
        for event in result['events']:
            assert event['t'] in expected_stamps
            event_map[event['t']].append(event)
        fees = slip = fund = expense = 0.
        max_dd = max_dd_usd = max_adverse_dd = max_adverse_usd = 0.
        prev_month_equity = cash
        previous_realized = 0.
        realized = 0.
        monthly = []
        trade_count = 0
        assert [r['t'] for r in result['bars']] == expected_stamps
        if name.endswith('cost_stress'):
            assert a['fee'] == a['slippage'] == .001
        else:
            assert a['fee'] == a['slippage'] == .0005

        def value(quotes, field):
            return cash + sum(p['q'] * p['side'] * (quotes[s][field] - p['entry']) for s, p in positions.items())

        for b in result['bars']:
            t = b['t']
            idx = indexes[t]
            mark = {s: source[s]['mark'][t] for s in SYMBOLS}
            trade = {s: source[s]['trade'][t] for s in SYMBOLS}
            events = event_map[t]
            actual_funding = [e for e in events if e['kind'] == 'funding']
            expected_funding = {s for s in positions if t in source[s]['funding']}
            assert {e['symbol'] for e in actual_funding} == expected_funding
            assert len(actual_funding) == len(expected_funding)
            assert all(e['kind'] == 'funding' for e in events[:len(actual_funding)])
            for e in actual_funding:
                s = e['symbol']
                p = positions[s]
                rate = source[s]['funding'][t]['rate']
                close(e['q'], p['q'])
                assert e['side'] == p['side']
                close(e['rate'], rate)
                close(e['mark'], mark[s]['o'])
                amount = -p['q'] * p['side'] * mark[s]['o'] * rate
                close(e['payment'], amount)
                cash += amount
                fund += amount
                realized += amount
            peak = max(peak, value(mark, 'o'))
            if case['candidate_id'] not in ('CASH', 'BTC_HOLD'):
                for s, p in positions.items():
                    rows = data[s]['trade']
                    atr = sum(max(rows[j]['h'] - rows[j]['l'], abs(rows[j]['h'] - rows[j-1]['c']),
                                  abs(rows[j]['l'] - rows[j-1]['c'])) for j in range(idx - 14, idx)) / 14
                    trail = rows[idx - 1]['c'] - p['side'] * a['stop_atr'] * atr
                    p['stop'] = max(p['stop'], trail) if p['side'] > 0 else min(p['stop'], trail)

            def execution(e):
                nonlocal cash, fees, slip, realized, trade_count
                s = e['symbol']
                qty = e['q']
                assert qty > 0
                close(qty * 1000, round(qty * 1000), 1e-5)
                kind = e['kind']
                ref = e['reference']
                side = e['side']
                if e['phase'] == 'open':
                    close(ref, trade[s]['o'])
                elif e['phase'] == 'close':
                    assert e['reason'] == 'year_end' and t == expected_stamps[-1]
                    close(ref, trade[s]['c'])
                else:
                    assert e['reason'] == 'stop'
                    close(ref, positions[s]['stop'])
                    assert trade[s]['l'] <= ref <= trade[s]['h']
                fill = ref * (1 + side * a['slippage'])
                fee = round(qty * fill * a['fee'], 2)
                close(fill, e['fill'])
                close(fee, e['fee'])
                fees += fee
                slip += qty * abs(fill - ref)
                if kind == 'entry':
                    assert s not in positions
                    before = value(mark, 'o')
                    if not e.get('benchmark'):
                        assert e['signal_bar_t'] == t - STEP
                        close(e['equity_before'], before)
                        assert e['planned_risk'] <= e['risk_budget'] + .0001
                        assert e['planned_risk'] + e['open_risk_before'] <= before * .02 + .0001
                        assert qty <= source[s]['trade'][t-STEP]['v'] * a['participation']
                    positions[s] = {'q': qty, 'side': side, 'entry': fill, 'stop': e['stop']}
                    cash -= fee
                    realized -= fee
                    if not e.get('benchmark'):
                        eq = value(mark, 'o')
                        assert qty * mark[s]['o'] <= eq * a['symbol_fraction'] + .1
                        assert sum(p['q'] * mark[k]['o'] for k, p in positions.items()) <= eq * a['gross_fraction'] + .1
                else:
                    p = positions[s]
                    assert side == -p['side'] and qty <= p['q'] + 1e-8
                    pnl = qty * p['side'] * (fill - p['entry'])
                    close(e['pnl_before_fee'], pnl)
                    cash += pnl - fee
                    realized += pnl - fee
                    trade_count += 1
                    if qty >= p['q'] - 1e-9:
                        del positions[s]
                    else:
                        p['q'] -= qty

            for e in events:
                if e.get('phase') == 'open':
                    execution(e)
            adverse = cash
            for s, p in positions.items():
                worst = mark[s]['l' if p['side'] > 0 else 'h']
                adverse += p['q'] * p['side'] * (worst - p['entry']) - p['q'] * worst * (a['fee'] + a['slippage'])
            close(adverse, b['adverse_usd'])
            adverse_loss = max(0, peak - adverse)
            max_adverse_usd = max(max_adverse_usd, adverse_loss)
            max_adverse_dd = max(max_adverse_dd, adverse_loss / peak * 100)
            for e in events:
                if e.get('phase') not in ('intrabar', 'close'):
                    continue
                if e['kind'] == 'expense':
                    expected = a['monthly_opex_thb'] / eq_fx
                    close(e['amount'], expected)
                    cash -= expected
                    expense += expected
                    realized -= expected
                else:
                    execution(e)
            eq = value(mark, 'c')
            close(b['cash_usd'], cash)
            close(b['equity_usd'], eq)
            peak = max(peak, eq)
            close(b['peak_usd'], peak)
            gross = sum(p['q'] * mark[s]['c'] for s, p in positions.items())
            close(b['gross_usd'], gross)
            assert set(b['positions']) == set(positions)
            for s, p in positions.items():
                for k, val in p.items():
                    close(b['positions'][s][k], val)
            loss = max(0, peak - eq)
            max_dd_usd = max(max_dd_usd, loss)
            max_dd = max(max_dd, loss / peak * 100)
            max_adverse_usd = max(max_adverse_usd, max_dd_usd)
            max_adverse_dd = max(max_adverse_dd, max_dd)
            month = datetime.fromtimestamp(t, timezone.utc).strftime('%Y-%m')
            if month != datetime.fromtimestamp(t + STEP, timezone.utc).strftime('%Y-%m'):
                pnl = (eq - prev_month_equity) * eq_fx
                realized_change = (realized - previous_realized) * eq_fx
                monthly.append({'month': month, 'net_pnl_thb': pnl, 'realized_net_thb': realized_change,
                                'unrealized_change_thb': pnl - realized_change})
                prev_month_equity, previous_realized = eq, realized
        assert not positions
        assert len(monthly) == 12
        for rebuilt, reported in zip(monthly, result['monthly']):
            assert rebuilt['month'] == reported['month']
            for k in ('net_pnl_thb', 'realized_net_thb', 'unrealized_change_thb'):
                close(rebuilt[k], reported[k], .001)
            assert reported['target_hit'] == (rebuilt['net_pnl_thb'] >= a['target_monthly_thb'])
        close(cash * eq_fx, m['final_thb'], .001)
        close(cash * eq_fx - a['capital_thb'], m['net_pnl_thb'], .001)
        close(realized * eq_fx, m['net_pnl_thb'], .001)
        close(fees * eq_fx, m['fees_thb'], .001)
        close(slip * eq_fx, m['slippage_thb'], .001)
        close(fund * eq_fx, m['funding_net_thb'], .001)
        close(expense * eq_fx, m['operating_expenses_thb'], .001)
        close(expense * eq_fx, 60_000)
        close(max_dd, m['max_close_drawdown_pct'])
        close(max_dd_usd * eq_fx, m['max_close_drawdown_thb'], .001)
        close(max_adverse_dd, m['max_adverse_drawdown_pct'])
        close(max_adverse_usd * eq_fx, m['max_adverse_drawdown_thb'], .001)
        hits = sum(r['net_pnl_thb'] >= a['target_monthly_thb'] for r in monthly)
        assert hits == m['months_target_hit']
        risk = max_adverse_dd <= a['max_drawdown_pct'] and max_adverse_usd * eq_fx <= a['max_drawdown_thb'] and not m['hard_halted']
        assert m['risk_pass'] == risk
        assert m['strict_target_pass'] == (hits == 12 and risk)
        assert m['annual_average_target_pass'] == (m['net_pnl_thb'] >= 12 * a['target_monthly_thb'] and risk)
        assert m['exit_fills'] == trade_count
        checks.append({'case': name, 'bars_rebuilt': len(result['bars']), 'events_rebuilt': len(result['events']),
                       'months_rebuilt': 12, 'funding_fills_fees_wallet_and_drawdowns_reconcile': True})
    return {'selection_rebuilt_from_training_only': True, 'fingerprints_match': True, 'cases': checks}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=Path.home() / '.vibe-trading/research/profit-target-2025')
    p.add_argument('--report', type=Path, default=ROOT / 'docs/reports/profit-target-2025/report.json')
    args = p.parse_args()
    data, manifest = load_data(args.cache)
    report = json.loads(args.report.read_text())
    selection_raw = args.report.with_name('selection.json').read_bytes()
    checks = verify(report, json.loads(selection_raw), selection_raw, data, manifest)
    checks['validator_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    args.report.with_name('validation.json').write_text(json.dumps(checks, indent=2) + '\n')
    print(json.dumps(checks, indent=2))


if __name__ == '__main__':
    main()
