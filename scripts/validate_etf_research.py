#!/usr/bin/env python3
"""Rebuild signal weights independently, then replay the existing ledger auditor."""
import argparse
import gzip
import json
import math
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'scripts')]
from validate_kronos_research import audit as audit_ledger


def audit(result,data):
    checks=audit_ledger(result,data)
    cfg=result['config'];rule=cfg['strategy'];kind=rule['family'];rows=data['etf']['SPY']
    weights={};count=0
    for i,row in enumerate(rows):
        if not cfg['start']<=row['date']<=cfg['end']:continue
        monthly=count==0 or row['date'][:7]!=rows[i-1]['date'][:7]
        def trend(s):
            closes=[r['c'] for r in data['etf'][s][i-200:i]]
            return len(closes)==200 and closes[-1]>sum(closes)/200
        reason='carry'
        if monthly:
            reason='monthly'
            if kind in ('spy','jepi'):weights={kind.upper():1.}
            else:
                if kind=='balanced':
                    weights={s:w for s,w in [('SPY',.4),('QQQ',.2),('GLD',.2),('TLT',.2)] if trend(s)}
                else:
                    universe=('XLB','XLC','XLE','XLF','XLI','XLK','XLP','XLRE','XLU','XLV','XLY') if kind=='sector' else ('SPY','QQQ','IWM','GLD','TLT','DBC')
                    def score(s):return data['etf'][s][i-1]['c']/data['etf'][s][i-rule['window']-1]['c']-1
                    ranking=sorted(((score(s),s) for s in universe if trend(s) and score(s)>max(0,score('SGOV'))),key=lambda p:(-p[0],p[1]))
                    weights={s:1/rule['count'] for _,s in ranking[:rule['count']]}
                returns=[sum(w*(data['etf'][s][k]['c']/data['etf'][s][k-1]['c']-1) for s,w in weights.items()) for k in range(i-20,i)]
                mean=sum(returns)/20
                volatility=math.sqrt(sum((r-mean)**2 for r in returns)/20*252)
                scale=min(1,.15/volatility) if volatility else 1
                weights={s:w*scale for s,w in weights.items()}
                remainder=max(0,1-sum(weights.values()))
                if remainder>1e-12:weights['SGOV']=remainder
        elif kind not in ('spy','jepi'):
            for s in list(weights):
                if s!='SGOV' and not trend(s):
                    weights['SGOV']=weights.get('SGOV',0)+weights.pop(s);reason='trend_exit'
        point=result['plans'][count]
        assert point['date']==row['date'] and point['t']==row['open_t']
        assert point['asof']==rows[i-1]['date'] and point['asof_t']==rows[i-1]['close_t']<row['open_t']
        assert point['reason']==reason and set(point['weights'])==set(weights)
        assert all(abs(point['weights'][s]-v)<1e-10 for s,v in weights.items())
        assert sum(point['weights'].values())<=1+1e-10
        count+=1
    assert count==len(result['plans'])
    checks['signal_days_independently_rebuilt']=count
    return checks


def main():
    from run_etf_research import DEFAULT,CACHE,check_freeze,sha
    from fetch_etf_history import load
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=DEFAULT);p.add_argument('--cache',type=Path,default=CACHE)
    a=p.parse_args();check_freeze(a.directory)
    data,meta=load(a.cache);report=json.loads((a.directory/'report.json').read_text())
    assert report['data_sha256']==meta['data_sha256']
    assert report['selection_sha256']==sha((a.directory/'selection.json').read_bytes())
    raw=(a.directory/'selected-ledgers.json.gz').read_bytes()
    assert sha(raw)==report['ledger_sha256']
    checks={}
    for key,result in json.loads(gzip.decompress(raw)).items():
        checks[key]=audit(result,data)
        assert result['metrics']==report['cases'][key]['metrics']
        assert result['monthly']==report['cases'][key]['monthly']
    print(json.dumps(checks,indent=2))


if __name__=='__main__':main()
