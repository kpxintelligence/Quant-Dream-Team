#!/usr/bin/env python3
"""Checksummed crypto + calendar-validated ETFs for diversified offline research."""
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
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
from fetch_dream_team_history import get
from fetch_profit_history import archive, seconds
from quant_core.profit_research import load_data

START = 1609459200  # 2021-01-01 UTC
END = 1790812800  # 2026-10-01 UTC; October archives have unfillable gaps.
ETF_SYMBOLS = ('SPY', 'QQQ', 'GLD', 'TLT', 'DBC', 'SGOV')


def spot_archive(cache, symbol, year, month, day=None):
    date = f'{year}-{month:02}' + (f'-{day:02}' if day is not None else '')
    name = f'{symbol}-4h-{date}.zip'
    cadence = 'daily' if day else 'monthly'
    url = f'https://data.binance.vision/data/spot/{cadence}/klines/{symbol}/4h/{name}'
    target = cache / 'archives' / ('spot-' + name)
    checksum = target.with_suffix('.checksum')
    if not checksum.exists():
        checksum.write_bytes(get(url + '.CHECKSUM').content)
    if not target.exists():
        target.write_bytes(get(url).content)
    raw = target.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != checksum.read_text().split()[0]:
        raise ValueError('Spot checksum mismatch')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        rows = list(csv.reader(io.StringIO(z.read(name.replace('.zip', '.csv')).decode())))
    parsed = []
    for r in rows:
        o, h, l, c, v = map(float, r[1:6])
        if not all(math.isfinite(x) for x in (o, h, l, c, v)) or not 0 < l <= min(o, c) <= max(o, c) <= h or v < 0:
            raise ValueError('Invalid spot OHLCV')
        parsed.append(dict(t=seconds(r[0]), o=o, h=h, l=l, c=c, v=v))
    return symbol, 'spot', parsed, dict(url=url, checksum_url=url + '.CHECKSUM', sha256=digest, rows=len(parsed))


def yahoo(cache, symbol, schedule):
    path = cache / f'yahoo-{symbol}.json'
    url = f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}'
    params = dict(period1=START, period2=END, interval='1d', events='div,splits')
    if not path.exists():
        path.write_bytes(get(url, params).content)
    raw = path.read_bytes()
    result = json.loads(raw)['chart']['result'][0]
    q = result['indicators']['quote'][0]
    adjusted = result['indicators']['adjclose'][0]['adjclose']
    from zoneinfo import ZoneInfo
    rows = []
    for i, t in enumerate(result['timestamp']):
        day = datetime.fromtimestamp(t, ZoneInfo('America/New_York')).date().isoformat()
        if day not in schedule:
            continue
        values = [q[k][i] for k in ('open', 'high', 'low', 'close', 'volume')] + [adjusted[i]]
        if any(v is None or not math.isfinite(v) for v in values):
            raise ValueError(f'Invalid ETF {symbol} {day}')
        o, h, l, c, v, adj = values
        if not 0 < l <= min(o, c) <= max(o, c) <= h or adj <= 0 or v < 0:
            raise ValueError('Invalid ETF OHLC')
        factor = adj / c
        rows.append(dict(date=day, open_t=schedule[day][0], close_t=schedule[day][1],
                         o=o*factor, h=h*factor, l=l*factor, c=adj, raw_close=c, v=v))
    if [r['date'] for r in rows] != list(schedule):
        raise ValueError(f'Incomplete or duplicate ETF sessions: {symbol}')
    return symbol, rows, dict(url=url, query=params, sha256=hashlib.sha256(raw).hexdigest(), rows=len(rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=Path.home()/'.vibe-trading/research/diversified-profit-2026')
    p.add_argument('--prior-cache', type=Path, default=Path.home()/'.vibe-trading/research/profit-target-2025')
    a = p.parse_args()
    (a.cache/'archives').mkdir(parents=True, exist_ok=True)
    crypto, prior = load_data(a.prior_cache)
    sources = list(prior['sources'])
    tasks = []
    for s in crypto:
        crypto[s]['spot'] = []
        tasks += [(s, 'spot', y, m) for y in range(2021, 2027) for m in range(1, 13) if y < 2026 or m <= 9]
        tasks += [(s, k, 2026, m) for k in ('trade', 'mark', 'funding') for m in range(1, 10)]
    def fetch(task):
        s, k, y, m = task
        return spot_archive(a.cache, s, y, m) if k == 'spot' else archive(a.cache, s, k, y, m)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for n, (s, k, rows, source) in enumerate(pool.map(fetch, tasks), 1):
            crypto[s][k].extend(rows)
            sources.append(source)
            if n % 40 == 0:
                print(f'{n}/{len(tasks)} new archives verified', flush=True)
    supplements = []
    for s, market in crypto.items():
        for k, rows in market.items():
            step = 28800 if k == 'funding' else 14400
            by_t = {r['t']: r for r in rows}
            if len(by_t) != len(rows):
                raise ValueError('Duplicate source rows')
            missing = set(range(START, END, step)) - set(by_t)
            if missing and k != 'funding':
                for day in sorted({datetime.fromtimestamp(t, timezone.utc).date() for t in missing}):
                    args = (a.cache, s, day.year, day.month, day.day)
                    _, _, extra, source = spot_archive(*args) if k == 'spot' else archive(a.cache, s, k, day.year, day.month, day.day)
                    sources.append(source); supplements.append(source['url'])
                    for row in extra:
                        if row['t'] in by_t and by_t[row['t']] != row:
                            raise ValueError('Daily/monthly conflict')
                        by_t[row['t']] = row
            market[k] = [by_t[t] for t in sorted(by_t)]
            if sorted(by_t) != list(range(START, END, step)):
                raise ValueError(f'Incomplete {s} {k}')
    import exchange_calendars as xc
    cal = xc.get_calendar('XNYS', start='2021-01-01', end='2026-09-30')
    schedule = {str(day.date()): (int(row['open'].timestamp()), int(row['close'].timestamp()))
                for day, row in cal.schedule.iterrows()}
    etfs = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        for s, rows, source in pool.map(lambda s: yahoo(a.cache, s, schedule), ETF_SYMBOLS):
            etfs[s] = rows; sources.append(source)
    bundle = dict(crypto=crypto, etf=etfs)
    raw = gzip.compress(json.dumps(bundle, separators=(',', ':'), allow_nan=False).encode(), mtime=0)
    (a.cache/'prices.json.gz').write_bytes(raw)
    meta = dict(created_at=datetime.now(timezone.utc).isoformat(), data_sha256=hashlib.sha256(raw).hexdigest(),
                start='2021-01-01', end='2026-09-30', sources=sources, new_daily_supplements=supplements,
                unavailable_holdout_month='2026-10: monthly trade/mark archives omit days; daily 2026-10-28 unavailable; 1h monthly also incomplete. Cutoff changed before performance calculations.',
                prior_crypto_data_sha256=prior['data_sha256'],
                coverage={s: {k: len(rows) for k, rows in v.items()} for s, v in crypto.items()},
                etf_sessions=len(schedule), calendar_version=xc.__version__,
                protocol_sha256=hashlib.sha256((ROOT/'docs/diversified-profit-protocol.md').read_bytes()).hexdigest())
    (a.cache/'manifest.json').write_text(json.dumps(meta, indent=2)+'\n')
    print(json.dumps({k:v for k,v in meta.items() if k != 'sources'}, indent=2), flush=True)


if __name__ == '__main__':
    main()
