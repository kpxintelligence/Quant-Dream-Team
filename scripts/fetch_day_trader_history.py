#!/usr/bin/env python3
"""Download a fixed public research snapshot. No keys, accounts or broker APIs.

Large monthly source files are temporary; retain only the six-symbol subset.
Raw data stays outside git. Validate and aggregate actual minute bars to 5m.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
from pathlib import Path
import tempfile

import exchange_calendars as xcals
import numpy as np
import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests

REVISION = 'ef1551b11d8ee3e35c7521cf36deee155b43e77d'
DATASET = 'ggaddam/OHLCV-1m'
SYMBOLS = ('AAPL', 'MSFT', 'NVDA', 'QQQ', 'SPY', 'TSLA')
MONTHS = [f'2023-{m:02d}' for m in (10, 11, 12)] + [f'2024-{m:02d}' for m in range(1, 13)]


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def fetch_month(month, cache):
    out = cache / (month + '.parquet')
    info = cache / (month + '.json')
    if out.exists() and info.exists():
        meta = json.loads(info.read_text())
        if meta['revision'] == REVISION and meta['subset_sha256'] == sha(out):
            print(month, 'cached', flush=True)
            return meta
        raise ValueError('Cache checksum mismatch: ' + str(out))
    url = f'https://huggingface.co/datasets/{DATASET}/resolve/{REVISION}/data/ohlcv_{month}.parquet?download=true'
    with tempfile.TemporaryDirectory(prefix='qdt-history-') as temp:
        source = Path(temp) / 'source.parquet'
        print(month, 'downloading public monthly archive', flush=True)
        with requests.get(url, stream=True, timeout=(30, 90)) as response:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError(f'Expected whole file, received HTTP {response.status_code}')
            with source.open('wb') as f:
                for chunk in response.iter_content(4 * 1024 * 1024):
                    f.write(chunk)
        digest = sha(source)
        parts = []
        for batch in pq.ParquetFile(source).iter_batches(batch_size=262144):
            selected = pc.filter(batch, pc.is_in(batch.column('ticker'), value_set=__import__('pyarrow').array(SYMBOLS)))
            if selected.num_rows:
                parts.append(selected.to_pandas())
        if not parts:
            raise ValueError('No requested symbols in ' + month)
        frame = pd.concat(parts, ignore_index=True).sort_values(['ticker', 'timestamp'])
        frame.to_parquet(out, index=False)
        meta = {'month': month, 'dataset': DATASET, 'revision': REVISION,
                'source_url': url, 'source_sha256': digest, 'source_bytes': source.stat().st_size,
                'subset_sha256': sha(out), 'subset_rows': len(frame),
                'symbols': sorted(frame.ticker.unique().tolist())}
        info.write_text(json.dumps(meta, indent=2) + '\n')
    print(month, 'ready', len(frame), 'minute rows', flush=True)
    return meta


def prepare(cache, manifest):
    calendar = xcals.get_calendar('XNYS', start='2023-10-01', end='2024-12-31')
    schedule = calendar.schedule.loc['2023-10-01':'2024-12-31']
    sessions = {str(day.date()): {'open': int(row['open'].timestamp()),
                                  'close': int(row['close'].timestamp())}
                for day, row in schedule.iterrows()}
    frame = pd.concat([pd.read_parquet(cache / (m + '.parquet')) for m in MONTHS], ignore_index=True)
    frame['timestamp'] = pd.to_datetime(frame.timestamp, utc=True)
    duplicate_count = int(frame.duplicated().sum())
    frame = frame.drop_duplicates()
    frame['day'] = frame.timestamp.dt.tz_convert('America/New_York').dt.strftime('%Y-%m-%d')
    frame['t'] = frame.timestamp.astype('int64') // 10**9
    opens = frame.day.map({d: s['open'] for d, s in sessions.items()})
    closes = frame.day.map({d: s['close'] for d, s in sessions.items()})
    frame = frame[(frame.t >= opens) & (frame.t < closes)].copy()
    # Quarantine ALL conflicting versions. Never choose the version with nicer P&L.
    conflicting = frame.duplicated(['ticker','timestamp'],keep=False)
    quarantine = frame[conflicting].copy()
    quarantine.to_csv(cache / 'quarantined-conflicts.csv',index=False)
    frame = frame[~conflicting].copy()
    vals = frame[['open', 'high', 'low', 'close', 'volume']]
    bad = (~np.isfinite(vals).all(axis=1) | (vals[['open','high','low','close']] <= 0).any(axis=1)
           | (frame.volume < 0) | (frame.low > frame[['open','close']].min(axis=1))
           | (frame.high < frame[['open','close']].max(axis=1)) | (frame.t % 60 != 0))
    if bad.any():
        raise ValueError('Invalid regular-session minute data: ' + frame.loc[bad].head().to_json())
    minute_path = cache / 'bars-1m.csv.gz'
    minute_bars = frame.rename(columns={'ticker':'symbol','open':'o','high':'h','low':'l','close':'c','volume':'v'})
    minute_bars['minutes'] = 1
    with minute_path.open('wb') as raw, gzip.GzipFile(fileobj=raw,mode='wb',mtime=0) as gz:
        gz.write(minute_bars[['day','symbol','t','o','h','l','c','v','minutes']].sort_values(['day','symbol','t']).to_csv(index=False).encode())
    frame['t'] = frame.t // 300 * 300
    bars = frame.sort_values('timestamp').groupby(['day','ticker','t'], sort=True).agg(
        o=('open','first'), h=('high','max'), l=('low','min'), c=('close','last'),
        v=('volume','sum'), minutes=('timestamp','nunique')).reset_index().rename(columns={'ticker':'symbol'})
    counts = bars.groupby(['day','symbol']).size().to_dict()
    thin = bars[bars.minutes<5].groupby(['day','symbol']).size().to_dict()
    minute_counts = minute_bars.groupby(['day','symbol']).size().to_dict()
    last_times = minute_bars.groupby(['day','symbol']).t.max().to_dict()
    coverage = []
    for day, s in sessions.items():
        expected = (s['close'] - s['open']) // 300
        for symbol in SYMBOLS:
            key = (day,symbol)
            coverage.append({'date': day, 'symbol': symbol, 'expected_5m': expected,
                             'observed_5m':int(counts.get(key,0)), 'incomplete_5m':int(thin.get(key,0)),
                             'missing_1m':expected*5-int(minute_counts.get(key,0)), 'missing_session':key not in counts,
                             'no_flat_by_quote':key in last_times and bool(last_times[key]<s['close']-300)})
        if not any((day,symbol) in counts for symbol in SYMBOLS):
            raise ValueError('Entire universe missing on ' + day)
    dest = cache / 'bars-5m.csv.gz'
    with dest.open('wb') as raw, gzip.GzipFile(fileobj=raw, mode='wb', mtime=0) as gz:
        gz.write(bars.to_csv(index=False).encode())
    pd.DataFrame(coverage).to_csv(cache / 'coverage.csv', index=False)
    metadata = {'dataset': DATASET, 'revision': REVISION, 'source_claim': 'Finnhub, community redistribution; independently unaudited',
                'calendar': 'XNYS', 'calendar_version': xcals.__version__, 'symbols': list(SYMBOLS),
                'sessions': sessions, 'sources': manifest, 'bars_sha256': sha(dest), 'bars': len(bars),
                'minute_bars_sha256':sha(minute_path),
                'quarantined_conflict_rows':len(quarantine),
                'quarantined_conflict_minutes':len(quarantine[['ticker','timestamp']].drop_duplicates()),
                'duplicates_identical_removed': duplicate_count, 'coverage': coverage,
                'complete_year': all(f'2024-{m:02d}' in MONTHS for m in range(1,13))}
    (cache / 'manifest.json').write_text(json.dumps(metadata, indent=2) + '\n')
    print('READY', dest, '5m bars', len(bars), 'sessions', len(sessions), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache', type=Path, default=Path.home() / '.vibe-trading/research/day-trader-2024')
    p.add_argument('--workers', type=int, choices=(1,2), default=2)
    a = p.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        manifests = list(pool.map(lambda month: fetch_month(month, a.cache), MONTHS))
    prepare(a.cache, manifests)


if __name__ == '__main__':
    main()
