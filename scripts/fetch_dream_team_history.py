#!/usr/bin/env python3
"""Fetch public 2024 Dream Team research inputs; no broker credentials or orders."""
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
import time
import zipfile
from zoneinfo import ZoneInfo

import requests

ROOT=Path(__file__).resolve().parents[1]
START=1704067200
END=1735689600
BASE='https://data.binance.vision/data/'


def get(url,params=None):
    for attempt in range(3):
        try:
            r=requests.get(url,params=params,headers={'User-Agent':'QuantDreamTeam research/1'},timeout=30)
            r.raise_for_status()
            return r
        except requests.RequestException:
            if attempt==2: raise
            time.sleep(attempt+1)


def archive(cache,kind,month):
    if kind=='funding':
        name=f'BTCUSDT-fundingRate-2024-{month:02}.zip'
        path=f'futures/um/monthly/fundingRate/BTCUSDT/{name}'
    else:
        name=f'BTCUSDT-1h-2024-{month:02}.zip'
        folder={'spot':'spot/monthly/klines','perp':'futures/um/monthly/klines',
                'mark':'futures/um/monthly/markPriceKlines'}[kind]
        path=f'{folder}/BTCUSDT/1h/{name}'
    url=BASE+path
    target=cache/'archives'/f'{kind}-{name}'
    checksum=target.with_suffix('.checksum')
    if not checksum.exists(): checksum.write_bytes(get(url+'.CHECKSUM').content)
    expected=checksum.read_text().split()[0]
    if not target.exists(): target.write_bytes(get(url).content)
    data=target.read_bytes()
    digest=hashlib.sha256(data).hexdigest()
    if digest!=expected: raise ValueError('Archive checksum mismatch: '+url)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        rows=list(csv.reader(io.StringIO(z.read(name.replace('.zip','.csv')).decode())))
    if not rows[0][0].isdigit(): rows=rows[1:]
    return kind,rows,{'url':url,'sha256':digest,'rows':len(rows),'checksum_url':url+'.CHECKSUM'}


def validate_candles(rows):
    result=[]
    for r in rows:
        t=int(r[0])//1000
        o,h,l,c,v=map(float,r[1:6])
        if not all(math.isfinite(x) for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
            raise ValueError('Invalid OHLCV')
        result.append({'t':t,'o':o,'h':h,'l':l,'c':c,'v':v})
    result.sort(key=lambda r:r['t'])
    if [r['t'] for r in result]!=list(range(START,END,3600)):
        raise ValueError('Missing, duplicate or off-grid hourly candle')
    return result


def yahoo(cache,symbol,trading_dates):
    target=cache/f'yahoo-{symbol.replace("^","")}.json'
    url=f'https://query1.finance.yahoo.com/v8/finance/chart/{symbol}'
    params={'period1':1672531200,'period2':END,'interval':'1d','events':'div,splits'}
    if not target.exists(): target.write_bytes(get(url,params).content)
    payload=json.loads(target.read_bytes())['chart']['result'][0]
    q=payload['indicators']['quote'][0]
    adj=payload['indicators'].get('adjclose',[{'adjclose':q['close']}])[0]['adjclose']
    rows=[];excluded=0
    for i,t in enumerate(payload['timestamp']):
        day=datetime.fromtimestamp(t,ZoneInfo('America/New_York')).date().isoformat()
        if day not in trading_dates:
            excluded+=1
            continue
        values=[q[k][i] for k in ('open','high','low','close','volume')]+[adj[i]]
        if any(v is None or not math.isfinite(v) for v in values):
            raise ValueError(f'Missing Yahoo daily value: {symbol} {t}')
        o,h,l,c,v,a=values
        if not 0<l<=min(o,c)<=max(o,c)<=h or a<=0 or v<0:
            raise ValueError('Invalid Yahoo daily OHLCV')
        rows.append({'date':day,
                     'o':o,'h':h,'l':l,'c':c,'v':v,'adjusted_close':a})
    if len({r['date'] for r in rows})!=len(rows): raise ValueError('Duplicate Yahoo session')
    return symbol,rows,{'url':url,'query':params,'sha256':hashlib.sha256(target.read_bytes()).hexdigest(),
                        'rows':len(rows),'non_trading_date_rows_excluded':excluded,
                        'corporate_actions':payload.get('events',{})}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/dream-team-2024')
    a=p.parse_args(); a.cache.mkdir(parents=True,exist_ok=True)
    (a.cache/'archives').mkdir(exist_ok=True)
    rows={k:[] for k in ('spot','perp','mark','funding')}; sources=[]
    tasks=[(k,m) for k in rows for m in range(1,13)]
    with ThreadPoolExecutor(max_workers=6) as pool:
        for kind,chunk,source in pool.map(lambda task:archive(a.cache,*task),tasks):
            rows[kind].extend(chunk);sources.append(source)
            print(f'{kind}: {source["url"].rsplit("/",1)[-1]} verified',flush=True)
    prices={k:validate_candles(rows[k]) for k in ('spot','perp','mark')}
    funding=[{'t':int(r[0])//1000,'hours':float(r[1]),'rate':float(r[2])} for r in rows['funding']]
    funding.sort(key=lambda r:r['t'])
    if [r['t'] for r in funding]!=list(range(START,END,8*3600)):
        raise ValueError('Missing/duplicate/off-grid funding event')
    if any(r['hours']!=8 or not math.isfinite(r['rate']) for r in funding):
        raise ValueError('Invalid funding period or rate')
    prices['funding']=funding
    import exchange_calendars as xcals
    cal=xcals.get_calendar('XNYS',start='2023-01-01',end='2024-12-31')
    trading_dates={str(d.date()) for d in cal.sessions}
    prices['etf']={}
    with ThreadPoolExecutor(max_workers=5) as pool:
        for symbol,chunk,source in pool.map(lambda s:yahoo(a.cache,s,trading_dates),('SPY','GLD','SGOV','TQQQ','^VIX')):
            prices['etf'][symbol]=chunk;sources.append(source)
    expected=[str(d.date()) for d in cal.sessions if str(d.date()).startswith('2024')]
    for symbol,series in prices['etf'].items():
        if [r['date'] for r in series if r['date'].startswith('2024')]!=expected:
            raise ValueError('Incomplete 2024 ETF/VIX calendar: '+symbol)
        if sum(r['date']<'2024-01-01' for r in series)<200:
            raise ValueError('Insufficient SMA200 warmup: '+symbol)
    data=gzip.compress(json.dumps(prices,separators=(',',':'),allow_nan=False).encode(),mtime=0)
    (a.cache/'prices.json.gz').write_bytes(data)
    manifest={'created_at':datetime.now(timezone.utc).isoformat(),'sources':sources,
              'data_sha256':hashlib.sha256(data).hexdigest(),'period_start':'2024-01-01','period_end':'2024-12-31',
              'hourly_rows_per_market':len(prices['spot']),'funding_events':len(funding),'etf_sessions':len(expected),
              'calendar_version':xcals.__version__,'test_dates':expected,
              'protocol_sha256':hashlib.sha256((ROOT/'docs/dream-team-backtest-protocol.md').read_bytes()).hexdigest()}
    (a.cache/'manifest.json').write_text(json.dumps(manifest,indent=2,allow_nan=False)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if k not in ('sources','test_dates')},indent=2),flush=True)


if __name__=='__main__': main()
