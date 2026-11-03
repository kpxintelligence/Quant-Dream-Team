import copy
from datetime import datetime,timedelta,timezone
import json
import unittest

from quant_core.diversified_research import Budget
from quant_core.etf_research import Strategy,UNIVERSE,choose,monthly_weights,signal,simulate
from scripts.fetch_etf_history import parse,validate
from scripts.validate_etf_research import audit


def fixture():
    days=[];day=datetime(2021,1,1,14,30,tzinfo=timezone.utc)
    while day.date().isoformat()<='2026-10-30':
        if day.weekday()<5:days.append(day)
        day+=timedelta(days=1)
    return {'etf':{s:[dict(date=d.date().isoformat(),open_t=int(d.timestamp()),close_t=int(d.timestamp())+21600,
                          o=100+i*.01,h=100.1+i*.01,l=99.9+i*.01,c=100+i*.01,v=1000000)
                        for i,d in enumerate(days)] for s in UNIVERSE}}


class ETFResearchTests(unittest.TestCase):
    def test_new_comparison_is_bounded(self):
        for args in [('sector',5,1),('sector',63,20),('future',0,0)]:
            with self.assertRaises(ValueError):Strategy(*args)

    def test_momentum_requires_outperforming_defensive_asset(self):
        d=fixture();p=Strategy('sector',63,3)
        self.assertEqual(monthly_weights(d,260,p),{'SGOV':1.})
        for s in ('XLB','XLC'):
            for i,r in enumerate(d['etf'][s]):
                for k in ('o','h','l','c'):r[k]*=1+i*.001
        w=monthly_weights(d,260,p)
        self.assertAlmostEqual(w['XLB'],1/3);self.assertAlmostEqual(w['XLC'],1/3)
        self.assertAlmostEqual(w['SGOV'],1/3)
        self.assertEqual(monthly_weights(d,260,Strategy('sector',63,1)),{'XLB':1.})

    def test_future_prices_cannot_change_signal(self):
        d=fixture();p=Strategy('balanced');expected=monthly_weights(d,260,p)
        changed=copy.deepcopy(d)
        for rs in changed['etf'].values():
            for r in rs[260:]:
                for k in ('o','h','l','c'):r[k]*=10
        self.assertEqual(expected,monthly_weights(changed,260,p))

    def test_trend_exit_happens_between_rebalances_without_replacement(self):
        d=fixture();p=Strategy('sector',63,1)
        d['etf']['XLK'][259]['c']=50
        w,reason=signal(d,260,p,{'XLK':.8,'SGOV':.2},False)
        self.assertEqual(w,{'SGOV':1.});self.assertEqual(reason,'trend_exit')
        w2,reason2=signal(d,261,p,w,False)
        self.assertEqual(w2,w);self.assertEqual(reason2,'carry')

    def test_total_return_account_reconciles_independently_at_all_caps(self):
        d=fixture()
        for cap in (.5,.75,.99):
            for cost in (.0005,.001):
                r=simulate(d,Strategy('balanced'),cap,'2026-01-01','2026-10-30',10,Budget(fee=cost,slip=cost))
                checks=audit(r,d)
                self.assertEqual(checks['months'],10)
                self.assertEqual(checks['signal_days_independently_rebuilt'],len(r['plans']))
                self.assertLessEqual(r['metrics']['max_posttrade_exposure_pct'],100*cap+1e-6)

    def test_selection_rejects_test_period_and_requires_both_costs(self):
        months=[dict(month=f'{y}-{m:02}') for y in range(2022,2026) for m in range(1,13)]
        c=dict(metrics=dict(pnl=100,hits=1,risk_pass=True),monthly=months)
        cases={'a':{'base':copy.deepcopy(c),'double_cost':copy.deepcopy(c)}}
        self.assertEqual(choose(cases)['selected'],'a')
        cases['a']['double_cost']['metrics']['risk_pass']=False
        self.assertEqual(choose(cases)['selected'],'CASH')
        cases['a']['base']['monthly']=[dict(month='2026-01')]
        with self.assertRaises(ValueError):choose(cases)

    def test_data_validation_rejects_bad_calendars_and_nonfinite_bars(self):
        d=fixture();dates=[r['date'] for r in d['etf']['SPY']]
        validate(d,dates)
        bad=copy.deepcopy(d);bad['etf']['JEPI'].pop()
        with self.assertRaises(ValueError):validate(bad,dates)
        bad=copy.deepcopy(d);bad['etf']['JEPI'][0]['h']=bad['etf']['JEPI'][0]['c']-1e-14
        self.assertEqual(len(validate(bad,dates)),1)
        bad['etf']['JEPI'][0]['h']=bad['etf']['JEPI'][0]['c']-1
        with self.assertRaises(ValueError):validate(bad,dates)
        d['etf']['XLK'][0]['c']=float('nan')
        with self.assertRaises(ValueError):validate(d,dates)

    def test_source_adjustment_applies_once_and_missing_bars_fail(self):
        t=int(datetime(2026,1,2,14,30,tzinfo=timezone.utc).timestamp())
        body={'chart':{'error':None,'result':[{'timestamp':[t], 'indicators':{
            'quote':[dict(open=[100],high=[110],low=[90],close=[100],volume=[1])],
            'adjclose':[{'adjclose':[50]}]}}]}}
        schedule={'2026-01-02':(t,t+21600)}
        row=parse(json.dumps(body).encode(),schedule)[0]
        self.assertEqual((row['o'],row['c'],row['raw_close']),(50,50,100))
        schedule['2026-01-05']=(t+3*86400,t+3*86400+21600)
        with self.assertRaises(ValueError):parse(json.dumps(body).encode(),schedule)


if __name__=='__main__':unittest.main()
