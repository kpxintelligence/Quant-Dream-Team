#!/usr/bin/env python3
"""Append ETF-only October after policy freeze; bridge adjusted prices to old data."""
import argparse
from datetime import datetime, timezone
import gzip
import json
import math
from pathlib import Path
import sys
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
from fetch_dream_team_history import get
from run_recovery_research import DEFAULT_OUTPUT, digest, load_selection, pack, write
from quant_core.diversified_research import ETFS, load_bundle


def bridge_rows(old, new):
    prior={r['date']:r for r in old}
    overlap=[r for r in new if r['date']<='2026-09-30']
    expected=[r['date'] for r in old if r['date']>='2026-09-01']
    if [r['date'] for r in overlap]!=expected:
        raise ValueError('Missing adjustment-bridge overlap')
    anchor=next(r for r in overlap if r['date']=='2026-09-30')
    bridge=prior['2026-09-30']['c']/anchor['c']
    max_error=0.
    for row in overlap:
        previous=prior[row['date']]
        if abs(row['raw_close']/previous['raw_close']-1)>1e-7:
            raise ValueError('Raw historical close revised; do not silently replace the snapshot')
        error=abs(row['c']*bridge/previous['c']-1)
        max_error=max(max_error,error)
        if error>2e-6:
            raise ValueError('Adjusted-price overlap is not a constant rescaling')
    appended=[]
    for row in new:
        if row['date']>'2026-09-30':
            appended.append(dict(row,**{k:row[k]*bridge for k in ('o','h','l','c')}))
    return old+appended,dict(scale=bridge,max_overlap_relative_error=max_error,overlap_sessions=len(overlap),new_sessions=len(appended))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--base-cache',type=Path,default=Path.home()/'.vibe-trading/research/diversified-profit-2026')
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/recovery-risk-2026')
    p.add_argument('--selection-dir',type=Path,default=DEFAULT_OUTPUT)
    a=p.parse_args();a.cache.mkdir(parents=True,exist_ok=True)
    data,meta=load_bundle(a.base_cache)
    selection=load_selection(a.selection_dir,meta)
    selection_hash=digest((a.selection_dir/'selection.json').read_bytes())
    if (a.cache/'manifest.json').exists():
        raise ValueError('Preserve downloaded evidence; use a new cache to refresh')
    import exchange_calendars as xc
    cal=xc.get_calendar('XNYS',start='2026-09-01',end='2026-10-31')
    schedule={str(day.date()):(int(r['open'].timestamp()),int(r['close'].timestamp())) for day,r in cal.schedule.iterrows()}
    result={'etf':{}};sources=[];bridges={}
    for symbol in ETFS:
        url=f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}'
        query=dict(period1=1788220800,period2=1793491200,interval='1d',events='div,splits')
        path=a.cache/f'yahoo-{symbol}.json';stamp_path=a.cache/f'yahoo-{symbol}-provenance.json'
        if not path.exists():
            fetched_at=datetime.now(timezone.utc).isoformat()
            raw=get(url,query).content
            path.write_bytes(raw)
            write(stamp_path,dict(fetched_at=fetched_at,selection_sha256=selection_hash,sha256=digest(raw)))
        raw=path.read_bytes();provenance=json.loads(stamp_path.read_text())
        if (provenance['selection_sha256']!=selection_hash or provenance['sha256']!=digest(raw)
                or provenance['fetched_at']<selection['frozen_at']):
            raise ValueError('Source predates freeze or has changed')
        body=json.loads(raw)['chart']['result'][0]
        q=body['indicators']['quote'][0];adj=body['indicators']['adjclose'][0]['adjclose']
        rows=[]
        for i,t in enumerate(body['timestamp']):
            day=datetime.fromtimestamp(t,ZoneInfo('America/New_York')).date().isoformat()
            if day not in schedule:continue
            vals=[q[k][i] for k in ('open','high','low','close','volume')]+[adj[i]]
            if any(v is None or not math.isfinite(v) for v in vals):raise ValueError('Invalid Yahoo bar')
            o,h,l,c,v,adjusted=vals
            if not 0<l<=min(o,c)<=max(o,c)<=h or adjusted<=0 or v<0:raise ValueError('Invalid OHLCV')
            factor=adjusted/c
            rows.append(dict(date=day,open_t=schedule[day][0],close_t=schedule[day][1],
                             o=o*factor,h=h*factor,l=l*factor,c=adjusted,raw_close=c,v=v))
        if [r['date'] for r in rows]!=list(schedule):raise ValueError(f'Incomplete ETF calendar: {symbol}')
        result['etf'][symbol],bridges[symbol]=bridge_rows(data['etf'][symbol],rows)
        sources.append(dict(url=url,query=query,**provenance))
        print(symbol,json.dumps(bridges[symbol]),flush=True)
    dataset_hash=pack(a.cache/'prices.json.gz',result)
    manifest=dict(created_at=datetime.now(timezone.utc).isoformat(),selection_sha256=selection_hash,
                  data_sha256=dataset_hash,base_data_sha256=meta['data_sha256'],sources=sources,bridges=bridges,
                  start='2021-01-01',end='2026-10-30',calendar_version=xc.__version__,
                  new_dates=[d for d in schedule if d>'2026-09-30'],scope='ETF only; no crypto gap filling')
    write(a.cache/'manifest.json',manifest)


if __name__=='__main__':main()
