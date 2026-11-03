#!/usr/bin/env python3
"""Extend the immutable ETF cache with complete sector/IWM/JEPI sessions."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
from quant_core.etf_research import EXTRA,UNIVERSE
from run_kronos_research import load as load_base

BASE=Path.home()/'.vibe-trading/research/recovery-risk-2026'
CACHE=Path.home()/'.vibe-trading/research/etf-strategies-2026'
DEFAULT=ROOT/'docs/reports/etf-strategies-2026'


def sha(raw):return hashlib.sha256(raw).hexdigest()
def write(path,value):path.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def stamp():return datetime.now(timezone.utc).isoformat()


def parse(raw,schedule):
    body=json.loads(raw)
    if body['chart'].get('error'):raise ValueError('Provider returned an error')
    result=body['chart']['result'][0]
    quote=result['indicators']['quote'][0];adjusted=result['indicators']['adjclose'][0]['adjclose']
    rows=[]
    for i,t in enumerate(result['timestamp']):
        day=datetime.fromtimestamp(t,ZoneInfo('America/New_York')).date().isoformat()
        if day<min(schedule) or day>max(schedule):continue
        if day not in schedule:raise ValueError('Unexpected non-session bar')
        values=[quote[k][i] for k in ('open','high','low','close','volume')]+[adjusted[i]]
        if any(v is None or not math.isfinite(v) for v in values):raise ValueError('Invalid source OHLCV')
        o,h,l,c,v,adj=values
        if not 0<l<=min(o,c)<=max(o,c)<=h or adj<=0 or v<0:raise ValueError('Invalid source OHLCV')
        factor=adj/c
        rows.append(dict(date=day,open_t=schedule[day][0],close_t=schedule[day][1],
                         o=o*factor,h=h*factor,l=l*factor,c=adj,raw_close=c,v=v))
    if [r['date'] for r in rows]!=list(schedule):raise ValueError('Incomplete, duplicate or unsorted source sessions')
    return rows


def validate(data,expected_dates):
    if set(data['etf'])!=set(UNIVERSE):raise ValueError('Unexpected ETF universe')
    ref=data['etf']['SPY'];roundoff=[]
    for symbol,rows in data['etf'].items():
        if [r['date'] for r in rows]!=expected_dates:raise ValueError('Incomplete or misaligned ETF: '+symbol)
        for a,b in zip(rows,ref):
            if (a['open_t'],a['close_t'])!=(b['open_t'],b['close_t']):raise ValueError('Session times differ')
            values=[a[k] for k in ('o','h','l','c','v')]
            tolerance=max(abs(a[k]) for k in ('o','h','l','c'))*1e-12
            if not all(math.isfinite(v) for v in values) or min(a[k] for k in ('o','h','l','c'))<=0 or a['l']>min(a['o'],a['c'])+tolerance or a['h']<max(a['o'],a['c'])-tolerance or a['v']<0:
                raise ValueError('Invalid adjusted OHLCV')
            if a['l']>min(a['o'],a['c']) or a['h']<max(a['o'],a['c']):
                roundoff.append(dict(symbol=symbol,date=a['date'],absolute_error=max(a['l']-min(a['o'],a['c']),max(a['o'],a['c'])-a['h'])))
    return roundoff


def load(cache):
    meta=json.loads((cache/'manifest.json').read_text());raw=(cache/'prices.json.gz').read_bytes()
    if sha(raw)!=meta['data_sha256']:raise ValueError('Dataset hash changed')
    data=json.loads(gzip.decompress(raw));validate(data,meta['dates'])
    return data,meta


def fetch(cache,out):
    from fetch_dream_team_history import get
    from run_etf_research import check_freeze
    frozen=check_freeze(out)
    freeze_hash=sha((out/'frozen.json').read_bytes())
    base,base_meta=load_base(BASE)
    if base_meta['data_sha256']!=frozen['base_data_sha256']:raise ValueError('Base data changed')
    cache.mkdir(parents=True,exist_ok=True)
    if (cache/'manifest.json').exists():raise ValueError('Keep existing data evidence; choose a new cache')
    import exchange_calendars as xc
    cal=xc.get_calendar('XNYS',start='2021-01-01',end='2026-10-30')
    schedule={str(day.date()):(int(r['open'].timestamp()),int(r['close'].timestamp())) for day,r in cal.schedule.iterrows()}
    if [r['date'] for r in base['etf']['SPY']]!=list(schedule):raise ValueError('Base calendar differs from XNYS')
    def one(symbol):
        url=f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}'
        params=dict(period1=1609459200,period2=1793404800,interval='1d',events='div,splits')
        path=cache/f'yahoo-{symbol}.json';proof=cache/f'yahoo-{symbol}-provenance.json'
        if not path.exists():
            at=stamp();raw=get(url,params).content
            path.write_bytes(raw)
            write(proof,dict(fetched_at=at,frozen_sha256=freeze_hash,sha256=sha(raw)))
        raw=path.read_bytes();provenance=json.loads(proof.read_text())
        if provenance['frozen_sha256']!=freeze_hash or provenance['sha256']!=sha(raw) or provenance['fetched_at']<frozen['frozen_at']:
            raise ValueError('Source provenance changed')
        rows=parse(raw,schedule)
        print(symbol,len(rows),'sessions verified',flush=True)
        return symbol,rows,dict(symbol=symbol,url=url,query=params,rows=len(rows),**provenance)
    data={'etf':dict(base['etf'])};sources=[]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for symbol,rows,source in pool.map(one,EXTRA):
            data['etf'][symbol]=rows;sources.append(source)
    roundoff=validate(data,list(schedule))
    raw=gzip.compress(json.dumps(data,separators=(',',':'),allow_nan=False).encode(),mtime=0)
    (cache/'prices.json.gz').write_bytes(raw)
    manifest=dict(created_at=stamp(),frozen_sha256=freeze_hash,data_sha256=sha(raw),
                  base_data_sha256=base_meta['data_sha256'],dates=list(schedule),sources=sources,
                  inherited_symbols=list(base['etf']),new_symbols=list(EXTRA),calendar_version=xc.__version__,
                  ohlc_relative_tolerance=1e-12,roundoff_rows=roundoff,
                  units='Adjusted total-return units; not actual share/distribution ledger')
    write(cache/'manifest.json',manifest)
    write(out/'input-manifest.json',manifest)
    print(json.dumps(dict(symbols=len(data['etf']),sessions=len(schedule),data_sha256=sha(raw))))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=CACHE);p.add_argument('--directory',type=Path,default=DEFAULT)
    a=p.parse_args();fetch(a.cache,a.directory)
