"""Evidence and a write-once research proposal, exposed to Vibe through MCP."""
from dataclasses import asdict
from datetime import datetime, timezone
import fcntl
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import sys

from quant_core.diversified_research import Budget
from quant_core.kronos_research import ASSETS, simulate
from quant_core.vibe_research import Proposal, simulate_proposal

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'docs/reports/kronos-concentration-2026'
DEFAULT=ROOT/'docs/reports/vibe-kronos-2026'
CACHE=Path.home()/'.vibe-trading/research/recovery-risk-2026'
FILES=('quant_core/vibe_research.py','quant_core/vibe_lab.py','scripts/vibe_quant_mcp.py',
       'scripts/run_vibe_research.py','deploy/vibe_trading/presets/quant_kronos_lab.yaml',
       'docs/vibe-kronos-protocol.md','vendor/vibe-trading.lock.json','requirements/vibe.lock')


def sha(raw):return hashlib.sha256(raw).hexdigest()
def stamp():return datetime.now(timezone.utc).isoformat()
def read(path):return json.loads(path.read_text())
def write(path,value):
    temporary=path.with_suffix(path.suffix+'.tmp')
    temporary.write_text(json.dumps(value,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    temporary.replace(path)
def fingerprints():return {p:sha((ROOT/p).read_bytes()) for p in FILES}


class Lab:
    def __init__(self,directory=DEFAULT,cache=CACHE):
        self.out=Path(directory).resolve();self.cache=Path(cache).resolve()

    def sources(self):
        sys.path.insert(0,str(ROOT/'scripts'))
        from run_kronos_research import fingerprints as kronos_fingerprints,load
        data,meta=load(self.cache);prior=read(SOURCE/'report.json')
        if prior['dataset']['data_sha256']!=meta['data_sha256']:raise ValueError('Different market snapshot')
        if prior['code_sha256']!=kronos_fingerprints():raise ValueError('Kronos source changed')
        raw=(SOURCE/'forecasts.json').read_bytes()
        if sha(raw)!=prior['forecasts_sha256']:raise ValueError('Kronos forecasts changed')
        return data,meta,prior,json.loads(raw)

    def prepare(self,model_digest):
        self.out.mkdir(parents=True,exist_ok=True)
        if (self.out/'frozen.json').exists():raise ValueError('Preserve this run; choose a new directory')
        data,meta,prior,pred=self.sources()
        keys=('pnl','average_monthly','hits','adverse_dd','fees','slippage','hard_halt','risk_pass','months')
        metrics={k:{m:prior['cases'][k]['metrics'][m] for m in keys} for k in ('kronos_top1-50-base','kronos_top1-50-double_cost')}
        proxies={}
        for symbol in ASSETS:
            past=[x for x in data['etf'][symbol] if x['date']<='2025-12-31']
            closes=[x['c'] for x in past]
            returns=[closes[i]/closes[i-1]-1 for i in range(len(closes)-20,len(closes))]
            proxies[symbol]=dict(asof=past[-1]['date'],momentum20=closes[-1]/closes[-21]-1,
                                 above_sma60=closes[-1]>statistics.mean(closes[-60:]),
                                 realized_vol20=statistics.stdev(returns)*(252**.5))
        evidence=dict(target=prior['target'],period='2026-01-01/2026-10-30',
                      status='Previously seen diagnostic; one proposal, no live adoption',
                      macro=dict(status='Price proxies only; no vintage macro data',proxies=proxies),
                      catalyst=dict(status='unavailable',reason='No point-in-time historical news/events archive. Abstain from catalyst claims.'),
                      quant=dict(prior_seen_results=metrics,forecasts_reused=245,
                                 finding='Prior top-1 result is sensitive to turnover/costs. Test one confirmation/holding hypothesis.',
                                 proposal_menu=dict(min_forecast_return=[.002,.005,.01,.02],min_hold_sessions=[5,10,20],
                                                    trend_filter=['none','sma60','sma60_and_mom20'],switch_margin=[0,.005,.01])),
                      risk=dict(fraction=.5,max_drawdown_thb=1_000_000,max_drawdown_pct=10,
                                monthly_profit_target=250_000,leverage=False,fee=.0005,slippage=.0005,stress_multiplier=2,
                                opex_thb_monthly=5000,fx=35,withdrawals=False,
                                limitation='Stops do not cap gap losses. No taxes, real FX, order-book impact or live fills.'))
        write(self.out/'evidence.json',evidence)
        freeze=dict(created_at=stamp(),code_sha256=fingerprints(),data_sha256=meta['data_sha256'],
                    prior_report_sha256=sha((SOURCE/'report.json').read_bytes()),forecasts_sha256=sha((SOURCE/'forecasts.json').read_bytes()),
                    evidence_sha256=sha((self.out/'evidence.json').read_bytes()),model=dict(name='qwen2.5:7b',digest=model_digest),
                    status=evidence['status'])
        write(self.out/'frozen.json',freeze)
        return freeze

    def check(self):
        f=read(self.out/'frozen.json')
        if f['code_sha256']!=fingerprints():raise ValueError('Frozen research source changed')
        if f['evidence_sha256']!=sha((self.out/'evidence.json').read_bytes()):raise ValueError('Evidence changed')
        if f['prior_report_sha256']!=sha((SOURCE/'report.json').read_bytes()):raise ValueError('Prior report changed')
        return f

    def evidence(self,section):
        self.check()
        if section not in ('macro','catalyst','quant','risk'):raise ValueError('Unknown evidence section')
        e=read(self.out/'evidence.json')
        result=dict(section=section,target=e['target'],period=e['period'],status=e['status'],evidence=e[section])
        if section=='risk' and (self.out/'proposal.json').exists():result['proposal']=read(self.out/'proposal.json')
        return result

    def submit(self,values):
        self.check();policy=Proposal(**values);path=self.out/'proposal.json'
        with (self.out/'proposal.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if path.exists():
                previous=read(path)
                if previous['policy']!=asdict(policy):raise ValueError('Proposal is frozen; changing it is prohibited in this run')
                return previous
            result=dict(created_at=stamp(),policy=asdict(policy),fraction=.5,
                        frozen_sha256=sha((self.out/'frozen.json').read_bytes()),
                        status='Unvalidated research hypothesis; not a live order')
            write(path,result)
            return result

    def evaluate(self):
        self.check()
        with (self.out/'evaluation.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            if (self.out/'run-card.json').exists():
                self.validate();return read(self.out/'run-card.json')
            p=read(self.out/'proposal.json')
            if p['frozen_sha256']!=sha((self.out/'frozen.json').read_bytes()):raise ValueError('Proposal freeze changed')
            policy=Proposal(**p['policy']);data,meta,prior,pred=self.sources()
            f=read(self.out/'frozen.json')
            if f['data_sha256']!=meta['data_sha256'] or f['forecasts_sha256']!=sha((SOURCE/'forecasts.json').read_bytes()):
                raise ValueError('Inputs differ from freeze')
            forecasts={x['date']:x for x in pred['predictions']};ledgers={};cases={}
            for label,cost in (('base',.0005),('double_cost',.001)):
                for method in ('baseline','proposal'):
                    r=(simulate(data,forecasts,'kronos_top1',.5,Budget(fee=cost,slip=cost),True) if method=='baseline'
                       else simulate_proposal(data,forecasts,policy,Budget(fee=cost,slip=cost)))
                    key=f'{method}-{label}';ledgers[key]=r
                    if method=='baseline':
                        original=prior['cases'][f'kronos_top1-50-{label}']
                        if r['metrics']!=original['metrics'] or r['monthly']!=original['monthly']:
                            raise ValueError('Control differs from the previous Kronos study')
                    cases[key]=dict(metrics=r['metrics'],monthly=r['monthly'],config=r['config'],gap_stress=r['gap_stress'])
            raw=gzip.compress(json.dumps(ledgers,separators=(',',':'),allow_nan=False).encode(),mtime=0)
            (self.out/'ledgers.json.gz').write_bytes(raw)
            card=dict(created_at=stamp(),proposal=p['policy'],cases=cases,target=prior['target'],
                      frozen_sha256=sha((self.out/'frozen.json').read_bytes()),proposal_sha256=sha((self.out/'proposal.json').read_bytes()),
                      ledger_sha256=sha(raw),period='2026-01-01/2026-10-30',
                      status='Diagnostic only; no withdrawals or live orders',
                      baseline_reproduced_exactly=True,
                      goal_pass=all(cases['proposal-'+c]['metrics']['target_pass'] for c in ('base','double_cost')))
            write(self.out/'run-card.json',card)
            self.validate()
            return card

    def validate(self):
        self.check();card=read(self.out/'run-card.json');f=read(self.out/'frozen.json')
        if card['frozen_sha256']!=sha((self.out/'frozen.json').read_bytes()):raise ValueError('Run card freeze changed')
        if card['proposal_sha256']!=sha((self.out/'proposal.json').read_bytes()):raise ValueError('Proposal changed after evaluation')
        raw=(self.out/'ledgers.json.gz').read_bytes()
        if card['ledger_sha256']!=sha(raw):raise ValueError('Ledger changed')
        data,meta,prior,pred=self.sources()
        if f['data_sha256']!=meta['data_sha256']:raise ValueError('Data changed')
        sys.path.insert(0,str(ROOT/'scripts'))
        from validate_kronos_research import audit
        ledgers=json.loads(gzip.decompress(raw));checks={}
        for key,ledger in ledgers.items():
            checks[key]=audit(ledger,data)
            if ledger['metrics']!=card['cases'][key]['metrics'] or ledger['monthly']!=card['cases'][key]['monthly']:
                raise ValueError('Run card does not reconcile to ledger')
        if ledgers['proposal-base']['plans']!=ledgers['proposal-double_cost']['plans']:
            raise ValueError('Signal plans changed with costs')
        result=dict(checked_at=stamp(),checks=checks,baseline_reproduced_exactly=True,same_signal_plans_in_cost_stress=True,
                    run_card_sha256=sha((self.out/'run-card.json').read_bytes()),validator_sha256=sha((ROOT/'scripts/validate_kronos_research.py').read_bytes()))
        write(self.out/'validation.json',result)
        return result
