"""Deterministic execution/risk/causality tests; synthetic prices are NOT performance evidence."""
from datetime import datetime, timedelta
import unittest
from zoneinfo import ZoneInfo

from quant_core.day_backtest import (Assumptions, Bar, Config, SYMBOLS, exit_quote,
    first_signal, grid, helpers, market_fill, month_shift, pick_training, simulate)


def session(day):
    o = int(datetime.fromisoformat(day+'T09:30').replace(tzinfo=ZoneInfo('America/New_York')).timestamp())
    return {'open':o,'close':o+23400}


class DayBacktestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.entry,cls.exit = helpers({d:session(d) for d in ('2024-01-02','2024-01-31','2024-02-01','2024-02-02')})

    def case(self, dates=('2024-01-31',), symbols=('AAPL',), gap=None):
        sessions = {d:session(d) for d in dates}
        days,signals = {},{}
        for d,ses in sessions.items():
            t = ses['open']+1200
            days[d] = {s:[Bar(ses['open']+i*300,100,100.1,99.9,100,1e6) for i in range(4)]+[Bar(t,100,100.1,99.9,100,1e6),
                          Bar(t+300,gap or 100,100 if not gap else gap+1,
                              96 if not gap else gap-1,97 if not gap else gap,1e6),
                          Bar(ses['close']-300,99,100,98,99,1e6)] for s in symbols}
            for s in SYMBOLS:
                days[d].setdefault(s,[])
            signals[d] = {(s,15):{'t':t,'price':100,'or_high':100,'or_low':94,'prior_volume':1e6}
                          for s in symbols}
        return days,sessions,signals

    def test_grid_is_fixed_before_selection(self):
        self.assertEqual(len(grid()),126)
        self.assertEqual(len({c.name for c in grid()}),126)
        self.assertEqual(month_shift('2024-01',-3),'2023-10')

    def test_signal_only_after_close_and_future_prices_do_not_change_it(self):
        ses=session('2024-01-02'); o=ses['open']
        bars=[Bar(o+i*300,100,101,99,100,10000) for i in range(3)]
        bars += [Bar(o+900,100,103,100,102,20000),Bar(o+1200,102,104,101,103,20000)]
        one=first_signal(self.entry,'AAPL',bars,15,ses)
        self.assertEqual(one['t'],o+1200)
        future=bars+[Bar(o+1500,103,10000,1,9999,1e9)]
        self.assertEqual(one,first_signal(self.entry,'AAPL',future,15,ses))
        # A signal exists without seeing any future execution bar.
        self.assertEqual(one,first_signal(self.entry,'AAPL',bars[:-1],15,ses))
        self.assertIsNone(first_signal(self.entry,'AAPL',bars[1:],15,ses))

    def test_ambiguous_bar_and_gap_are_adverse(self):
        self.assertEqual(exit_quote(Bar(0,100,110,90,105,100),95,105),(95,'stop'))
        self.assertEqual(exit_quote(Bar(0,80,90,75,85,100),95,105),(80,'stop_gap'))
        self.assertEqual(exit_quote(Bar(0,120,125,115,120,100),95,105),(105,'target_gap'))
        self.assertIsNone(exit_quote(Bar(0,100,110,90,105,100),95,105,opening_only=True))

    def test_fills_costs_and_risk_are_accounted_and_gap_is_not_capped(self):
        data=self.case()
        result=simulate(*data,self.exit,{'2024-01':Config(universe='AAPL')})
        t=result['trades'][0]
        self.assertEqual(t['entry'],100.1)
        self.assertLess(t['exit'],97)
        self.assertLessEqual(t['planned_risk_usd'],t['risk_budget_usd'])
        self.assertLessEqual(t['cost'],1_000_000/35*.25+.01)
        self.assertAlmostEqual(result['metrics']['final_thb'],1_000_000+t['pnl_thb'],places=2)
        self.assertGreater(result['metrics']['fees_thb'],0)
        gap=simulate(*self.case(gap=80),self.exit,{'2024-01':Config(universe='AAPL')})
        self.assertGreater(-gap['trades'][0]['pnl_usd'],gap['trades'][0]['planned_risk_usd'])

    def test_hard_halt_persists_across_months(self):
        data=self.case(dates=('2024-01-31','2024-02-01','2024-02-02'),symbols=('AAPL','MSFT','NVDA'),gap=70)
        result=simulate(*data,self.exit,{'2024-01':Config(),'2024-02':Config()})
        self.assertTrue(result['metrics']['hard_halt'])
        self.assertGreater(result['metrics']['max_drawdown_pct'],10)
        self.assertEqual(result['metrics']['trades'],3)
        self.assertTrue(all(t['entry_time'].startswith('2024-01-31') for t in result['trades']))
        self.assertEqual(result['daily'][-1]['equity_thb'],result['daily'][0]['equity_thb'])

    def test_daily_loss_halts_new_entries(self):
        days,sessions,signals=self.case(symbols=('AAPL','MSFT'),gap=80)
        d='2024-01-31'; later=sessions[d]['open']+1800
        signals[d][('MSFT',15)]['t']=later
        days[d]['MSFT'].insert(6,Bar(later,100,100.1,99.9,100,1e6))
        result=simulate(days,sessions,signals,self.exit,{'2024-01':Config()})
        self.assertEqual(result['metrics']['trades'],1)
        self.assertGreater(result['metrics']['rejected_signals']['risk_or_time_halt'],0)

    def test_soft_drawdown_reduces_risk_before_hard_halt(self):
        dates=tuple((datetime(2024,1,2)+timedelta(days=i)).date().isoformat() for i in range(30))
        data=self.case(dates=dates,symbols=('AAPL','MSFT','NVDA'))
        result=simulate(*data,self.exit,{'2024-01':Config(),'2024-02':Config()})
        self.assertGreater(result['metrics']['soft_sized_trades'],0)
        self.assertTrue(result['metrics']['hard_halt'])
        self.assertLess(result['trades'][-1]['risk_budget_usd'],result['trades'][0]['risk_budget_usd']*.55)

    def test_training_never_receives_the_month_being_selected(self):
        from unittest.mock import patch
        from quant_core.day_backtest import experiment
        dates=[month_shift('2024-01',i)+'-02' for i in range(-3,12)]
        days={d:{} for d in dates}
        calls=[]
        def fake_sim(data,sessions,signals,exit_,selection,a,detail=True,**kwargs):
            calls.append(sorted(data))
            return {'metrics':{'final_thb':1_000_001,'initial_thb':1_000_000,'return_pct':.0001},
                    'daily':[],'trades':[]}
        with patch('quant_core.day_backtest.simulate',side_effect=fake_sim):
            result=experiment(days,{}, {},self.exit,progress=lambda s:None)
        for i,selection in enumerate(result['selection']):
            for training in calls[i*126:(i+1)*126]:
                self.assertLess(max(training),selection['month']+'-01')
                self.assertEqual(len(training),3)

    def test_cannot_spend_profit_from_later_in_same_bar(self):
        days,sessions,signals=self.case(symbols=('AAPL','MSFT'))
        d='2024-01-31'; t=sessions[d]['open']+1200
        for s in ('AAPL','MSFT'):
            days[d][s][4]=Bar(t,100,200,100,200,1e6)
            signals[d][(s,15)].update(or_high=100,or_low=99.8)
        a=Assumptions(capital_thb=35000,fee=0,slippage=0,position_fraction=.8)
        result=simulate(days,sessions,signals,self.exit,{'2024-01':Config()},a)
        self.assertLessEqual(sum(t['cost'] for t in result['trades']),900)

    def test_flat_by_and_cash_candidate(self):
        days,sessions,signals=self.case()
        d='2024-01-31'
        days[d]['AAPL'][5]=Bar(sessions[d]['open']+1500,100,100.2,99.8,100,1e6)
        result=simulate(days,sessions,signals,self.exit,{'2024-01':Config(universe='AAPL')})
        self.assertEqual(result['trades'][0]['reason'],'data_gap')
        cash=simulate(days,sessions,signals,self.exit,{})
        self.assertEqual(cash['metrics']['final_thb'],1_000_000)
        self.assertEqual(cash['metrics']['trades'],0)
        self.assertEqual(pick_training([{'strategy':'A','final_thb':990000,'return_pct':-1}]),'CASH')

    def test_no_flat_by_price_aborts_instead_of_fabricating_exit(self):
        days,sessions,signals=self.case()
        d='2024-01-31'
        days[d]['AAPL']=days[d]['AAPL'][:5]
        with self.assertRaisesRegex(ValueError,'flat-by'):
            simulate(days,sessions,signals,self.exit,{'2024-01':Config(universe='AAPL')})

    def test_data_outage_keeps_real_exposure_until_next_observed_open(self):
        days,sessions,signals=self.case(dates=('2024-01-31','2024-02-01'))
        days['2024-01-31']['AAPL']=days['2024-01-31']['AAPL'][:5]
        result=simulate(days,sessions,signals,self.exit,{'2024-01':Config(universe='AAPL'),'2024-02':None})
        self.assertEqual(result['metrics']['outage_position_nights'],1)
        self.assertEqual(result['metrics']['trades'],1)
        self.assertEqual(result['trades'][0]['reason'],'data_gap_overnight')
        self.assertTrue(result['trades'][0]['exit_time'].startswith('2024-02-01T14:30'))

    def test_minute_execution_does_not_wait_for_five_minute_close(self):
        days,sessions,signals=self.case()
        d='2024-01-31'; o=sessions[d]['open']
        days[d]['AAPL']=[Bar(o+i*60,100,100.1,99.9,100,1e6,1) for i in range(21)]
        days[d]['AAPL'].append(Bar(o+1260,100,104,99.9,103,1e6,1))
        result=simulate(days,sessions,signals,self.exit,{'2024-01':Config(universe='AAPL')},bar_seconds=60)
        t=result['trades'][0]
        self.assertEqual(t['reason'],'target')
        self.assertEqual(datetime.fromisoformat(t['exit_time']).timestamp(),o+1320)

    def test_invalid_capital_and_rounding(self):
        with self.assertRaises(ValueError):
            Assumptions(capital_thb=float('nan'))
        with self.assertRaises(ValueError):
            Assumptions(thb_per_usd=0)
        self.assertGreaterEqual(market_fill(100.001,'buy',Assumptions()),100.101)

    def test_ten_million_research_capital_reaches_every_training_and_test_account(self):
        from unittest.mock import patch
        from quant_core.day_backtest import experiment
        from quant_core.growth import POLICY
        from scripts.run_day_trader_backtest import parse_args
        args=parse_args(['--capital-thb','10000000'])
        self.assertNotEqual(args.output,parse_args([]).output)
        self.assertEqual(args.output.name,'day-trader-2024-10000000thb')
        policy_before=dict(POLICY)
        capitals=[]
        dates=[month_shift('2024-01',i)+'-02' for i in range(-3,12)]
        def fake_sim(data,sessions,signals,exit_,selection,a,**kwargs):
            capitals.append(a.capital_thb)
            return {'metrics':{'initial_thb':a.capital_thb,'final_thb':a.capital_thb-1,'return_pct':-.00001},
                    'daily':[],'trades':[]}
        with patch('quant_core.day_backtest.simulate',side_effect=fake_sim):
            report=experiment({d:{} for d in dates},{},{},self.exit,
                              Assumptions(capital_thb=args.capital_thb),progress=lambda s:None)
        self.assertTrue(capitals)
        self.assertEqual(set(capitals),{10_000_000})
        # Comparing a 10m training account with the old 1m cash baseline would select a loser.
        self.assertTrue(all(s['selected']=='CASH' for s in report['selection']))
        self.assertEqual(report['best_including_cash'],'CASH')
        self.assertTrue(report['research_scope']['exceeds_growth_capital_limit'])
        self.assertFalse(report['research_scope']['changes_growth_book'])
        self.assertEqual(POLICY,policy_before)

    def test_volume_cap_makes_larger_capital_non_linear(self):
        days,sessions,signals=self.case()
        signals['2024-01-31'][('AAPL',15)]['prior_volume']=10_000
        selection={'2024-01':Config(universe='AAPL')}
        small=simulate(days,sessions,signals,self.exit,selection,Assumptions(capital_thb=1_000_000))
        large=simulate(days,sessions,signals,self.exit,selection,Assumptions(capital_thb=10_000_000))
        self.assertLess(small['trades'][0]['qty'],100)
        self.assertEqual(large['trades'][0]['qty'],100)
        self.assertNotAlmostEqual(large['metrics']['net_pnl_thb'],10*small['metrics']['net_pnl_thb'])
        self.assertAlmostEqual(large['metrics']['final_thb'],10_000_000+large['trades'][0]['pnl_thb'],places=2)

    def test_monthly_income_uses_actual_capital_and_includes_idle_months(self):
        from scripts.run_day_trader_backtest import monthly, monthly_summary
        result={'metrics':{'initial_thb':10_000_000},'daily':[
            {'date':'2024-01-31','equity_thb':10_000_100},
            {'date':'2024-02-29','equity_thb':9_999_700},
            {'date':'2024-03-28','equity_thb':9_999_700}]}
        rows=monthly(result)
        self.assertEqual([r['pnl_thb'] for r in rows],[100,-400,0])
        summary=monthly_summary(result)
        self.assertEqual(summary['average_monthly_pnl_thb'],-100)
        self.assertEqual((summary['positive_months'],summary['negative_months'],summary['zero_pnl_months']),(1,1,1))
        self.assertEqual(summary['worst_month']['month'],'2024-02')

    def test_offline_gate_override_keeps_stops_and_does_not_change_growth_policy(self):
        from quant_core.day_backtest import ResearchRisk
        from quant_core.growth import POLICY
        original=dict(POLICY)
        data=self.case(dates=('2024-01-31','2024-02-01','2024-02-02'),symbols=('AAPL','MSFT','NVDA'),gap=70)
        selection={'2024-01':Config(),'2024-02':Config()}
        normal=simulate(*data,self.exit,selection)
        relaxed=simulate(*data,self.exit,selection,risk_controls=ResearchRisk(
            daily_loss_pct=None,soft_drawdown_pct=None,hard_drawdown_pct=None))
        self.assertTrue(normal['metrics']['hard_halt'])
        self.assertFalse(relaxed['metrics']['hard_halt'])
        self.assertGreater(relaxed['metrics']['trades'],normal['metrics']['trades'])
        self.assertTrue(all(t['reason']=='stop_gap' for t in relaxed['trades']))
        self.assertGreater(relaxed['metrics']['max_drawdown_pct'],normal['metrics']['max_drawdown_pct'])
        self.assertEqual(POLICY,original)

    def test_wider_stop_preserves_target_and_capital_risk_budget(self):
        data=self.case();selection={'2024-01':Config(universe='AAPL')}
        normal=simulate(*data,self.exit,selection)['trades'][0]
        wide=simulate(*data,self.exit,selection,Assumptions(stop_distance_multiplier=1.5))['trades'][0]
        self.assertEqual(wide['target'],normal['target'])
        self.assertAlmostEqual(wide['signal_price']-wide['stop'],1.5*(normal['signal_price']-normal['stop']))
        self.assertLess(wide['qty'],normal['qty'])
        self.assertEqual(wide['risk_budget_usd'],normal['risk_budget_usd'])
        self.assertLessEqual(wide['planned_risk_usd'],wide['risk_budget_usd'])

    def test_later_flat_buffer_uses_real_minute_and_stays_intraday(self):
        days,sessions,signals=self.case();d='2024-01-31';o=sessions[d]['open']
        days[d]['AAPL']=[Bar(o+i*60,100,100.1,99.9,100,1e6,1) for i in range(390)]
        selection={'2024-01':Config(universe='AAPL')}
        normal=simulate(days,sessions,signals,self.exit,selection,bar_seconds=60)['trades'][0]
        late=simulate(days,sessions,signals,self.exit,selection,Assumptions(flat_buffer_seconds=60),bar_seconds=60)['trades'][0]
        self.assertEqual(datetime.fromisoformat(late['exit_time']).timestamp(),sessions[d]['close']-60)
        self.assertEqual(datetime.fromisoformat(normal['exit_time']).timestamp(),sessions[d]['close']-300)
        self.assertEqual(late['reason'],'flat_by')

    def test_reselection_propagates_experiment_controls_and_costs(self):
        from unittest.mock import patch
        from quant_core.day_backtest import ResearchRisk,select_monthly
        dates=[month_shift('2024-01',i)+'-02' for i in range(-3,12)]
        risk=ResearchRisk(hard_drawdown_pct=None)
        assumptions=Assumptions(capital_thb=10000000,fee=.0002,slippage=.0002)
        calls=[]
        def fake(data,sessions,signals,exit_,selection,a,**kwargs):
            self.assertIs(a,assumptions)
            self.assertIs(kwargs['risk_controls'],risk)
            calls.append(sorted(data))
            return {'metrics':{'initial_thb':a.capital_thb,'final_thb':a.capital_thb-1,'return_pct':-.00001}}
        with patch('quant_core.day_backtest.simulate',side_effect=fake):
            chosen,log=select_monthly({d:{} for d in dates},{},{},self.exit,assumptions,
                                      progress=lambda s:None,risk_controls=risk)
        self.assertTrue(all(c is None for c in chosen.values()))
        for i,s in enumerate(log):
            self.assertTrue(all(max(d)<s['month']+'-01' for d in calls[i*126:(i+1)*126]))


if __name__=='__main__':
    unittest.main()
