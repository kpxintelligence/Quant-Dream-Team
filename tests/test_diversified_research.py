import copy
from datetime import datetime, timedelta, timezone
import unittest

from quant_core.diversified_research import (Account, Budget, CRYPTO, ETFS, Spec, choose,
                                            combine, crypto_sim, etf_plan, grid,
                                            prepare_crypto, weights)


def crypto_fixture():
    start=int(datetime(2024,12,25,tzinfo=timezone.utc).timestamp())
    d={}
    for s in CRYPTO:
        trade=[dict(t=start+i*14400,o=101.+i*.01,h=102.+i*.01,l=100.+i*.01,c=101.+i*.01,v=1e6) for i in range(90)]
        d[s]=dict(trade=trade,mark=copy.deepcopy(trade),spot=[dict(r, o=r['o']-1,h=r['h']-1,l=r['l']-1,c=r['c']-1) for r in trade],
                  funding=[dict(t=r['t'],rate=.001,hours=8) for r in trade if r['t']%28800==0])
    return dict(crypto=d)


class DiversifiedResearchTests(unittest.TestCase):
    def test_cash_and_carry_does_not_create_capital_from_short_sale(self):
        a=Account(Budget(fee=0,slip=0),True)
        initial=a.cash
        a.trade('spot:BTCUSDT',10,100,0,'entry')
        a.trade('perp:BTCUSDT',-10,100,0,'entry')
        self.assertEqual(a.cash,initial-1000)
        self.assertAlmostEqual(a.value({'spot:BTCUSDT':150,'perp:BTCUSDT':150}),initial)
        a.settle('perp:BTCUSDT',.001,150,1)
        a.close({'spot:BTCUSDT':150,'perp:BTCUSDT':150},2,'exit')
        self.assertAlmostEqual(a.cash,initial+1.5)
        self.assertAlmostEqual(a.realized,1.5)
        self.assertEqual(a.positions,{})

    def test_reduced_hedge_quantities_reconcile_after_price_change(self):
        a=Account(Budget(),True);initial=a.cash
        a.trade('spot:BTCUSDT',10,100,0,'entry');a.trade('perp:BTCUSDT',-10,101,0,'entry')
        a.trade('spot:BTCUSDT',-4,140,1,'cap');a.trade('perp:BTCUSDT',4,141,1,'cap')
        self.assertEqual(a.positions['spot:BTCUSDT']['q'],6)
        self.assertEqual(a.positions['perp:BTCUSDT']['q'],-6)
        a.close({'spot:BTCUSDT':120,'perp:BTCUSDT':121},2,'exit')
        self.assertAlmostEqual(a.cash-initial,a.realized)
        self.assertGreater(a.fees,0);self.assertGreater(a.slippage,0)

    def test_budget_grid_and_no_borrowed_spot(self):
        self.assertEqual(len(grid()),18);self.assertEqual(len(weights()),35)
        self.assertTrue(all(abs(sum(w)-1)<1e-12 for w in weights()))
        with self.assertRaises(ValueError):Budget(capital=0)
        with self.assertRaises(ValueError):Account(Budget()).trade('spot:BTCUSDT',-1,100,0,'invalid')

    def test_signals_do_not_change_when_future_funding_or_prices_change(self):
        data=crypto_fixture()
        for spec in (Spec('carry',6,.0001),Spec('pair',6,1.5)):
            before=prepare_crypto(data,spec)
            changed=copy.deepcopy(data)
            cutoff=changed['crypto']['BTCUSDT']['trade'][60]['t']
            for s in CRYPTO:
                for r in changed['crypto'][s]['funding']:
                    if r['t']>=cutoff:r['rate']=-.99
                for r in changed['crypto'][s]['trade'][60:]:r['c']*=100
            after=prepare_crypto(changed,spec)
            self.assertEqual(before[:60],after[:60])

    def test_carry_new_entry_does_not_receive_same_timestamp_funding(self):
        r=crypto_sim(crypto_fixture(),Spec('carry',6,.0001),2025,record=True)
        entered=next(e['t'] for e in r['events'] if e['kind']=='trade' and e['reason']=='carry_entry')
        fs=[e for e in r['events'] if e['kind']=='funding']
        self.assertTrue(fs);self.assertTrue(all(e['t']>entered for e in fs))
        self.assertEqual(r['trace'][-1]['positions'],{})
        self.assertAlmostEqual(sum(m['pnl'] for m in r['monthly']),r['metrics']['pnl'])
        self.assertAlmostEqual(r['trace'][-1]['realized'],r['metrics']['pnl'])

    def test_etf_rotation_ignores_current_open_and_future_closes(self):
        data={'etf':{s:[dict(c=100+i*(.2 if s=='QQQ' else .01)) for i in range(320)] for s in ETFS}}
        spec=Spec('etf',126,2)
        first=etf_plan(data,300,spec)
        for s in ETFS:
            for r in data['etf'][s][300:]:r['c']=1e8
        self.assertEqual(first,etf_plan(data,300,spec))
        self.assertLessEqual(sum(first.values()),.90000001)

    def test_absolute_sleeve_risk_budget_and_permanent_halt(self):
        a=Account(Budget(capital=2_500_000),True)
        a.trade('perp:BTCUSDT',100,1000,0,'entry')
        a.observe(1,{'perp:BTCUSDT':1000},{'perp:BTCUSDT':900})
        self.assertTrue(a.halted);self.assertEqual(a.pending,'hard_halt')
        a.observe(2,{'perp:BTCUSDT':1100})
        self.assertTrue(a.halted)

    def test_portfolio_uses_only_arrived_sleeve_marks_and_checks_capital(self):
        def part(capital,pnl,t,dd):
            return dict(metrics=dict(initial=capital,pnl=pnl,adverse_dd=dd,hard_halt=False,fees=0,slippage=0,funding=0,opex=0),
                        trace=[dict(t=t,equity=capital+pnl)],monthly=[dict(month='2026-01',pnl=pnl,realized=pnl)])
        parts=[part(6_000_000,100_000,100,10_000),part(4_000_000,200_000,200,20_000)]
        result=combine(parts)
        self.assertEqual(result['trace'][0]['equity'],10_100_000)
        self.assertEqual(result['trace'][1]['equity'],10_300_000)
        self.assertEqual(result['metrics']['adverse_dd'],30_000)
        self.assertTrue(result['metrics']['target_pass'])
        with self.assertRaises(ValueError):combine(parts+[parts[0]])

    def test_unrealized_profit_cannot_pass_monthly_income_gate(self):
        p=dict(metrics=dict(initial=10_000_000,pnl=400_000,adverse_dd=0,hard_halt=False,fees=0,slippage=0,funding=0,opex=0),
               trace=[dict(t=1,equity=10_400_000)],monthly=[dict(month='2026-01',pnl=400_000,realized=0)])
        self.assertFalse(combine([p])['metrics']['target_pass'])

    def test_capital_and_risk_budget_can_differ_without_raising_portfolio_limit(self):
        a=Account(Budget(capital=2_500_000,fee=0,slip=0,loss_budget_thb=400_000))
        a.trade('etf:QQQ',500,100,0,'entry')
        a.observe(1,{'etf:QQQ':80})
        # THB 350k decline is 14% of this sleeve but only 3.5% of the total 10m.
        self.assertFalse(a.halted)
        a.observe(2,{'etf:QQQ':77})
        self.assertTrue(a.halted)

    def test_monthly_realization_reconciles_profit_and_actual_realized_income(self):
        data=crypto_fixture();r=crypto_sim(data,Spec('carry',6,.0001),2025,record=True)
        for m in r['monthly']:self.assertAlmostEqual(m['pnl'],m['realized'])

    def test_selector_never_accepts_holdout_year(self):
        r={'id':'x','years':{str(y):dict(pnl=1,hits=0,risk_pass=True) for y in (2022,2023,2024,2025)}}
        self.assertEqual(choose([r]),'x')
        r['years']['2026']=dict(pnl=1e8,hits=12,risk_pass=True)
        with self.assertRaises(ValueError):choose([r])


if __name__=='__main__':unittest.main()
