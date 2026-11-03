#!/usr/bin/env python3
"""Rerun the unchanged ETF engine after the explicit THB5m simulated loss choice."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
import run_capital_liquidity_research as engine

DEFAULT = ROOT/'docs/reports/capital-50m-risk5m-2026'
BASELINE = ROOT/'docs/reports/capital-50m-liquidity-2026'
PROTOCOL = ROOT/'docs/capital-risk5m-protocol.md'


def contract(out):
    frozen = engine.read(out/'frozen.json'); c = engine.read(out/'study-contract.json')
    expected_budget = dict(engine.read(BASELINE/'frozen.json')['budget'], loss_budget_thb=5_000_000)
    if frozen['budget'] != expected_budget or c['capital_thb'] != 50_000_000 or c['loss_budget_thb'] != 5_000_000:
        raise ValueError('The authorized comparison changes only the simulated loss budget to THB5m')
    for key, path in [('frozen_sha256', out/'frozen.json'), ('protocol_sha256', PROTOCOL),
                      ('runner_sha256', Path(__file__)), ('baseline_report_sha256', BASELINE/'report.json')]:
        if c[key] != engine.sha(path.read_bytes()): raise ValueError('Comparison contract changed: '+key)
    baseline = engine.read(BASELINE/'frozen.json')
    for key in ('code_sha256', 'data_sha256', 'grid', 'costs', 'holding_adv_fraction'):
        if frozen[key] != baseline[key]: raise ValueError('Comparison changed more than the loss budget: '+key)
    return c


def prepare(out, cache):
    engine.prepare(out, cache, 5_000_000)
    engine.write(out/'study-contract.json', dict(created_at=engine.stamp(), capital_thb=50_000_000,
        loss_budget_thb=5_000_000, user_choice='5 ล้านบาท (10% ของทุนใหม่)',
        scope='Simulation only; no live orders or live-policy changes',
        frozen_sha256=engine.sha((out/'frozen.json').read_bytes()),
        protocol_sha256=engine.sha(PROTOCOL.read_bytes()), runner_sha256=engine.sha(Path(__file__).read_bytes()),
        baseline_directory=str(BASELINE.relative_to(ROOT)), baseline_report_sha256=engine.sha((BASELINE/'report.json').read_bytes())))
    contract(out)


def compare(out):
    c = contract(out); current = engine.read(out/'report.json'); old = engine.read(BASELINE/'report.json')
    if current['data_sha256'] != old['data_sha256'] or set(current['cases']) != set(old['cases']):
        raise ValueError('Cases or data differ across risk budgets')
    rows = {}
    fields = ('pnl', 'average_monthly', 'adverse_dd', 'risk_pass', 'capacity_pass', 'hard_halt',
              'pauses', 'resumes', 'losing_months', 'fees', 'slippage', 'opex')
    for key, result in current['cases'].items():
        before, after = old['cases'][key], result
        old_cfg = before['config']; new_cfg = after['config']
        if {**old_cfg['budget'], 'loss_budget_thb':5_000_000} != new_cfg['budget']:
            raise ValueError('Unexpected budget change')
        if {k:v for k,v in old_cfg.items() if k != 'budget'} != {k:v for k,v in new_cfg.items() if k != 'budget'}:
            raise ValueError('Unexpected strategy change')
        rows[key] = dict(old={k:before['metrics'][k] for k in fields}, new={k:after['metrics'][k] for k in fields},
                         profit_change=after['metrics']['pnl']-before['metrics']['pnl'])
    return dict(created_at=engine.stamp(), contract_sha256=engine.sha((out/'study-contract.json').read_bytes()),
        report_sha256=engine.sha((out/'report.json').read_bytes()), baseline_report_sha256=c['baseline_report_sha256'],
        baseline_directory=c['baseline_directory'], old_limit=old['loss_budget_thb'], new_limit=current['loss_budget_thb'],
        old_selected=old['selected'], new_selected=current['selected'], old_retro=old['retrospective_best'],
        new_retro=current['retrospective_best'], cases=rows)


def verify_comparison(out):
    actual = engine.read(out/'risk-comparison.json'); expected = compare(out)
    if {k:v for k,v in actual.items() if k != 'created_at'} != {k:v for k,v in expected.items() if k != 'created_at'}:
        raise ValueError('Risk comparison does not reproduce')
    return dict(compared_accounts=len(actual['cases']), contract_verified=True,
                only_budget_changed=True, old_selected=actual['old_selected'], new_selected=actual['new_selected'])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase', required=True, choices=('prepare', 'develop', 'evaluate', 'verify'))
    p.add_argument('--directory', type=Path, default=DEFAULT); p.add_argument('--cache', type=Path, default=engine.CACHE)
    args = p.parse_args()
    if args.phase == 'prepare': prepare(args.directory, args.cache); return
    data, meta, frozen = engine.inputs(args.cache, args.directory); contract(args.directory)
    if args.phase == 'develop': engine.develop(data, meta, frozen, args.directory)
    elif args.phase == 'evaluate':
        engine.evaluate(data, meta, frozen, args.directory)
        engine.write(args.directory/'risk-comparison.json', compare(args.directory))
    else:
        import json
        print(json.dumps(verify_comparison(args.directory), indent=2))


if __name__ == '__main__': main()
