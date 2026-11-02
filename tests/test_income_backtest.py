"""Synthetic treasury/withdrawal checks, not evidence of investment returns."""
from copy import deepcopy
from dataclasses import replace
import unittest

from quant_core.income_backtest import Assumptions,Component,simulate


def component(name,capital,values,closed_on=None,expected=None):
    return Component(name,capital,[{'date':d,'equity_thb':v} for d,v in values],
                     tuple(expected or [d for d,_ in values]),closed_on)


class IncomeBacktestTests(unittest.TestCase):
    def test_cash_withdrawals_reduce_units_not_investment_nav(self):
        a=Assumptions(capital_thb=1_000_000,monthly_expense_thb=0,end='2024-03-31')
        r=simulate([],1_000_000,a);m=r['metrics']
        self.assertEqual(m['final_thb'],250_000)
        self.assertEqual(m['withdrawal_paid_thb'],750_000)
        self.assertEqual(m['net_pnl_thb'],0)
        self.assertEqual(m['cashflow_adjusted_return_pct'],0)
        self.assertEqual(m['max_eod_drawdown_pct'],0)
        self.assertEqual(m['principal_decline_thb'],750_000)
        self.assertTrue(all(d['unit_nav']==1 for d in r['daily']))

    def test_expenses_charged_once_and_monthly_equity_reconciles(self):
        a=Assumptions(capital_thb=600_000,end='2024-02-29')
        r=simulate([],600_000,a);m=r['metrics']
        self.assertEqual(m['final_thb'],90_000)
        self.assertEqual(m['net_pnl_thb'],-10_000)
        self.assertEqual(m['expenses_paid_thb'],10_000)
        self.assertEqual(m['expense_payable_thb'],0)
        self.assertEqual(sum(x['investment_pnl_thb'] for x in r['monthly']),-10_000)
        for row in r['monthly']:
            self.assertEqual(row['start_equity_thb']+row['investment_pnl_thb']-row['withdrawal_paid_thb'],row['end_equity_thb'])

    def test_transfer_is_delayed_and_does_not_create_profit(self):
        c=component('yield',400_000,[('2024-01-01',400_000),('2024-01-10',500_000),('2024-02-29',500_000)],'2024-01-10')
        a=Assumptions(capital_thb=500_000,monthly_withdrawal_thb=50_000,monthly_expense_thb=0,end='2024-02-29')
        r=simulate([c],100_000,a);d={v['date']:v for v in r['daily']}
        self.assertEqual(d['2024-01-12']['reserve_thb'],100_000)
        self.assertEqual(d['2024-01-13']['reserve_thb'],200_000)
        self.assertEqual(d['2024-01-12']['equity_thb'],d['2024-01-13']['equity_thb'])
        self.assertEqual(d['2024-01-13']['component_equity_thb']['yield'],400_000)
        self.assertEqual(r['metrics']['net_pnl_thb'],100_000)
        self.assertEqual(r['metrics']['reserve_final_thb'],100_000)

    def test_year_end_profit_cannot_pay_an_earlier_withdrawal(self):
        c=component('etf',390_000,[('2024-01-01',390_000),('2024-01-31',590_000)],'2024-01-31')
        a=Assumptions(capital_thb=400_000,monthly_expense_thb=0,end='2024-01-31')
        r=simulate([c],10_000,a);m=r['metrics']
        self.assertEqual(m['withdrawal_paid_thb'],10_000)
        self.assertEqual(m['withdrawal_shortfall_thb'],240_000)
        self.assertEqual(m['first_shortfall_month'],'2024-01')
        self.assertEqual(m['pending_profit_transfers_thb'],200_000)
        self.assertEqual(r['pending_profit_transfers'][0]['available_on'],'2024-02-03')
        self.assertEqual(m['net_pnl_thb'],200_000)

    def test_unpaid_cost_is_a_liability_and_cannot_fund_withdrawals(self):
        c=component('invested',1000,[('2024-01-01',1000),('2024-02-29',1000)])
        a=Assumptions(capital_thb=1000,monthly_withdrawal_thb=100,monthly_expense_thb=10,end='2024-02-29')
        m=simulate([c],0,a)['metrics']
        self.assertEqual(m['withdrawal_paid_thb'],0)
        self.assertEqual(m['expense_payable_thb'],20)
        self.assertEqual(m['net_pnl_thb'],-20)
        self.assertEqual(m['final_thb'],980)

    def test_cash_receipt_settles_old_expenses_before_distribution(self):
        c=component('yield',1000,[('2024-01-01',1000),('2024-02-10',1100),('2024-02-29',1100)],'2024-02-10')
        a=Assumptions(capital_thb=1000,monthly_withdrawal_thb=50,monthly_expense_thb=10,end='2024-02-29')
        r=simulate([c],0,a);m=r['metrics']
        self.assertEqual(m['withdrawal_paid_thb'],50)  # No catch-up of missed January payment.
        self.assertEqual(m['expenses_paid_thb'],20)
        self.assertEqual(m['expense_payable_thb'],0)
        self.assertEqual(m['reserve_final_thb'],30)
        self.assertEqual(m['net_pnl_thb'],80)

    def test_no_sweep_of_principal_or_account_that_trades_again(self):
        c=component('loss',1000,[('2024-01-01',900),('2024-01-31',900)],'2024-01-01')
        a=Assumptions(capital_thb=1100,monthly_withdrawal_thb=50,monthly_expense_thb=0,end='2024-01-31')
        r=simulate([c],100,a)
        self.assertEqual(r['profit_release_schedule'],[])
        self.assertEqual(r['metrics']['net_pnl_thb'],-100)
        with self.assertRaises(ValueError):
            component('active',1000,[('2024-01-01',1100),('2024-01-31',1200)],'2024-01-01')

    def test_future_prices_do_not_change_prior_distributions(self):
        a=Assumptions(capital_thb=2000,monthly_withdrawal_thb=100,monthly_expense_thb=0,end='2024-02-29')
        c=component('etf',1000,[('2024-01-01',1000),('2024-01-31',1100),('2024-02-29',1200)],'2024-02-29')
        later=component('etf',1000,[('2024-01-01',1000),('2024-01-31',1100),('2024-02-29',2000)],'2024-02-29')
        one=simulate([c],1000,a);two=simulate([later],1000,a)
        self.assertEqual(one['monthly'][0],two['monthly'][0])
        self.assertEqual(one['daily'][:31],two['daily'][:31])

    def test_allocation_and_calendar_integrity_and_input_immutability(self):
        c=component('etf',1000,[('2024-01-02',995),('2024-01-31',1100)],'2024-01-31')
        a=Assumptions(capital_thb=2000,monthly_withdrawal_thb=0,monthly_expense_thb=0,end='2024-01-31')
        copy=deepcopy(c.daily);simulate([c],1000,a);self.assertEqual(c.daily,copy)
        with self.assertRaises(ValueError):simulate([c],2000,a)
        with self.assertRaises(ValueError):simulate([c,c],0,a)
        with self.assertRaises(ValueError):
            component('missing',1000,[('2024-01-02',1000)],expected=['2024-01-02','2024-01-03'])
        with self.assertRaises(ValueError):
            component('duplicate',1000,[('2024-01-02',1000),('2024-01-02',1000)])
        with self.assertRaises(ValueError):replace(a,monthly_expense_thb=float('nan'))
        with self.assertRaises(ValueError):replace(a,transfer_delay_days=0)
        with self.assertRaises(ValueError):replace(a,end='2024-01-30')


if __name__=='__main__':unittest.main()
