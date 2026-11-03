import copy
from dataclasses import asdict
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from quant_core.diversified_research import ETFS
from quant_core.kronos_research import ASSETS,windows
from quant_core.vibe_lab import Lab
from quant_core.vibe_research import Proposal,decide,eligible,simulate_proposal
from scripts.run_vibe_research import isolated_environment


def fixture():
    days=[];day=datetime(2025,1,1,14,30,tzinfo=timezone.utc)
    while day.date().isoformat()<='2026-10-30':
        if day.weekday()<5:days.append(day)
        day+=timedelta(days=1)
    return {'etf':{s:[dict(date=d.date().isoformat(),open_t=int(d.timestamp()),close_t=int(d.timestamp())+21600,
                         o=100+i*.01,c=100+i*.01,h=100.1+i*.01,l=99.9+i*.01,v=1_000_000)
                       for i,d in enumerate(days)] for s in ETFS}}


class VibeResearchTests(unittest.TestCase):
    def test_menu_rejects_unbounded_or_nonfinite_parameters(self):
        for args in ((float('nan'),10,'none',0),(.5,10,'none',0),(.005,True,'none',0),(.005,10,'future',0),(.005,10,'none',.9)):
            with self.assertRaises(ValueError):Proposal(*args)

    def test_hold_and_margin_reduce_switches_between_eligible_assets(self):
        data=fixture();p=Proposal(.005,10,'none',.005)
        f={'returns':{'SPY':.01,'QQQ':.03}}
        self.assertEqual(decide(data,100,f,p,'SPY',95),('SPY',95))
        self.assertEqual(decide(data,110,f,p,'SPY',95),('QQQ',110))
        f['returns']['QQQ']=.014
        self.assertEqual(decide(data,110,f,p,'SPY',95),('SPY',95))

    def test_invalidated_signal_exits_without_waiting_for_holding_interval(self):
        data=fixture();p=Proposal(.005,20,'none',.01)
        self.assertEqual(decide(data,100,{'returns':{'SPY':-.03}},p,'SPY',99),(None,100))
        self.assertEqual(decide(data,100,{'returns':{'SPY':-.03,'GLD':.02}},p,'SPY',99),('GLD',100))

    def test_confirmation_uses_completed_prices_and_stable_ties(self):
        data=fixture();p=Proposal(.005,10,'sma60_and_mom20',0)
        f={'returns':{'SPY':.02,'GLD':.02}}
        expected=decide(data,100,f,p,None,90)
        changed=copy.deepcopy(data)
        for rows in changed['etf'].values():
            for r in rows[100:]:
                for k in ('o','h','l','c'):r[k]*=10
        self.assertEqual(expected,('GLD',100))
        self.assertEqual(expected,decide(changed,100,f,p,None,90))
        for r in data['etf']['GLD'][80:100]:r['c']=50
        self.assertNotIn('GLD',eligible(data,100,f,p))

    def test_account_realizes_every_month_without_borrowing_or_future_forecasts(self):
        data=fixture();forecasts={}
        for w in windows(data):
            forecasts[w['date']]=dict(date=w['date'],asof=w['asof'],asof_t=w['asof_t'],returns={s:.02 for s in ASSETS})
        result=simulate_proposal(data,forecasts,Proposal(.005,10,'sma60',.005))
        self.assertEqual(len(result['monthly']),10)
        self.assertAlmostEqual(result['metrics']['pnl'],sum(m['pnl'] for m in result['monthly']))
        self.assertTrue(all(abs(m['pnl']-m['realized'])<.001 for m in result['monthly']))
        self.assertTrue(all(p['cash']>=0 for p in result['trace']))
        self.assertLessEqual(result['metrics']['max_posttrade_exposure_pct'],50.00001)
        forecasts[min(forecasts)]['asof_t']=99999999999
        with self.assertRaises(ValueError):simulate_proposal(data,forecasts,Proposal(.005,10,'none',0))

    def test_first_proposal_is_immutable_and_identical_retries_are_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=Lab(Path(tmp));(lab.out/'frozen.json').write_text('{}')
            p=asdict(Proposal(.005,10,'sma60',.005))
            with patch.object(lab,'check',return_value={}):
                first=lab.submit(p)
                self.assertEqual(lab.submit(p),first)
                with self.assertRaises(ValueError):lab.submit({**p,'min_hold_sessions':20})
            self.assertEqual(json.loads((lab.out/'proposal.json').read_text())['policy'],p)

    def test_research_child_does_not_inherit_paid_credentials_or_change_home(self):
        with patch.dict('os.environ',{'HOME':'/unchanged/home','OPENAI_API_KEY':'test-private-value','LANGCHAIN_PROVIDER':'openai'},clear=True):
            env=isolated_environment(Path('/tmp/lab'))
        self.assertEqual(env['HOME'],'/unchanged/home')
        self.assertEqual(env['LANGCHAIN_PROVIDER'],'ollama')
        self.assertEqual(env['OLLAMA_BASE_URL'],'http://127.0.0.1:11434')
        self.assertNotEqual(env.get('OPENAI_API_KEY'),'test-private-value')


if __name__=='__main__':unittest.main()
