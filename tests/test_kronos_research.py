import copy
from datetime import datetime,timezone
import unittest

from quant_core.diversified_research import Budget
from quant_core.kronos_research import (ASSETS,ExposureAccount,FRACTIONS,MODES,digest,
                                        simulate,weights_for,window,windows)
from test_recovery_research import fixture


def data_fixture():
    data=fixture()
    for rows in data['etf'].values():
        for r in rows:r['v']=10000
    return data


class KronosResearchTests(unittest.TestCase):
    def test_full_exposure_leaves_expenses_and_buffer_after_costs(self):
        a=ExposureAccount(.99,Budget(fx=1),True)
        a.resize({'etf:GLD':100},{'GLD':1.},0,True)
        eq=a.value({'etf:GLD':100})
        self.assertGreaterEqual(a.cash,110_000-1e-5)
        self.assertLessEqual(a.positions['etf:GLD']['q']*100,.99*eq)
        self.assertAlmostEqual(a.decisions[0]['projected_cost'],10_000_000-eq,places=5)
        self.assertGreater(a.positions['etf:GLD']['q']*100,9_800_000)

    def test_three_fractions_are_actual_positions_and_never_borrow(self):
        for fraction in FRACTIONS:
            a=ExposureAccount(fraction,Budget(fx=1,fee=0,slip=0))
            a.resize({'etf:QQQ':100},{'QQQ':1.},0,True)
            gross=a.positions['etf:QQQ']['q']*100
            self.assertAlmostEqual(gross,min(fraction*10_000_000,9_890_000),places=4)
            self.assertGreater(a.cash,0)

    def test_gate_rejected_slice_becomes_cash_without_renormalizing(self):
        base={'QQQ':.72,'SGOV':.18}
        weights=weights_for('kronos_gate',base,{'returns':{'QQQ':-.01}})
        self.assertEqual(weights,{'SGOV':.2})
        a=ExposureAccount(.5,Budget(fx=1,fee=0,slip=0))
        a.resize({'etf:SGOV':100},weights,0,True)
        self.assertAlmostEqual(a.positions['etf:SGOV']['q']*100,1_000_000,places=4)

    def test_top1_cash_hurdle_ties_and_invalid_predictions(self):
        self.assertEqual(weights_for('kronos_top1',{},dict(returns={'QQQ':.002})),{})
        self.assertEqual(weights_for('kronos_top1',{},dict(returns={'QQQ':.01,'GLD':.01})),{'GLD':1.})
        self.assertEqual(weights_for('kronos_top1',{},dict(returns={'QQQ':float('nan')})),{})

    def test_predictor_input_never_contains_current_or_future_prices(self):
        data=data_fixture();i=600;first=window(data,i);changed=copy.deepcopy(data)
        for rows in changed['etf'].values():
            for r in rows[i:]:
                for k in ('o','h','l','c','v'):r[k]*=2
        self.assertEqual(digest(first),digest(window(changed,i)))
        self.assertEqual(first['asof'],data['etf']['SPY'][i-1]['date'])
        self.assertEqual(len(first['histories']['SPY']),128)

    def test_source_missing_or_invalid_bar_rejected(self):
        data=data_fixture();data['etf']['QQQ'][599]['c']=float('nan')
        with self.assertRaises(ValueError):window(data,600)

    def test_full_account_stops_permanently_after_gap_without_reset(self):
        a=ExposureAccount(.99,Budget(fx=1,fee=0,slip=0),True)
        a.resize({'etf:GLD':100},{'GLD':1.},0,True)
        a.mark(1,{'etf:GLD':80},'open');a.liquidate_pending({'etf:GLD':80},1,0)
        self.assertEqual(a.state,'DEAD');self.assertGreater(a.adverse,1_000_000)
        self.assertEqual(a.peak,10_000_000);self.assertFalse(a.resume(20,20))

    def test_all_modes_reconcile_and_reject_future_dated_forecasts(self):
        data=data_fixture();forecast={}
        for w in windows(data,'2023-01-01','2023-12-31'):
            forecast[w['date']]=dict(date=w['date'],asof=w['asof'],asof_t=w['asof_t'],returns={s:.01 for s in ASSETS})
        for mode in MODES:
            r=simulate(data,forecast,mode,.75,record=True,start='2023-01-01',end='2023-12-31')
            self.assertEqual(len(r['monthly']),12)
            self.assertAlmostEqual(sum(x['pnl'] for x in r['monthly']),r['metrics']['pnl'])
            self.assertTrue(all(abs(x['pnl']-x['realized'])<1e-5 for x in r['monthly']))
            self.assertEqual(r['trace'][-1]['positions'],{})
        bad=copy.deepcopy(forecast);bad[min(bad)]['asof_t']=9999999999
        with self.assertRaises(ValueError):simulate(data,bad,'kronos_top1',.75,start='2023-01-01',end='2023-12-31')


if __name__=='__main__':unittest.main()
