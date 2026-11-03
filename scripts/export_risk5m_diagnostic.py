#!/usr/bin/env python3
"""Export an explicitly post-hoc candidate without changing frozen selection."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
from run_risk5m_research import DEFAULT, contract, engine
from quant_core.capital_research import CapitalBudget, grid
from quant_core.capital_liquidity_research import simulate
from validate_capital_liquidity_research import audit


def export(out, cache):
    data, meta, _ = engine.inputs(cache, out); contract(out)
    report = engine.read(out/'report.json'); choice = engine.read(out/'selection.json')
    development = engine.read(out/'development.json')
    eligible = [k for k in choice['eligible'] if all(report['cases'][k+'-'+cost]['metrics']['risk_pass'] and
                report['cases'][k+'-'+cost]['metrics']['capacity_pass'] for cost in engine.COSTS)]
    ranked = sorted(eligible, key=lambda k: (-report['cases'][k+'-base']['metrics']['pnl'],
                    -report['cases'][k+'-double_cost']['metrics']['pnl'], k))
    if not ranked: raise ValueError('No candidate passes both periods at both costs')
    key = ranked[0]; candidate = next(c for c in grid() if c.id == key); ledgers = {}; checks = {}
    for cost in engine.COSTS:
        full_key = key+'-'+cost; summary = report['cases'][full_key]; cfg = summary['config']
        result = simulate(data, candidate, CapitalBudget(**cfg['budget']), cfg['start'], cfg['end'], cfg['planned_months'])
        if engine.sha(engine.packed(result)) != report['checks'][full_key]['ledger_sha256']:
            raise ValueError('Recreated ledger differs from the original run')
        checks[cost] = audit(result, data); ledgers[full_key] = result
    raw = engine.packed(ledgers)
    record = dict(candidate=key, selection_is_posthoc=True, replaces_frozen_selection=False,
        frozen_selected=report['selected'], eligible_count=len(eligible),
        criterion='Among development-eligible cases that pass 2026 risk/capacity at both costs, rank 2026 base profit, stress profit, ID',
        report_sha256=engine.sha((out/'report.json').read_bytes()), selection_sha256=engine.sha((out/'selection.json').read_bytes()),
        development_sha256=engine.sha((out/'development.json').read_bytes()), data_sha256=meta['data_sha256'],
        ledger_sha256=engine.sha(raw), development=development['cases'][key],
        diagnostic={cost:report['cases'][key+'-'+cost] for cost in engine.COSTS}, checks=checks)
    destination = out/'posthoc-candidate.json'; ledger_path = out/'posthoc-ledgers.json.gz'
    if destination.exists() or ledger_path.exists():
        if not destination.exists() or not ledger_path.exists() or engine.read(destination) != record or ledger_path.read_bytes() != raw:
            raise ValueError('Preserve existing diagnostic evidence; export differs')
    else:
        ledger_path.write_bytes(raw); engine.write(destination, record)
    print(key, 'post-hoc only; original selection unchanged')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory', type=Path, default=DEFAULT); p.add_argument('--cache', type=Path, default=engine.CACHE)
    args = p.parse_args(); export(args.directory, args.cache)
