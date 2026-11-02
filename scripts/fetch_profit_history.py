#!/usr/bin/env python3
"""Public, checksummed 2021–2025 crypto data. No broker keys or trading API."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from fetch_dream_team_history import get

BASE = 'https://data.binance.vision/data/futures/um/monthly/'
START = int(datetime(2021, 1, 1, tzinfo=timezone.utc).timestamp())
END = int(datetime(2026, 1, 1, tzinfo=timezone.utc).timestamp())
STEP = 4 * 3600


def seconds(value):
    value = int(value)
    return value // (1_000_000 if value >= 100_000_000_000_000 else 1000)


def archive(cache, symbol, kind, year, month, day=None):
    if kind == 'funding':
        name = f'{symbol}-fundingRate-{year}-{month:02}.zip'
        path = f'fundingRate/{symbol}/{name}'
    else:
        date = f'{year}-{month:02}' + (f'-{day:02}' if day is not None else '')
        name = f'{symbol}-4h-{date}.zip'
        folder = 'klines' if kind == 'trade' else 'markPriceKlines'
        path = f'{folder}/{symbol}/4h/{name}'
    url = (BASE.replace('/monthly/', '/daily/') if day is not None else BASE) + path
    target = cache / 'archives' / f'{kind}-{name}'
    checksum = target.with_suffix('.checksum')
    if not checksum.exists():
        checksum.write_bytes(get(url + '.CHECKSUM').content)
    expected = checksum.read_text().split()[0]
    if not target.exists():
        target.write_bytes(get(url).content)
    raw = target.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected:
        raise ValueError('Checksum mismatch: ' + url)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows = list(csv.reader(io.StringIO(z.read(name.replace('.zip', '.csv')).decode())))
    if rows and not rows[0][0].isdigit():
        rows = rows[1:]
    parsed = []
    for r in rows:
        stamp = seconds(r[0])
        if kind == 'funding':
            hours, rate = map(float, r[1:3])
            if not math.isfinite(rate) or hours != 8:
                raise ValueError('Unexpected funding interval/rate: ' + url)
            parsed.append({'t': stamp, 'hours': hours, 'rate': rate})
        else:
            o, h, l, c, v = map(float, r[1:6])
            if not all(math.isfinite(x) for x in (o, h, l, c, v)) or not 0 < l <= min(o, c) <= max(o, c) <= h or v < 0:
                raise ValueError('Invalid OHLCV: ' + url)
            parsed.append({'t': stamp, 'o': o, 'h': h, 'l': l, 'c': c, 'v': v})
    return symbol, kind, parsed, {'url': url, 'checksum_url': url + '.CHECKSUM',
                                   'sha256': digest, 'rows': len(parsed)}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=Path.home() / '.vibe-trading/research/profit-target-2025')
    args = p.parse_args()
    (args.cache / 'archives').mkdir(parents=True, exist_ok=True)
    prices = {s: {k: [] for k in ('trade', 'mark', 'funding')} for s in ('BTCUSDT', 'ETHUSDT')}
    tasks = [(s, k, y, m) for s in prices for k in prices[s] for y in range(2021, 2026) for m in range(1, 13)]
    sources = []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for n, (s, k, rows, source) in enumerate(pool.map(lambda t: archive(args.cache, *t), tasks), 1):
            prices[s][k].extend(rows)
            sources.append(source)
            if n % 36 == 0:
                print(f'{n}/{len(tasks)} source archives verified', flush=True)
    coverage = {}
    supplements = []
    for s in prices:
        coverage[s] = {}
        for k, rows in prices[s].items():
            rows.sort(key=lambda r: r['t'])
            step = 8 * 3600 if k == 'funding' else STEP
            expected = set(range(START, END, step))
            missing = expected - {r['t'] for r in rows}
            # Some published monthly mark archives omit whole days. Retrieve real
            # daily source bars with their own checksums; never forward-fill.
            if missing and k != 'funding':
                by_time = {r['t']: r for r in rows}
                days = sorted({datetime.fromtimestamp(t, timezone.utc).date() for t in missing})
                for date in days:
                    _, _, extra, source = archive(args.cache, s, k, date.year, date.month, date.day)
                    sources.append(source)
                    for row in extra:
                        if row['t'] in by_time and by_time[row['t']] != row:
                            raise ValueError('Daily/monthly conflict: ' + source['url'])
                        by_time[row['t']] = row
                    supplements.append({'symbol': s, 'kind': k, 'date': date.isoformat(), 'url': source['url']})
                rows[:] = [by_time[t] for t in sorted(by_time)]
            if [r['t'] for r in rows] != list(range(START, END, step)):
                raise ValueError(f'Missing/duplicate/off-grid {s} {k}; stop research')
            coverage[s][k] = len(rows)
    raw = gzip.compress(json.dumps(prices, separators=(',', ':'), allow_nan=False).encode(), mtime=0)
    (args.cache / 'prices.json.gz').write_bytes(raw)
    manifest = {'created_at': datetime.now(timezone.utc).isoformat(), 'period_start': '2021-01-01',
                'period_end': '2025-12-31', 'data_sha256': hashlib.sha256(raw).hexdigest(),
                'coverage': coverage, 'sources': sources, 'daily_supplements': supplements,
                'protocol_sha256': hashlib.sha256((ROOT / 'docs/monthly-profit-research-protocol.md').read_bytes()).hexdigest()}
    (args.cache / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps({k: v for k, v in manifest.items() if k != 'sources'}, indent=2), flush=True)


if __name__ == '__main__':
    main()
