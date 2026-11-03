#!/usr/bin/env python3
"""Freeze a bounded diagnostic, then compare concentration with cached Kronos signals."""
import argparse
from datetime import datetime,timezone
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.diversified_research import Budget
from quant_core.kronos_research import ASSETS,FRACTIONS,MODES,digest,simulate,windows

FILES=('quant_core/kronos_research.py','quant_core/recovery_research.py','quant_core/diversified_research.py',
       'scripts/run_kronos_research.py','scripts/predict_kronos_research.py','docs/kronos-research-protocol.md',
       'requirements/kronos.lock','vendor/kronos/model/__init__.py','vendor/kronos/model/kronos.py',
       'vendor/kronos/model/module.py','vendor/kronos/UPSTREAM.json')
DEFAULT=ROOT/'docs/reports/kronos-concentration-2026'
def sha(raw):return hashlib.sha256(raw).hexdigest()
def fingerprints():return {p:sha((ROOT/p).read_bytes()) for p in FILES}
def write(path,obj):path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def pack(path,obj):
    raw=gzip.compress(json.dumps(obj,separators=(',',':'),allow_nan=False).encode(),mtime=0)
    path.write_bytes(raw);return sha(raw)


def load(cache):
    meta=json.loads((cache/'manifest.json').read_text());raw=(cache/'prices.json.gz').read_bytes()
    if sha(raw)!=meta['data_sha256']:raise ValueError('Dataset changed')
    data=json.loads(gzip.decompress(raw))
    dates=[r['date'] for r in data['etf']['SPY']]
    if any([r['date'] for r in rows]!=dates for rows in data['etf'].values()):raise ValueError('Misaligned calendars')
    return data,meta


def prepare(data,meta,out,models):
    if (out/'frozen.json').exists():raise ValueError('Use a separate directory to repeat a study')
    inputs=windows(data);input_hash=pack(out/'inputs.json.gz',inputs)
    model_manifest=json.loads((models/'manifest.json').read_text())
    expected={'Kronos-small':'901c26c1332695a2a8f243eb2f37243a37bea320',
              'Kronos-Tokenizer-base':'0e0117387f39004a9016484a186a908917e22426'}
    if {k:v['revision'] for k,v in model_manifest.items()}!=expected:raise ValueError('Unexpected checkpoint revisions')
    plan=dict(frozen_at=datetime.now(timezone.utc).isoformat(),code_sha256=fingerprints(),data_sha256=meta['data_sha256'],
              inputs_sha256=input_hash,models=model_manifest,modes=list(MODES),fractions=list(FRACTIONS),
              forecast_dates=[w['date'] for w in inputs],period='2026-01-01/2026-10-30',
              status='All periods previously seen: diagnostic, no strategy selection or live activation')
    write(out/'frozen.json',plan)
    print(json.dumps({'forecast_dates':len(inputs),'assets':len(ASSETS),'frozen_at':plan['frozen_at']}),flush=True)


def forecast_metrics(data,predictions):
    rows={s:{r['date']:r for r in series} for s,series in data['etf'].items()};result={}
    for symbol in ASSETS:
        samples=[]
        for p in predictions:
            actual=rows[symbol][p['future_dates'][-1]]['c']/rows[symbol][p['asof']]['c']-1
            samples.append(dict(date=p['date'],predicted=p['returns'][symbol],actual=actual))
        result[symbol]=dict(samples=len(samples),direction_accuracy_pct=100*statistics.mean((r['predicted']>0)==(r['actual']>0) for r in samples),
                            always_up_accuracy_pct=100*statistics.mean(r['actual']>0 for r in samples),
                            mae_return_pct=100*statistics.mean(abs(r['predicted']-r['actual']) for r in samples),
                            naive_flat_mae_return_pct=100*statistics.mean(abs(r['actual']) for r in samples),
                            invalid_ohlc_rows=sum(p['invalid_ohlc_rows'][symbol] for p in predictions),observations=samples)
    return result


def evaluate(data,meta,out):
    plan=json.loads((out/'frozen.json').read_text());pred=json.loads((out/'forecasts.json').read_text())
    if (out/'report.json').exists():raise ValueError('Preserve evaluated results; use a separate study directory')
    if (plan['code_sha256']!=fingerprints() or plan['data_sha256']!=meta['data_sha256']
            or pred['frozen_sha256']!=sha((out/'frozen.json').read_bytes())):raise ValueError('Frozen evidence mismatch')
    inputs=windows(data)
    if [digest(w) for w in inputs]!=[p['input_sha256'] for p in pred['predictions']]:raise ValueError('Forecast input mismatch')
    forecasts={p['date']:p for p in pred['predictions']};ledgers={};cases={}
    for cost,label in ((.0005,'base'),(.001,'double_cost')):
        for mode in MODES:
            for fraction in FRACTIONS:
                name=f'{mode}-{int(fraction*100)}-{label}'
                r=simulate(data,forecasts,mode,fraction,Budget(fee=cost,slip=cost),True)
                ledgers[name]=r;daily={}
                for point in r['trace']:
                    day=datetime.fromtimestamp(point['t'],timezone.utc).date().isoformat()
                    daily[day]=dict(date=day,equity=point['equity'],state=point['state'])
                cases[name]=dict(metrics=r['metrics'],monthly=r['monthly'],config=r['config'],gap_stress=r['gap_stress'],
                                 daily=list(daily.values()),transitions=r['transitions'])
                print(name,json.dumps({k:r['metrics'][k] for k in ('pnl','average_monthly','hits','adverse_dd','hard_halt','max_posttrade_exposure_pct')}),flush=True)
    ledger_hash=pack(out/'ledgers.json.gz',ledgers)
    report=dict(created_at=datetime.now(timezone.utc).isoformat(),frozen_sha256=sha((out/'frozen.json').read_bytes()),
                forecasts_sha256=sha((out/'forecasts.json').read_bytes()),ledger_sha256=ledger_hash,code_sha256=fingerprints(),
                dataset=meta,models=plan['models'],runtime={k:pred[k] for k in ('device','threads','runtime','seconds','model_parameters','tokenizer_parameters')},
                target=dict(capital=10_000_000,monthly_profit=250_000,max_drawdown=1_000_000,max_drawdown_pct=10),
                forecast_metrics=forecast_metrics(data,pred['predictions']),cases=cases,
                status='Diagnostic on previously seen 2026 data; no withdrawals, no live orders, no selected winner')
    write(out/'report.json',report)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--phase',choices=('prepare','evaluate'),required=True)
    p.add_argument('--directory',type=Path,default=DEFAULT)
    p.add_argument('--cache',type=Path,default=Path.home()/'.vibe-trading/research/recovery-risk-2026')
    p.add_argument('--models',type=Path,default=Path.home()/'.vibe-trading/research/kronos-models')
    args=p.parse_args();args.directory.mkdir(parents=True,exist_ok=True);data,meta=load(args.cache)
    if args.phase=='prepare':prepare(data,meta,args.directory,args.models)
    else:evaluate(data,meta,args.directory)
