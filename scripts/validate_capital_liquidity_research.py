#!/usr/bin/env python3
"""Replay the ledger and independently reconstruct liquidity-clipped quantities."""
from pathlib import Path
import math
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'scripts')]
from validate_capital_research import audit as audit_capital, near, rebuild_plans


def audit(result, data, reference=None):
    checks = audit_capital(result, data, reference)
    cfg = result['config']; fraction = cfg['holding_adv_fraction']; assert fraction == .009
    rows = {r['open_t']: i for i, r in enumerate(data['etf']['SPY'])}
    events = result['events']; positions = {}; cursor = 0
    for d in result['decisions']:
        while cursor < d['event_start']:
            e = events[cursor]; cursor += 1
            if e['kind'] == 'trade':
                positions[e['key']] = positions.get(e['key'], 0.)+e['delta']
                if abs(positions[e['key']]) < 1e-7: positions.pop(e['key'])
        i = rows[d['t']]; budget = cfg['budget']; equity = d['before_equity']/budget['fx']
        original = {k: q for k, q in positions.items()}
        desired = ({'etf:'+s: equity*w/data['etf'][s][i]['o'] for s, w in d['target'].items()}
                   if d['allow_increase'] else original)
        for k, q in desired.items():
            s = k[4:]; price = data['etf'][s][i]['o']
            adv = sum(r['raw_close']*r['v'] for r in data['etf'][s][i-20:i])/20
            desired[k] = math.floor(min(q, fraction*adv/price)*d['scale']*1e8)/1e8
        assert 0 <= d['scale'] <= 1
        while cursor < d['event_end']:
            e = events[cursor]; cursor += 1; assert e['kind'] == 'trade'
            positions[e['key']] = positions.get(e['key'], 0.)+e['delta']
            if abs(positions[e['key']]) < 1e-7: positions.pop(e['key'])
        for k in set(positions) | set(desired): near(positions.get(k, 0.), desired.get(k, 0.), 1e-7)
    checks['liquidity_capped_quantities_rebuilt'] = len(result['decisions'])
    return checks


def main():
    import argparse, gzip, json
    from run_capital_liquidity_research import DEFAULT, CACHE, inputs, sha
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory', type=Path, default=DEFAULT); p.add_argument('--cache', type=Path, default=CACHE)
    args = p.parse_args(); data, meta, frozen = inputs(args.cache, args.directory)
    report = json.loads((args.directory/'report.json').read_text())
    assert report['data_sha256'] == meta['data_sha256']
    assert report['selection_sha256'] == sha((args.directory/'selection.json').read_bytes())
    raw = (args.directory/'selected-ledgers.json.gz').read_bytes(); assert report['ledger_sha256'] == sha(raw)
    checks = {}
    for key, result in json.loads(gzip.decompress(raw)).items():
        checks[key] = audit(result, data)
        assert result['metrics'] == report['cases'][key]['metrics']
        assert result['monthly'] == report['cases'][key]['monthly']
    print(json.dumps(checks, indent=2))


if __name__ == '__main__': main()
