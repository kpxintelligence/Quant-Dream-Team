"""Offline capital aggregation and reserve-funded withdrawals, never broker state.

Components must be rerun at their allocated capital. Cash sweeps occur only after
an engine permanently closes; later position sizing cannot use the swept cash.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP


def cents(value):
    if isinstance(value, bool):
        raise ValueError('Boolean is not money')
    n=Decimal(str(value))
    if not n.is_finite():
        raise ValueError('Non-finite money')
    return int((n*100).quantize(Decimal('1'),rounding=ROUND_HALF_UP))


@dataclass(frozen=True)
class Assumptions:
    capital_thb:float=10_000_000
    monthly_withdrawal_thb:float=250_000
    monthly_expense_thb:float=5_000
    transfer_delay_days:int=3
    start:str='2024-01-01'
    end:str='2024-12-31'

    def __post_init__(self):
        if cents(self.capital_thb)<=0:
            raise ValueError('Capital must be positive')
        for k in ('monthly_withdrawal_thb','monthly_expense_thb'):
            if cents(getattr(self,k))<0:
                raise ValueError('Negative '+k)
        if (isinstance(self.transfer_delay_days,bool) or not isinstance(self.transfer_delay_days,int)
                or self.transfer_delay_days<1):
            raise ValueError('Transfer delay must be at least one day')
        start,end=date.fromisoformat(self.start),date.fromisoformat(self.end)
        if start>end or start.day!=1 or (end+timedelta(days=1)).day!=1:
            raise ValueError('Use whole calendar months')


@dataclass(frozen=True)
class Component:
    name:str
    capital_thb:float
    daily:list
    expected_dates:tuple
    closed_on:str|None=None

    def __post_init__(self):
        if not self.name or cents(self.capital_thb)<=0 or not self.daily:
            raise ValueError('Component needs a name, positive capital and observations')
        dates=[v['date'] for v in self.daily]
        if dates!=sorted(set(dates)) or set(dates)!=set(self.expected_dates):
            raise ValueError('Missing/duplicate/unordered expected component observations: '+self.name)
        for v in self.daily:
            date.fromisoformat(v['date'])
            if cents(v['equity_thb'])<0:
                raise ValueError('Negative component equity')
        if self.closed_on is not None:
            values=[cents(v['equity_thb']) for v in self.daily if v['date']>=self.closed_on]
            if self.closed_on not in dates or not values or len(set(values))!=1:
                raise ValueError('Permanent cash closure must have a constant subsequent value')


def simulate(components, reserve_thb, assumptions=None):
    a=assumptions or Assumptions()
    initial=cents(a.capital_thb);reserve=cents(reserve_thb)
    if reserve<0 or reserve+sum(cents(c.capital_thb) for c in components)!=initial:
        raise ValueError('Component allocations plus reserve must equal the one initial capital')
    if len({c.name for c in components})!=len(components):
        raise ValueError('Duplicate component names')
    if any(any(d<a.start or d>a.end for d in c.expected_dates) for c in components):
        raise ValueError('Component observations outside portfolio period')
    raw={c.name:{d['date']:cents(d['equity_thb']) for d in c.daily} for c in components}
    marks={c.name:cents(c.capital_thb) for c in components}
    removed={c.name:0 for c in components}
    releases=[]
    for c in components:
        if c.closed_on:
            amount=max(0,raw[c.name][c.closed_on]-cents(c.capital_thb))
            if amount:
                releases.append({'component':c.name,'closed_on':c.closed_on,
                                 'available_on':(date.fromisoformat(c.closed_on)+timedelta(days=a.transfer_delay_days)).isoformat(),
                                 'amount_thb':amount/100})
    due={}
    for release in releases:
        due.setdefault(release['available_on'],[]).append(release)
    cash_ledger=[];daily=[];monthly=[]
    liabilities=paid=requested=expenses=settled_expenses=0
    units=initial/100;nav=peak=1.;max_dd=0.;month_start=initial;month_transfers=0
    shortfall_first=None;months_paid=0;insolvent_on=None
    withdraw=cents(a.monthly_withdrawal_thb);expense=cents(a.monthly_expense_thb)
    day=date.fromisoformat(a.start);end=date.fromisoformat(a.end)

    def settle(when):
        nonlocal reserve,liabilities,settled_expenses
        amount=min(reserve,liabilities)
        if amount:
            reserve-=amount;liabilities-=amount;settled_expenses+=amount
            cash_ledger.append({'date':when,'kind':'expense_payment','component':'treasury',
                                'amount_thb':-amount/100,'reserve_after_thb':reserve/100})

    while day<=end:
        key=day.isoformat();tomorrow=day+timedelta(days=1)
        for name,values in raw.items():
            if key in values:marks[name]=values[key]
        for event in due.get(key,[]):
            name=event['component'];amount=cents(event['amount_thb'])
            removed[name]+=amount;reserve+=amount;month_transfers+=amount
            cash_ledger.append({'date':key,'kind':'profit_transfer','component':name,
                                'amount_thb':amount/100,'reserve_after_thb':reserve/100})
        settle(key)
        month_end=tomorrow.month!=day.month
        if month_end:
            expenses+=expense;liabilities+=expense
            cash_ledger.append({'date':key,'kind':'expense_accrual','component':'treasury',
                                'amount_thb':expense/100,'reserve_after_thb':reserve/100})
            settle(key)
        values={name:marks[name]-removed[name] for name in marks}
        before=reserve+sum(values.values())-liabilities
        if before<0 and insolvent_on is None:insolvent_on=key
        if units>1e-9:nav=max(0,before/100/units)
        elif before<0:nav=0.
        peak=max(peak,nav);dd=100*(1-nav/peak);max_dd=max(max_dd,dd)
        payment=0
        if month_end:
            requested+=withdraw
            payment=min(reserve,withdraw,max(0,before))
            if payment:
                if nav<=0:raise ValueError('Cannot redeem non-positive NAV')
                reserve-=payment;paid+=payment;units=max(0.,units-payment/100/nav)
                cash_ledger.append({'date':key,'kind':'withdrawal','component':'treasury',
                                    'amount_thb':-payment/100,'reserve_after_thb':reserve/100})
            if payment==withdraw and withdraw>0:months_paid+=1
            if payment<withdraw and shortfall_first is None:shortfall_first=key[:7]
        value=before-payment
        daily.append({'date':key,'equity_thb':value/100,'reserve_thb':reserve/100,
                      'component_equity_thb':{n:v/100 for n,v in values.items()},
                      'expense_payable_thb':liabilities/100,'withdrawn_to_date_thb':paid/100,
                      'investment_pnl_to_date_thb':(value+paid-initial)/100,
                      'unit_nav':nav,'units':units,'drawdown_pct':dd})
        if month_end:
            monthly.append({'month':key[:7],'start_equity_thb':month_start/100,
                            'end_equity_thb':value/100,'investment_pnl_thb':(value-month_start+payment)/100,
                            'withdrawal_requested_thb':withdraw/100,'withdrawal_paid_thb':payment/100,
                            'withdrawal_shortfall_thb':(withdraw-payment)/100,
                            'operating_expense_thb':expense/100,'expense_payable_thb':liabilities/100,
                            'profit_transfers_thb':month_transfers/100,'reserve_end_thb':reserve/100})
            month_start=value;month_transfers=0
        day=tomorrow
    final=cents(daily[-1]['equity_thb']);profit=final+paid-initial
    pending=[r for r in releases if r['available_on']>a.end]
    denominator=withdraw+expense
    return {'metrics':{'initial_thb':initial/100,'final_thb':final/100,'net_pnl_thb':profit/100,
                       'withdrawal_requested_thb':requested/100,'withdrawal_paid_thb':paid/100,
                       'withdrawal_shortfall_thb':(requested-paid)/100,'full_payment_months':months_paid,
                       'first_shortfall_month':shortfall_first,'operating_expenses_thb':expenses/100,
                       'expenses_paid_thb':settled_expenses/100,'expense_payable_thb':liabilities/100,
                       'reserve_final_thb':reserve/100,'reserve_months_without_new_income':round(reserve/denominator,4) if denominator else None,
                       'principal_decline_thb':max(0,initial-final)/100,
                       'profit_coverage_of_requested_pct':round(100*profit/requested,4) if requested else None,
                       'average_monthly_pnl_thb':round(profit/100/len(monthly),2),
                       'cashflow_adjusted_return_pct':round(100*(nav-1),4),
                       'max_eod_drawdown_pct':round(max_dd,4),'insolvent_on':insolvent_on,
                       'pending_profit_transfers_thb':sum(cents(r['amount_thb']) for r in pending)/100,
                       'days':len(daily)},'daily':daily,'monthly':monthly,'cash_ledger':cash_ledger,
            'profit_release_schedule':releases,'pending_profit_transfers':pending,
            'initial_allocations_thb':{'reserve':cents(reserve_thb)/100,**{c.name:cents(c.capital_thb)/100 for c in components}}}
