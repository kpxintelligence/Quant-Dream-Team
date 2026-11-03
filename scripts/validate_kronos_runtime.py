#!/usr/bin/env python3
"""Numerically compare the local CPU implementation with pinned upstream fixtures."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--upstream',type=Path,default=Path.home()/'.vibe-trading/research/vendor/Kronos')
    p.add_argument('--models',type=Path,default=Path.home()/'.vibe-trading/research/kronos-models')
    p.add_argument('--directory',type=Path,default=ROOT/'docs/reports/kronos-concentration-2026')
    a=p.parse_args()
    if subprocess.check_output(['git','-C',str(a.upstream),'rev-parse','HEAD'],text=True).strip()!='67b630e67f6a18c9e9be918d9b4337c960db1e9a':
        raise ValueError('Regression fixtures must come from the pinned upstream revision')
    os.environ['HF_HUB_OFFLINE']='1';os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    import numpy as np
    import pandas as pd
    import torch
    from vendor.kronos.model import Kronos,KronosTokenizer,KronosPredictor
    torch.set_num_threads(4)
    tokenizer=KronosTokenizer.from_pretrained(str(a.models/'Kronos-Tokenizer-base')).eval()
    model=Kronos.from_pretrained(str(a.models/'Kronos-small')).eval()
    predictor=KronosPredictor(model,tokenizer,device='cpu',max_context=512)
    source=a.upstream/'tests/data';df=pd.read_csv(source/'regression_input.csv',parse_dates=['timestamps'])
    columns=['open','high','low','close','volume','amount'];checks=[]
    for length in (256,512):
        expected=pd.read_csv(source/f'regression_output_{length}.csv',parse_dates=['timestamps'])
        torch.manual_seed(123)
        result=predictor.predict(df.iloc[:length][columns],df['timestamps'].iloc[:length].reset_index(drop=True),
                                 df['timestamps'].iloc[length:length+len(expected)].reset_index(drop=True),len(expected),
                                 T=1,top_k=1,top_p=1,sample_count=1,verbose=False)
        x=result[columns].to_numpy(dtype=np.float32);y=expected[columns].to_numpy(dtype=np.float32)
        checks.append(dict(name=f'upstream_greedy_regression_{length}',passed=bool(np.allclose(x,y,rtol=1e-5,atol=0)),
                           max_relative_error=float(np.max(np.abs(x-y)/(np.abs(y)+1e-9)))))
    a.directory.mkdir(parents=True,exist_ok=True)
    (a.directory/'runtime-validation.json').write_text(json.dumps(dict(device='cpu',checks=checks,note='Numerical compatibility checks, not profit validation'),indent=2)+'\n')
    print(json.dumps(checks,indent=2))
    if not all(c['passed'] for c in checks):raise SystemExit(1)


if __name__=='__main__':main()
