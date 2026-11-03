#!/usr/bin/env python3
"""Small stdio bridge: Vibe can inspect evidence and run one frozen hypothesis."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from quant_core.vibe_lab import CACHE,Lab,sha,stamp


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--directory',type=Path,required=True)
    p.add_argument('--cache',type=Path,default=CACHE)
    a=p.parse_args();lab=Lab(a.directory,a.cache)
    from fastmcp import FastMCP
    server=FastMCP('Quant offline evidence')

    def record(name,args,result):
        with (lab.out/'tool-trace.jsonl').open('a') as stream:
            stream.write(json.dumps(dict(timestamp=stamp(),tool=name,args=args,result_sha256=sha(json.dumps(result,sort_keys=True).encode())),ensure_ascii=False)+'\n')
        return result

    @server.tool()
    def get_evidence(section:str)->dict:
        """Read frozen evidence. section is macro, catalyst, quant, or risk. No live data."""
        return record('get_evidence',dict(section=section),lab.evidence(section))

    @server.tool()
    def submit_policy(min_forecast_return:float,min_hold_sessions:int,trend_filter:str,switch_margin:float)->dict:
        """Freeze ONE research proposal. Use the exact menu from get_evidence(quant); cannot revise it."""
        values=dict(min_forecast_return=min_forecast_return,min_hold_sessions=min_hold_sessions,trend_filter=trend_filter,switch_margin=switch_margin)
        return record('submit_policy',values,lab.submit(values))

    @server.tool()
    def run_backtest()->dict:
        """Execute the frozen proposal and baseline with both cost levels, independently audit ledgers. No live orders."""
        card=lab.evaluate()
        compact={k:v for k,v in card.items() if k!='cases'}
        keys=('pnl','average_monthly','hits','adverse_dd','fees','slippage','hard_halt','risk_pass','months')
        compact['cases']={k:dict(metrics={m:v['metrics'][m] for m in keys},
                                monthly=[dict(month=m['month'],pnl=m['pnl']) for m in v['monthly']]) for k,v in card['cases'].items()}
        return record('run_backtest',{},compact)

    server.run(transport='stdio',show_banner=False)


if __name__=='__main__':main()
