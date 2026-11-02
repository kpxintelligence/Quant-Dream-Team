"""Synthetic accounting/causality checks, not evidence of market performance."""
from datetime import date,timedelta
import unittest

from quant_core.dream_backtest import (Assumptions,etf_allocation,etf_barbell,etf_engine,
                                      guard_exit,yield_core)


def hourly(hours=40):
    start=1704067200
    rows=[{'t':start+i*3600,'o':100.,'h':100.,'l':100.,'c':100.,'v':10000.} for i in range(hours)]
    return {**{k:[dict(r) for r in rows] for k in ('spot','perp','mark')},
            'funding':[{'t':start+i*3600,'hours':8,'rate':.001} for i in range(0,hours,8)]}


def etfs():
    dates=[(date(2023,5,1)+timedelta(days=i)).isoformat() for i in range(200)]
    dates+=['2024-01-02','2024-01-03','2024-02-01','2024-02-02']
    return {s:[{'date':d,'c':15. if s=='^VIX' else 100.,'h':100.,'v':1000.,'adjusted_close':100.} for d in dates]
            for s in ('SPY','GLD','SGOV','TQQQ','^VIX')}


class DreamBacktestTests(unittest.TestCase):
    def test_no_funding_before_entry_and_both_legs_reconcile(self):
        data=hourly();data['funding'][0]['rate']=1
        a=Assumptions(capital_thb=350000)
        result=yield_core(data,a);m=result['metrics'];orders=result['trades']
        self.assertEqual(len(orders),4)
        self.assertEqual(m['funding_payments'],4)
        self.assertGreater(result['funding'][0]['time'],orders[0]['time'])
        self.assertEqual(orders[0]['qty'],orders[1]['qty'])
        self.assertAlmostEqual(m['basis_pnl_thb'],0,places=2)
        self.assertAlmostEqual(m['net_pnl_thb'],m['funding_thb']-m['fees_thb']-m['slippage_thb'],places=2)
        self.assertAlmostEqual(sum(t['fee_usd'] for t in orders)*a.thb_per_usd,m['fees_thb'],places=2)
        spot_cost=orders[0]['qty']*orders[0]['fill']+orders[0]['fee_usd']
        self.assertLessEqual(spot_cost,a.capital_thb/a.thb_per_usd*a.core_fraction/3)

    def test_delta_neutral_does_not_treat_short_proceeds_as_free_cash(self):
        data=hourly()
        for f in data['funding']:f['rate']=0
        for market in ('spot','perp','mark'):
            for row in data[market][10:]:row.update(o=200.,h=200.,l=200.,c=200.)
        result=yield_core(data,Assumptions(capital_thb=350000,fee=0,slippage=0))
        self.assertEqual(result['metrics']['final_thb'],350000)
        self.assertEqual(result['metrics']['exit_reason'],'end_of_test')

    def test_funding_guard_exits_after_observation_and_stays_closed(self):
        data=hourly(80)
        for f in data['funding']:f['rate']=-.00001 if f['t']>1704067200 else .001
        result=yield_core(data)
        self.assertEqual(result['metrics']['exit_reason'],'funding_guard')
        self.assertEqual(result['metrics']['exit_time'],'2024-01-02T01:00:00+00:00')
        self.assertEqual(result['metrics']['funding_payments'],3)
        self.assertEqual(len(result['trades']),4)
        self.assertTrue(guard_exit(-.00025,8,1))
        self.assertFalse(guard_exit(-.000249,8,1))
        self.assertEqual(result['daily'][-1]['equity_thb'],result['daily'][-2]['equity_thb'])

    def test_insufficient_short_margin_is_not_ignored(self):
        data=hourly()
        for k in ('mark','perp'):data[k][5]['h']=400.
        result=yield_core(data)
        self.assertEqual(result['metrics']['exit_reason'],'margin_stress_exit')
        self.assertLess(result['metrics']['net_pnl_thb'],0)
        self.assertLessEqual(result['metrics']['min_margin_ratio_pct'],10)

    def test_missing_hour_fails_instead_of_inventing_price(self):
        data=hourly();data['mark'].pop(10)
        with self.assertRaises(ValueError):yield_core(data)
        data=hourly()
        for k in ('spot','perp','mark'):data[k].pop(10)
        with self.assertRaises(ValueError):yield_core(data)

    def test_etf_uses_actual_regime_rules_and_only_prior_quotes(self):
        engine=etf_engine();data=etfs()
        a,_=etf_allocation(engine,data,'2024-01-02')
        self.assertEqual(a,{'SPY_QQQ':55,'GLD':20,'SGOV_CASH_SHIELD':15,'ALPHA_ETF':10})
        for r in data['SPY']:
            if r['date']>='2024-01-02':r['c']=1e6
        self.assertEqual(etf_allocation(engine,data,'2024-01-02')[0],a)
        data['^VIX'][199]['c']=22
        self.assertEqual(etf_allocation(engine,data,'2024-01-02')[0]['SPY_QQQ'],35)
        data['^VIX'][199]['c']=28
        self.assertEqual(etf_allocation(engine,data,'2024-01-02')[0]['SGOV_CASH_SHIELD'],70)

    def test_etf_order_sizes_are_fixed_before_fill_and_cash_reconciles(self):
        data=etfs();a=Assumptions(capital_thb=350000)
        first=etf_barbell(data,a)
        for s in ('SPY','GLD','SGOV','TQQQ'):
            data[s][200]['adjusted_close']=200
        changed=etf_barbell(data,a)
        self.assertEqual(first['selection'][0]['planned_orders'],changed['selection'][0]['planned_orders'])
        for result in (first,changed):
            self.assertTrue(all(s['decision_date']<s['fill_date'] for s in result['selection']))
            balance=a.capital_thb/a.thb_per_usd
            for t in result['trades']:
                balance+=(1 if t['side']=='sell' else -1)*t['qty']*t['fill']-t['fee_usd']
            self.assertAlmostEqual(balance*a.thb_per_usd,result['metrics']['final_thb'],places=2)
            self.assertAlmostEqual(result['metrics']['fees_thb'],sum(t['fee_usd'] for t in result['trades'])*a.thb_per_usd,places=2)

    def test_buy_hold_benchmark_has_no_monthly_reselection(self):
        result=etf_barbell(etfs(),buy_hold_spy=True)
        self.assertEqual(len(result['selection']),1)
        self.assertEqual(len(result['trades']),2)
        self.assertEqual({t['symbol'] for t in result['trades']},{'SPY'})
        self.assertLess(result['metrics']['net_pnl_thb'],0)  # Constant synthetic price loses only modeled costs.


if __name__=='__main__':unittest.main()
