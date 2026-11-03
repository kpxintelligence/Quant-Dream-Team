import copy
from datetime import datetime, timedelta, timezone
import unittest

from quant_core.diversified_research import Budget, ETFS
from quant_core.recovery_research import RecoveryAccount, RecoveryPolicy, grid, select, simulate


def fixture():
    days = []
    current = datetime(2021, 1, 1, 14, 30, tzinfo=timezone.utc)
    while current.year <= 2025:
        if current.weekday() < 5:
            days.append(current)
        current += timedelta(days=1)
    return {'etf':{s:[dict(date=d.date().isoformat(), open_t=int(d.timestamp()),
                         close_t=int(d.timestamp())+6*3600,
                         o=100+i*(.04 if s=='GLD' else .001),
                         c=100+i*(.04 if s=='GLD' else .001),
                         h=100.1+i*(.04 if s=='GLD' else .001),
                         l=99.9+i*(.04 if s=='GLD' else .001))
                     for i,d in enumerate(days)] for s in ETFS}}


class RecoveryResearchTests(unittest.TestCase):
    def account(self, multiple=4, cooldown=5, permanent=False, cost=0):
        return RecoveryAccount(RecoveryPolicy(multiple, cooldown), Budget(fx=1,fee=cost,slip=cost),
                               planned_months=12, permanent=permanent, record=True)

    def test_grid_is_bounded_and_no_arbitrary_policy(self):
        self.assertEqual(len(grid()),12)
        with self.assertRaises(ValueError):RecoveryPolicy(100,0)
        with self.assertRaises(ValueError):self.account(cooldown=-1)

    def test_fee_aware_cap_reserves_future_expenses_and_no_borrowing(self):
        a=self.account(cost=.001)
        a.resize({'etf:GLD':100},{'GLD':.9},0,True)
        eq=a.value({'etf:GLD':100});gross=a.positions['etf:GLD']['q']*100
        self.assertLessEqual(gross,4*(eq-9_000_000-60_000-50_000)+1e-5)
        self.assertGreater(a.cash,0)
        self.assertAlmostEqual(a.decisions[0]['projected_cost'],10_000_000-eq,places=6)
        self.assertGreater(a.fees,0)

    def test_high_watermark_and_loss_do_not_reset_on_resume(self):
        a=self.account()
        a.trade('etf:GLD',10_000,100,0,'entry')
        a.mark(1,{'etf:GLD':120},'close')
        peak=a.peak
        a.previous_close=a.value({'etf:GLD':40}) # Isolate soft drawdown, not daily loss.
        a.mark(2,{'etf:GLD':40},'close')
        self.assertEqual(a.state,'PAUSE_PENDING')
        a.liquidate_pending({'etf:GLD':40},3,0)
        self.assertFalse(a.resume(4,4))
        self.assertTrue(a.resume(5,5))
        a.mark(5,{'etf:GLD':40},'reentry')
        self.assertEqual(a.state,'RECOVERY')
        self.assertIsNone(a.pending) # The old 800k loss must not immediately pause again.
        self.assertEqual(a.peak,peak)
        self.assertEqual(a.floor,peak-1_000_000)

    def test_daily_trigger_still_operates_in_recovery(self):
        a=self.account()
        a.state='RECOVERY'
        a.trade('etf:GLD',10_000,100,0,'entry')
        a.previous_close=10_000_000
        a.mark(1,{'etf:GLD':79},'close')
        self.assertEqual(a.pending,'daily_loss')

    def test_hard_floor_is_terminal_and_gap_is_not_clipped(self):
        a=self.account()
        a.trade('etf:GLD',20_000,100,0,'entry')
        a.mark(1,{'etf:GLD':40},'open')
        a.liquidate_pending({'etf:GLD':40},1,0)
        self.assertEqual(a.state,'DEAD')
        self.assertGreater(a.dd,1_000_000)
        self.assertFalse(a.resume(100,100))
        self.assertFalse(a.resize({'etf:GLD':100},{'GLD':.9},100,True))

    def test_month_and_year_end_keep_peak_and_reconcile_cash(self):
        a=self.account()
        a.trade('etf:GLD',10_000,100,0,'entry')
        prices={'etf:GLD':110}
        a.mark(1,prices,'close')
        peak=a.peak
        a.close(prices,1767214800,'monthly_realization') # 2025-12-31
        a.month_end(1767214800,prices)
        a.mark(1767214800,prices,'settled')
        a.mark(1767387600,prices,'new_year')
        self.assertEqual(a.peak,peak)
        self.assertEqual(a.expense_reserve,55_000)
        self.assertAlmostEqual(a.monthly[0]['pnl'],a.monthly[0]['realized'])
        self.assertAlmostEqual(a.cash-10_000_000,a.realized)

    def test_prior_peak_used_for_low_before_later_high_close(self):
        a=self.account()
        a.trade('etf:GLD',1000,100,0,'entry')
        a.mark(1,{'etf:GLD':200},'close',{'etf:GLD':99})
        self.assertEqual(a.adverse,1000)
        self.assertEqual(a.peak,10_100_000)

    def test_matched_permanent_does_not_resume(self):
        a=self.account(permanent=True)
        a.trade('etf:GLD',10_000,100,0,'entry')
        a.mark(1,{'etf:GLD':70},'close')
        a.liquidate_pending({'etf:GLD':70},2,0)
        self.assertEqual(a.state,'PARKED')
        self.assertFalse(a.resume(100,100))

    def test_total_loss_snapshot_multiple_one_fits_budget(self):
        a=self.account(multiple=1,cost=.001)
        a.resize({'etf:GLD':100},{'GLD':.9},0,True)
        self.assertLess(a.stress['100']['loss_thb']+a.expense_reserve,1_000_000)

    def test_increases_are_blocked_but_daily_reductions_are_allowed(self):
        a=self.account()
        self.assertFalse(a.resize({'etf:GLD':100},{'GLD':.9},0,False))
        a.resize({'etf:GLD':100},{'GLD':.9},0,True)
        old=a.positions['etf:GLD']['q']
        a.cash-=300_000 # Simulated loss leaves less cushion.
        self.assertTrue(a.resize({'etf:GLD':100},{'GLD':.9},1,False))
        self.assertLess(a.positions['etf:GLD']['q'],old)

    def test_future_price_changes_leave_every_prior_decision_unchanged(self):
        data=fixture();policy=RecoveryPolicy(4,5)
        first=simulate(data,policy,'2022-01-01','2022-12-31',12,record=True)
        changed=copy.deepcopy(data)
        for s in ETFS:
            for r in changed['etf'][s]:
                if r['date']>='2022-07-01':
                    for k in ('o','h','l','c'):r[k]*=3
        second=simulate(changed,policy,'2022-01-01','2022-12-31',12,record=True)
        cutoff=int(datetime(2022,7,1,tzinfo=timezone.utc).timestamp())
        for key in ('trace','events','decisions'):
            self.assertEqual([r for r in first[key] if r['t']<cutoff],
                             [r for r in second[key] if r['t']<cutoff])

    def test_continuous_account_does_not_reset_years_and_preserves_monthly_identity(self):
        r=simulate(fixture(),RecoveryPolicy(2,5),'2022-01-01','2025-12-31',48,record=True)
        self.assertEqual(r['metrics']['months'],48)
        self.assertAlmostEqual(sum(m['pnl'] for m in r['monthly']),r['metrics']['pnl'])
        self.assertTrue(all(abs(m['pnl']-m['realized'])<1e-5 for m in r['monthly']))
        self.assertEqual(r['trace'][-1]['positions'],{})
        peaks=[p['peak'] for p in r['trace']]
        self.assertEqual(peaks,sorted(peaks))
        self.assertAlmostEqual(r['metrics']['opex'],240_000)

    def test_selector_rejects_2026_and_cash_fallback_is_explicit(self):
        monthly=[dict(month=f'{y}-{m:02d}') for y in range(2022,2026) for m in range(1,13)]
        trials=[dict(id='x',metrics=dict(pnl=1,hits=1,risk_pass=False),monthly=monthly)]
        self.assertEqual(select(trials),('CASH','x'))
        trials[0]['metrics']['risk_pass']=True
        self.assertEqual(select(trials),('x','x'))
        trials[0]['monthly'].append(dict(month='2026-01'))
        with self.assertRaises(ValueError):select(trials)


if __name__=='__main__':unittest.main()
