#!/usr/bin/env python3
"""Prespecified capital study: freeze, develop, then diagnose already-seen 2026."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
from quant_core.capital_research import CapitalBudget, choose, grid, plans
from quant_core.capital_liquidity_research import simulate
from fetch_etf_history import CACHE, load
from validate_capital_liquidity_research import audit, rebuild_plans

DEFAULT = ROOT/'docs/reports/capital-50m-liquidity-2026'
COSTS = {'base': .0005, 'double_cost': .001}
FILES = ('quant_core/capital_liquidity_research.py', 'scripts/run_capital_liquidity_research.py',
    'scripts/validate_capital_liquidity_research.py', 'docs/capital-liquidity-research-protocol.md',
    'quant_core/capital_research.py', 'scripts/run_capital_research.py',
    'scripts/validate_capital_research.py', 'docs/capital-research-protocol.md',
    'quant_core/etf_research.py', 'quant_core/recovery_research.py',
    'quant_core/diversified_research.py', 'quant_core/kronos_research.py',
    'scripts/fetch_etf_history.py', 'scripts/fetch_dream_team_history.py', 'requirements/test.lock')


def sha(raw): return hashlib.sha256(raw).hexdigest()
def stamp(): return datetime.now(timezone.utc).isoformat()
def read(path): return json.loads(path.read_text())
def write(path, value): path.write_text(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False)+'\n')
def packed(value): return gzip.compress(json.dumps(value, separators=(',', ':'), allow_nan=False).encode(), mtime=0)
def fingerprints(): return {f: sha((ROOT/f).read_bytes()) for f in FILES}


def prepare(out, cache, loss):
    out.mkdir(parents=True, exist_ok=True)
    if (out/'frozen.json').exists(): raise ValueError('Preserve frozen evidence; use another directory')
    data, meta = load(cache)
    budget = CapitalBudget(loss_budget_thb=loss)
    frozen = dict(created_at=stamp(), code_sha256=fingerprints(), data_sha256=meta['data_sha256'],
        holding_adv_fraction=.009, predecessor_development_sha256=sha((ROOT/'docs/reports/capital-50m-2026/development.json').read_bytes()),
        budget=asdict(budget), grid=[asdict(c) for c in grid()], costs=COSTS,
        development='2022-01-01/2025-12-31 continuous 48 months',
        diagnostic='2026-01-01/2026-10-30 fresh capital, previously seen data',
        objective='Maximum net profit among risk-eligible candidates; no monthly income constraint',
        risk_basis='Absolute THB1m retained unless user explicitly changes it; no approval inferred from capital',
        status='Offline study; fixed USD/THB 35; no tax, FX hedge, withdrawals, live orders or new AI inference')
    write(out/'frozen.json', frozen); write(out/'input-manifest.json', meta)
    print(json.dumps(dict(frozen_at=frozen['created_at'], capital=budget.capital, loss_limit=loss,
                         candidates=len(grid()), data_sha256=meta['data_sha256'])), flush=True)


def inputs(cache, out):
    frozen = read(out/'frozen.json'); data, meta = load(cache)
    if frozen['code_sha256'] != fingerprints(): raise ValueError('Frozen code changed')
    if frozen['data_sha256'] != meta['data_sha256'] or read(out/'input-manifest.json') != meta:
        raise ValueError('Input evidence changed')
    if frozen['grid'] != [asdict(c) for c in grid()] or frozen['costs'] != COSTS:
        raise ValueError('Frozen search changed')
    return data, meta, frozen


def summary(result, daily=False):
    value = {k: result[k] for k in ('config', 'metrics', 'monthly', 'gap_stress', 'risky_gap_stress', 'capacity')}
    if daily:
        value['daily'] = [dict(date=datetime.fromtimestamp(p['t'], timezone.utc).date().isoformat(),
                               equity=p['equity'], state=p['state']) for p in result['trace']
                          if p['phase'] == 'close_after_settlement']
    return value


def run_cases(data, frozen, start, end, months, daily=False, retain=()):
    cases = {}; checks = {}; ledgers = {}; signals = {}; references = {}
    for candidate in grid():
        rule = candidate.rule
        if rule not in signals:
            signals[rule] = plans(data, rule, start, end)
            references[rule] = rebuild_plans(data, rule, start, end)
        cases[candidate.id] = {}
        for name, cost in COSTS.items():
            budget = CapitalBudget(**{**frozen['budget'], 'fee': cost, 'slip': cost})
            r = simulate(data, candidate, budget, start, end, months, signals[rule])
            full_key = candidate.id+'-'+name
            checks[full_key] = dict(**audit(r, data, references[rule]), ledger_sha256=sha(packed(r)))
            cases[candidate.id][name] = summary(r, daily)
            if candidate.id in retain: ledgers[full_key] = r
        m = cases[candidate.id]['base']['metrics']
        print(candidate.id, json.dumps({k: m[k] for k in ('pnl', 'adverse_dd', 'risk_pass', 'capacity_pass')}), flush=True)
    return cases, checks, ledgers


def develop(data, meta, frozen, out):
    if (out/'selection.json').exists(): raise ValueError('Development already frozen')
    training = {'etf': {s: [r for r in rs if r['date'] < '2026-01-01'] for s, rs in data['etf'].items()}}
    started = time.monotonic()
    cases, checks, _ = run_cases(training, frozen, '2022-01-01', '2025-12-31', 48)
    selection = choose(cases)
    write(out/'development.json', dict(cases=cases, checks=checks, seconds=time.monotonic()-started))
    write(out/'selection.json', dict(**selection, created_at=stamp(),
        development_sha256=sha((out/'development.json').read_bytes()), data_sha256=meta['data_sha256'],
        frozen_sha256=sha((out/'frozen.json').read_bytes())))
    print(json.dumps(selection), flush=True)


def evaluate(data, meta, frozen, out):
    if (out/'report.json').exists(): raise ValueError('Evaluation already recorded')
    selection = read(out/'selection.json'); development = read(out/'development.json')
    for name in ('development', 'frozen'):
        if selection[name+'_sha256'] != sha((out/(name+'.json')).read_bytes()):
            raise ValueError('Frozen selection changed')
    if selection['data_sha256'] != meta['data_sha256'] or choose(development['cases'])['selected'] != selection['selected']:
        raise ValueError('Selection does not reproduce')
    selected = selection['selected']; counterpart = selected.rsplit('-', 1)[0]+'-'+(
        'monthly' if selected.endswith('carry') else 'carry')
    retain = {selected, counterpart, 'sgov-0-carry', 'spy-99-carry', 'qqq-99-carry'}
    started = time.monotonic()
    paired, checks, ledgers = run_cases(data, frozen, '2026-01-01', '2026-10-30', 10, True, retain)
    eligible = [k for k, pair in paired.items() if all(r['metrics']['risk_pass'] and r['metrics']['capacity_pass']
                                                    for r in pair.values())]
    ranked = sorted(eligible, key=lambda k: (-paired[k]['base']['metrics']['pnl'],
                         -paired[k]['double_cost']['metrics']['pnl'], k))
    retrospective = ranked[0] if ranked else None
    # Preserve this ledger too, with no tuning, using exactly the frozen candidate.
    if retrospective and retrospective not in retain:
        c = next(c for c in grid() if c.id == retrospective)
        for name, cost in COSTS.items():
            r = simulate(data, c, CapitalBudget(**{**frozen['budget'], 'fee': cost, 'slip': cost}),
                         '2026-01-01', '2026-10-30', 10)
            key = c.id+'-'+name
            if sha(packed(r)) != checks[key]['ledger_sha256']: raise ValueError('Ledger replay differs')
            ledgers[key] = r
    raw = packed(ledgers); (out/'selected-ledgers.json.gz').write_bytes(raw)
    cases = {k+'-'+name: r for k, pair in paired.items() for name, r in pair.items()}
    report = dict(created_at=stamp(), selection_sha256=sha((out/'selection.json').read_bytes()),
        data_sha256=meta['data_sha256'], ledger_sha256=sha(raw), selected=selected, counterpart=counterpart,
        retrospective_best=retrospective, cases=cases, checks=checks, retained_ledgers=sorted(ledgers),
        seconds=time.monotonic()-started, period='2026-01-01/2026-10-30', capital=frozen['budget']['capital'],
        loss_budget_thb=frozen['budget']['loss_budget_thb'], no_withdrawals=True,
        status='Previously seen diagnostic, not out-of-sample proof or a live trading recommendation')
    write(out/'report.json', report)
    print(json.dumps({k: report[k] for k in ('selected', 'retrospective_best', 'capital', 'loss_budget_thb')}), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase', required=True, choices=('prepare', 'develop', 'evaluate'))
    p.add_argument('--directory', type=Path, default=DEFAULT); p.add_argument('--cache', type=Path, default=CACHE)
    p.add_argument('--loss-budget-thb', type=float, default=1_000_000,
                   help='Explicit simulation assumption; increasing this does not authorize live risk')
    args = p.parse_args()
    if args.phase == 'prepare': prepare(args.directory, args.cache, args.loss_budget_thb)
    else:
        data, meta, frozen = inputs(args.cache, args.directory)
        (develop if args.phase == 'develop' else evaluate)(data, meta, frozen, args.directory)


if __name__ == '__main__': main()
