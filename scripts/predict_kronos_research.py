#!/usr/bin/env python3
"""Optional local ML process: reads past-only input bundles, never broker state."""
import argparse
from datetime import datetime,timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
os.environ['HF_HUB_OFFLINE']='1'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,default=ROOT/'docs/reports/kronos-concentration-2026')
    p.add_argument('--models',type=Path,default=Path.home()/'.vibe-trading/research/kronos-models')
    a=p.parse_args();out=a.directory
    from run_kronos_research import fingerprints,sha,write
    from quant_core.kronos_research import ASSETS,HORIZON,digest
    plan=json.loads((out/'frozen.json').read_text())
    if plan['code_sha256']!=fingerprints():raise ValueError('Frozen source changed')
    if (out/'forecasts.json').exists():raise ValueError('Keep the recorded predictions; use a separate study to rerun')
    raw=(out/'inputs.json.gz').read_bytes()
    if sha(raw)!=plan['inputs_sha256']:raise ValueError('Input bundle changed')
    for name,spec in plan['models'].items():
        for file,h in spec['files'].items():
            if sha((a.models/name/file).read_bytes())!=h:raise ValueError('Model file changed')
        if not (a.models/name/'model.safetensors').exists():raise ValueError('Only safetensors checkpoints accepted')
    import numpy as np
    import pandas as pd
    import torch
    from vendor.kronos.model import Kronos,KronosTokenizer,KronosPredictor
    torch.set_num_threads(4)
    tokenizer=KronosTokenizer.from_pretrained(str(a.models/'Kronos-Tokenizer-base')).eval()
    model=Kronos.from_pretrained(str(a.models/'Kronos-small')).eval()
    predictor=KronosPredictor(model,tokenizer,device='cpu',max_context=512)
    predictions=[];timings=[]
    inputs=json.loads(gzip.decompress(raw))
    for n,w in enumerate(inputs,1):
        seed=123+int(w['date'].replace('-',''))
        random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
        frames=[pd.DataFrame(w['histories'][s]).drop(columns='date') for s in ASSETS]
        xs=[pd.Series(pd.to_datetime([x['date'] for x in w['histories'][s]])) for s in ASSETS]
        ys=[pd.Series(pd.to_datetime(w['future_dates'])) for s in ASSETS]
        start=time.perf_counter()
        result=predictor.predict_batch(frames,xs,ys,pred_len=HORIZON,T=1.,top_k=0,top_p=.9,sample_count=3,verbose=False)
        timings.append(time.perf_counter()-start)
        item=dict(date=w['date'],asof=w['asof'],asof_t=w['asof_t'],input_sha256=digest(w),seed=seed,
                  returns={},paths={},invalid_ohlc_rows={},future_dates=w['future_dates'])
        for symbol,frame in zip(ASSETS,result):
            values=frame.to_numpy()
            if not np.isfinite(values).all() or (frame['close']<=0).any():raise ValueError('Nonfinite or nonpositive predicted close')
            item['returns'][symbol]=float(frame['close'].iloc[-1]/w['histories'][symbol][-1]['close']-1)
            item['paths'][symbol]=frame.to_dict(orient='records')
            invalid=0
            for row in item['paths'][symbol]:
                invalid+=not (0<row['low']<=min(row['open'],row['close'])<=max(row['open'],row['close'])<=row['high'])
            item['invalid_ohlc_rows'][symbol]=invalid
        predictions.append(item)
        if n==1 or n%10==0 or n==len(inputs):print(f'Kronos CPU forecast {n}/{len(inputs)}; latest batch {timings[-1]:.3f}s',flush=True)
    output=dict(created_at=datetime.now(timezone.utc).isoformat(),frozen_sha256=sha((out/'frozen.json').read_bytes()),
                inputs_sha256=plan['inputs_sha256'],device='cpu',threads=4,seed_rule='123 + YYYYMMDD',
                model_parameters=sum(p.numel() for p in model.parameters()),tokenizer_parameters=sum(p.numel() for p in tokenizer.parameters()),
                runtime=dict(python=platform.python_version(),torch=torch.__version__,numpy=np.__version__,pandas=pd.__version__),
                seconds=dict(total=sum(timings),batches=len(timings),mean=float(np.mean(timings))),predictions=predictions)
    write(out/'forecasts.json',output)
    print(json.dumps({k:output[k] for k in ('device','model_parameters','tokenizer_parameters','seconds','runtime')}),flush=True)


if __name__=='__main__':main()
