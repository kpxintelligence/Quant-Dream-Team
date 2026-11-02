"""Offline historical Day Trader experiment. No broker or Growth book writes.

Decisions use vendor Entry/Exit helpers; this module supplies chronological fills,
costs and a persistent portfolio risk state. All market data is an explicit input.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
import csv
import gzip
import hashlib
import importlib.util
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

from .day_trader import PACK, verify_pack
from .growth import POLICY

SYMBOLS = ('AAPL', 'MSFT', 'NVDA', 'QQQ', 'SPY', 'TSLA')
NY = ZoneInfo('America/New_York')


@dataclass(frozen=True)
class Bar:
    t: int
    o: float
    h: float
    l: float
    c: float
    v: float
    minutes: int = 5

    def vendor(self):
        return {k: getattr(self, k) for k in ('t', 'o', 'h', 'l', 'c', 'v')}


@dataclass(frozen=True)
class Config:
    opening: int = 15
    stop: str = 'or_mid'
    target: int = 1
    universe: str = 'ALL'

    @property
    def name(self):
        return f'{self.universe}_OR{self.opening}_{self.stop}_{self.target}R'

    @property
    def symbols(self):
        return SYMBOLS if self.universe == 'ALL' else (self.universe,)


@dataclass(frozen=True)
class Assumptions:
    capital_thb: float = 1_000_000
    thb_per_usd: float = 35
    fee: float = .001
    slippage: float = .001
    position_fraction: float = .25
    cash_fraction: float = .10
    max_entries: int = 3
    participation: float = .01
    stop_distance_multiplier: float = 1.
    flat_buffer_seconds: int = 300

    def __post_init__(self):
        for key in ('capital_thb','thb_per_usd'):
            if not math.isfinite(getattr(self,key)) or getattr(self,key) <= 0:
                raise ValueError('Positive finite ' + key + ' required')
        for key in ('fee','slippage','position_fraction','cash_fraction','participation'):
            if not math.isfinite(getattr(self,key)) or not 0 <= getattr(self,key) < 1:
                raise ValueError('Invalid assumption: ' + key)
        if self.max_entries < 1:
            raise ValueError('max_entries must be positive')
        if not math.isfinite(self.stop_distance_multiplier) or self.stop_distance_multiplier<=0:
            raise ValueError('Positive finite stop distance multiplier required')
        if not isinstance(self.flat_buffer_seconds,int) or not 60<=self.flat_buffer_seconds<3600 or self.flat_buffer_seconds%60:
            raise ValueError('Flat buffer must be whole minutes between 1 and 59')


@dataclass(frozen=True)
class ResearchRisk:
    """Per-run offline controls. Never mutate the shared Growth policy."""
    per_trade_pct: float = POLICY['per_trade_pct']
    open_risk_pct: float = POLICY['open_risk_pct']
    daily_loss_pct: float | None = POLICY['daily_loss_pct']
    soft_drawdown_pct: float | None = POLICY['soft_drawdown_pct']
    hard_drawdown_pct: float | None = POLICY['hard_drawdown_pct']

    def __post_init__(self):
        for key,value in self.__dict__.items():
            if value is None and key not in ('per_trade_pct','open_risk_pct'): continue
            if value is None or not math.isfinite(value) or not 0<value<=100:
                raise ValueError('Invalid offline risk control: '+key)


def grid():
    return [Config(o, s, r, u) for u in ('ALL', *SYMBOLS) for o in (15, 30, 60)
            for s in ('or_mid', 'or_low') for r in (1, 2, 3)]


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def helpers(sessions):
    """Private imports with an explicit historical calendar, never patch runtime."""
    verify_pack()
    entry = module('qdt_research_entry', PACK / 'trader-entry/entry.py')
    exit_ = module('qdt_research_exit', PACK / 'trader-exit/exit.py')
    entry.CALENDAR_YEARS = tuple(sorted({int(d[:4]) for d in sessions}))
    entry.NYSE_EARLY_CLOSE = {d: 'historical XNYS early close' for d, s in sessions.items()
                              if s['close'] - s['open'] < 23400}
    entry.trading_day = lambda d: (d.isoformat() in sessions, 'historical calendar')
    entry.session = lambda d: ((datetime.fromtimestamp(sessions[d.isoformat()]['open'], NY).time(),
                                datetime.fromtimestamp(sessions[d.isoformat()]['close'], NY).time())
                               if d.isoformat() in sessions else None)
    return entry, exit_


def first_signal(entry, symbol, bars, opening, session):
    """First completed-bar signal, verified again with strictly truncated data.

The full-session pass only locates the first candidate. A prefix-only pass must
produce exactly that trigger. Neither later volume nor prices enter sizing.
"""
    n = opening // 5
    by_time = {b.t: b for b in bars}
    if any(session['open'] + 300*i not in by_time or
           by_time[session['open'] + 300*i].minutes != 5 for i in range(n)):
        return None
    chart = {'symbol': symbol, 'bars': [b.vendor() for b in bars], 'data_time': None}
    end = datetime.fromtimestamp(session['close'], timezone.utc).replace(tzinfo=None)
    result = entry.evaluate(chart, end, or_minutes=opening)
    if result['status'] != 'triggered':
        return None
    t = session['open'] + (result['trigger']['bar_index'] + 1) * 300
    signal_bar = by_time.get(t-300)
    if signal_bar is None or signal_bar.minutes != 5:
        return None
    prefix = dict(chart, bars=[b.vendor() for b in bars if b.t < t])
    confirmed = entry.evaluate(prefix, datetime.fromtimestamp(t, timezone.utc).replace(tzinfo=None),
                               or_minutes=opening)
    if confirmed['trigger'] != result['trigger']:
        raise ValueError('Non-causal entry signal')
    return {'t': t, 'price': confirmed['trigger']['price'],
            'or_high': confirmed['opening_range']['high'], 'or_low': confirmed['opening_range']['low'],
            'prior_volume': signal_bar.v}


def load_data(cache, interval=5):
    cache = Path(cache)
    meta = json.loads((cache / 'manifest.json').read_text())
    if interval not in (1,5):
        raise ValueError('Only 1m execution or 5m signal input is supported')
    path = cache / f'bars-{interval}m.csv.gz'
    with path.open('rb') as f:
        if hashlib.file_digest(f, 'sha256').hexdigest() != meta['bars_sha256' if interval==5 else 'minute_bars_sha256']:
            raise ValueError('Market-data checksum mismatch')
    sessions = meta['sessions']
    days = {d: {s: [] for s in SYMBOLS} for d in sessions}
    seen = set()
    with gzip.open(path, 'rt') as f:
        for r in csv.DictReader(f):
            d, s = r['day'], r['symbol']
            if d not in sessions or s not in SYMBOLS:
                raise ValueError('Unexpected day or symbol')
            b = Bar(int(r['t']), *(float(r[k]) for k in ('o','h','l','c','v')), int(r['minutes']))
            if ((d,s,b.t) in seen or b.t % (interval*60) or not sessions[d]['open'] <= b.t < sessions[d]['close']
                    or not all(math.isfinite(x) for x in (b.o,b.h,b.l,b.c,b.v)) or b.l <= 0 or b.v < 0
                    or b.l > min(b.o,b.c) or b.h < max(b.o,b.c) or not 1 <= b.minutes <= 5):
                raise ValueError('Invalid bar: ' + str(r))
            seen.add((d,s,b.t))
            days[d][s].append(b)
    for d, symbols in days.items():
        for s, bars in symbols.items():
            bars.sort(key=lambda b: b.t)
        if not any(symbols.values()):
            raise ValueError('Entire universe missing on ' + d)
    year = [d for d in days if d.startswith('2024-')]
    if len(year) != 252 or {d[:7] for d in year} != {f'2024-{m:02d}' for m in range(1,13)}:
        raise ValueError('Not a complete 2024 NYSE trading year')
    return days, sessions, meta


def signals_for(days, sessions, entry):
    return {d: {(s,o): first_signal(entry, s, bars, o, sessions[d])
                for s,bars in symbols.items() for o in (15,30,60)} for d,symbols in days.items()}


def market_fill(price, side, a):
    # Adverse cent rounding, including when the quoted price has sub-cent digits.
    raw = price * (1 + a.slippage if side == 'buy' else 1 - a.slippage)
    return (math.ceil(raw*100-1e-8) if side == 'buy' else math.floor(raw*100+1e-8)) / 100


def exit_quote(bar, stop, target, opening_only=False):
    """Gap stop first; ambiguous intrabar paths stop first; no positive gap bonus."""
    if bar.o <= stop:
        return bar.o, 'stop_gap'
    if bar.o >= target:
        return target, 'target_gap'
    if not opening_only:
        if bar.l <= stop:
            return stop, 'stop'
        if bar.h >= target:
            return target, 'target'
    return None


def simulate(days, sessions, signals, exit_helper, selection, assumptions=None, detail=True, bar_seconds=300, risk_controls=None):
    a = assumptions or Assumptions()
    risk = risk_controls or ResearchRisk()
    cash = a.capital_thb / a.thb_per_usd
    initial = cash
    peak = cash
    max_dd = 0.
    hard_halt = False
    halt_time = None
    positions, marks = {}, {}
    trades, daily, rejected = [], [], {}
    total_fees = total_slippage = 0.
    outage_overnights = 0
    wins = trade_count = soft_sized = 0
    gross_profit = gross_loss = 0.
    day_halt = False
    day_start = cash

    def equity():
        return cash + sum(p['qty'] * market_fill(marks[s], 'sell', a) * (1-a.fee)
                          for s,p in positions.items())

    def observe(t):
        nonlocal peak,max_dd,hard_halt,halt_time,day_halt
        value = equity()
        peak = max(peak,value)
        dd = 100*(1-value/peak)
        max_dd = max(max_dd,dd)
        if risk.hard_drawdown_pct is not None and dd >= risk.hard_drawdown_pct-1e-10:
            if not hard_halt:
                halt_time = datetime.fromtimestamp(t,timezone.utc).isoformat()
            hard_halt = True
        if risk.daily_loss_pct is not None and 100*(1-value/day_start) >= risk.daily_loss_pct-1e-10:
            day_halt = True
        return value, dd

    def reject(reason):
        rejected[reason] = rejected.get(reason,0)+1

    def close(s, quote, t, reason):
        nonlocal cash,total_fees,total_slippage,wins,trade_count,gross_profit,gross_loss
        p = positions.pop(s)
        fill = market_fill(quote,'sell',a)
        fee = round(p['qty']*fill*a.fee,2)
        proceeds = p['qty']*fill-fee
        cash += proceeds
        pnl = proceeds-p['cost']
        total_fees += fee
        total_slippage += p['qty']*(quote-fill)
        wins += pnl > 0
        trade_count += 1
        gross_profit += max(0,pnl)
        gross_loss += max(0,-pnl)
        if detail:
            trades.append({**p,'symbol':s,'exit_time':datetime.fromtimestamp(t,timezone.utc).isoformat(),
                           'exit':fill,'exit_fee_usd':fee,'reason':reason,
                           'pnl_usd':round(pnl,4),'pnl_thb':round(pnl*a.thb_per_usd,2)})

    for day in sorted(days):
        day_start, day_halt = equity(), False
        config = selection.get(day[:7])
        if (config is None or hard_halt) and not positions:
            daily.append({'date':day,'equity_thb':cash*a.thb_per_usd,'drawdown_pct':100*(1-cash/peak),
                          'strategy':'CASH' if config is None else config.name,'hard_halt':hard_halt})
            continue
        timeline = {}
        orders = {}
        active_symbols = set(config.symbols if config else ()) | set(positions)
        last_seen = {s:sessions[day]['open']-bar_seconds for s in active_symbols}
        data_halted = set()
        for s in sorted(active_symbols):
            for b in days[day][s]:
                timeline.setdefault(b.t,{})[s] = b
            sig = signals[day].get((s,config.opening)) if config and s in config.symbols else None
            if sig:
                try:
                    plan = exit_helper.compute(sig['price'],config.stop,None,'r',Decimal(config.target),
                                               or_high=sig['or_high'],or_low=sig['or_low'])
                    stop=float(plan['stop'])
                    if a.stop_distance_multiplier!=1:
                        stop=sig['price']-(sig['price']-stop)*a.stop_distance_multiplier
                    if stop<=0:
                        reject('invalid_plan')
                        continue
                    orders.setdefault(sig['t'],[]).append((s,sig,stop,float(plan['target'])))
                except exit_helper.PlanError:
                    reject('invalid_plan')
        entries = 0
        flat = sessions[day]['close']-a.flat_buffer_seconds
        for t,bars in sorted(timeline.items()):
            gaps = {s for s in bars if t-last_seen[s] > bar_seconds}
            data_halted.update(gaps)
            last_seen.update({s:t for s in bars})
            # Open prices are available simultaneously; future closes are not.
            marks.update({s:b.o for s,b in bars.items()})
            for s in list(positions):
                if s not in bars:
                    continue
                p = positions[s]
                quote = exit_quote(bars[s],p['stop'],p['target'],opening_only=True)
                if quote:
                    close(s,quote[0],t,quote[1])
                elif p['entry_time'][:10] < day:
                    close(s,bars[s].o,t,'data_gap_overnight')
                elif s in gaps:
                    close(s,bars[s].o,t,'data_gap')
                elif t >= flat:
                    close(s,bars[s].o,t,'flat_by')
            value,dd = observe(t)
            for s,sig,stop,target in sorted(orders.get(t,[])):
                if hard_halt or day_halt or entries >= a.max_entries or t >= flat or s in data_halted:
                    reject('risk_or_time_halt')
                    continue
                if s not in bars:
                    reject('missing_next_bar')
                    continue
                fill = market_fill(bars[s].o,'buy',a)
                if not stop < fill < target:
                    reject('gap_outside_plan')
                    continue
                # All caps include estimated exit fees/slippage. No unrealized gain credit.
                unit_risk = fill*(1+a.fee)-market_fill(stop,'sell',a)*(1-a.fee)
                reduced_risk = risk.soft_drawdown_pct is not None and dd >= risk.soft_drawdown_pct
                risk_fraction = risk.per_trade_pct/100 * (.5 if reduced_risk else 1)
                remaining = value*risk.open_risk_pct/100-sum(p['planned_risk_usd'] for p in positions.values())
                qty = math.floor(min((value*risk_fraction-.02)/unit_risk,
                                     (remaining-.02)/unit_risk,
                                     value*a.position_fraction/(fill*(1+a.fee)),
                                     max(0,cash-value*a.cash_fraction)/(fill*(1+a.fee)),
                                     sig['prior_volume']*a.participation))
                if qty <= 0:
                    reject('size_zero')
                    continue
                fee = round(qty*fill*a.fee,2)
                cost = qty*fill+fee
                cash -= cost
                total_fees += fee
                total_slippage += qty*(fill-bars[s].o)
                soft_sized += reduced_risk
                positions[s] = {'entry_time':datetime.fromtimestamp(t,timezone.utc).isoformat(),
                                'entry':fill,'signal_price':sig['price'],'stop':stop,'target':target,
                                'qty':qty,'entry_fee_usd':fee,'cost':cost,
                                'planned_risk_usd':qty*unit_risk,'risk_budget_usd':value*risk_fraction,
                                'strategy':config.name}
                entries += 1
                value,dd = observe(t)
            # Only now can this bar's highs/lows release cash. All simultaneous entries
            # above were sized without intrabar proceeds from other positions.
            for s in list(positions):
                if s in bars:
                    p = positions[s]
                    quote = exit_quote(bars[s],p['stop'],p['target'])
                    if quote:
                        close(s,quote[0],t+bar_seconds,quote[1])
            marks.update({s:b.c for s,b in bars.items()})
            observe(t+bar_seconds)
        outage_overnights += len(positions)
        value = equity()
        daily.append({'date':day,'equity_thb':value*a.thb_per_usd,'drawdown_pct':100*(1-value/peak),
                      'strategy':config.name if config else 'CASH','hard_halt':hard_halt})
    if positions:
        raise ValueError('No observable flat-by fill before end of test period')
    metrics = {'initial_thb':a.capital_thb,'final_thb':round(cash*a.thb_per_usd,2),
               'net_pnl_thb':round((cash-initial)*a.thb_per_usd,2),'return_pct':round(100*(cash/initial-1),4),
               'max_drawdown_pct':round(max_dd,4),'trades':trade_count,
               'win_rate_pct':round(100*wins/trade_count,2) if trade_count else None,
               'profit_factor':round(gross_profit/gross_loss,4) if gross_loss else None,
               'fees_thb':round(total_fees*a.thb_per_usd,2),
               'slippage_thb':round(total_slippage*a.thb_per_usd,2),
               'hard_halt':hard_halt,'halt_time':halt_time,'soft_sized_trades':soft_sized,
               'outage_position_nights':outage_overnights,
               'rejected_signals':rejected}
    return {'metrics':metrics,'daily':daily if detail else [],'trades':trades}


def month_shift(month, delta):
    y,m = map(int,month.split('-'))
    n = y*12+m-1+delta
    return f'{n//12:04d}-{n%12+1:02d}'


def pick_training(ranked):
    """Only positive net training returns beat cash; deterministic tie break."""
    winner = sorted(ranked,key=lambda r: (-r['final_thb'],r['strategy']))[0]
    return winner['strategy'] if winner['final_thb'] > winner.get('initial_thb',1_000_000) else 'CASH'


def select_monthly(days,sessions,signals,exit_helper,assumptions=None,progress=print,bar_seconds=60,risk_controls=None):
    """Select from prior three months only; shared by baseline and diagnostics."""
    a = assumptions or Assumptions()
    risk = risk_controls or ResearchRisk()
    configs = {c.name:c for c in grid()}
    months = [f'2024-{m:02d}' for m in range(1,13)]
    chosen, selection_log = {}, []
    for month in months:
        start = month_shift(month,-3)
        train = {d:v for d,v in days.items() if start <= d[:7] < month}
        if {d[:7] for d in train} != {month_shift(month,i) for i in (-3,-2,-1)}:
            raise ValueError('Insufficient training months for ' + month)
        ranked = []
        for name,c in configs.items():
            result = simulate(train,sessions,signals,exit_helper,{d[:7]:c for d in train},a,detail=False,bar_seconds=bar_seconds,risk_controls=risk)
            ranked.append({'strategy':name,**result['metrics']})
        winner = pick_training(ranked)
        chosen[month] = configs.get(winner)
        best = sorted(ranked,key=lambda r:(-r['final_thb'],r['strategy']))[0]
        selection_log.append({'month':month,'training_start':min(train),'training_end':max(train),
                              'selected':winner,'best_training_strategy':best['strategy'],
                              'best_training_return_pct':best['return_pct']})
        progress(f'Walk-forward {month}: {winner} (training {best["return_pct"]:+.2f}%)')
    return chosen,selection_log


def experiment(days,sessions,signals,exit_helper,assumptions=None,progress=print,bar_seconds=60,risk_controls=None):
    a = assumptions or Assumptions()
    risk = risk_controls or ResearchRisk()
    configs = {c.name:c for c in grid()}
    months = [f'2024-{m:02d}' for m in range(1,13)]
    year = {d:v for d,v in days.items() if d[:7] in months}
    chosen,selection_log = select_monthly(days,sessions,signals,exit_helper,a,progress,bar_seconds,risk)
    walk = simulate(year,sessions,signals,exit_helper,chosen,a,bar_seconds=bar_seconds,risk_controls=risk)
    default = simulate(year,sessions,signals,exit_helper,{m:Config() for m in months},a,bar_seconds=bar_seconds,risk_controls=risk)
    ranked = []
    for name,c in configs.items():
        r = simulate(year,sessions,signals,exit_helper,{m:c for m in months},a,detail=False,bar_seconds=bar_seconds,risk_controls=risk)
        ranked.append({'strategy':name,**r['metrics']})
    ranked.sort(key=lambda r:(-r['final_thb'],r['strategy']))
    winner = configs[ranked[0]['strategy']]
    hindsight = simulate(year,sessions,signals,exit_helper,{m:winner for m in months},a,bar_seconds=bar_seconds,risk_controls=risk)
    cash = simulate(year,sessions,signals,exit_helper,{},a,bar_seconds=bar_seconds,risk_controls=risk)
    return {'status':'completed-historical-research','period':{'start':'2024-01-01','end':'2024-12-31',
            'first_session':min(year),'last_session':max(year),'sessions':len(year)},
            'assumptions':{**a.__dict__,'execution_bar_seconds':bar_seconds},'policy':{**POLICY,**risk.__dict__},'configurations':len(configs),
            'selection':selection_log,'ranking_hindsight':ranked,
            'results':{'default':default,'walk_forward':walk,'best_hindsight':hindsight,'cash':cash},
            'best_hindsight_strategy':winner.name,'best_including_cash':pick_training(ranked),
            'paper_only':True,'live_orders_submitted':0,
            'research_scope':{'changes_growth_book':False,
                              'growth_capital_limit_thb':POLICY['max_capital_thb'],
                              'exceeds_growth_capital_limit':a.capital_thb>POLICY['max_capital_thb']},
            'limitations':['Community price history, not independently audited against exchange data.',
                           'Fixed survivorship-biased universe; not a whole-market historical scanner.',
                           'Constant 35 THB/USD is a scenario assumption; FX and taxes are excluded.',
                           'System/data expenses and cash interest are excluded; no withdrawals during the test.',
                           'Fixed slippage and prior-bar volume cap do not model size-dependent market impact.',
                           'OHLC fills cannot establish the intrabar tick path or order queue.',
                           'Conflicting minute rows quarantined. Gap exits use the next observed open; prices inside gaps remain unknown.',
                           'Walk-forward is historical research, not a prospective or untouched dataset.',
                           '126-model search creates selection bias; hindsight winner is not a forecast.',
                           'Only ORB Entry/Exit logic is replayed; not all eleven skills.']}
