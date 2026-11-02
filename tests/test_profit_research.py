"""Causality, risk latches and futures accounting, using synthetic offline bars."""
from dataclasses import replace
from datetime import datetime, timezone
import unittest

from quant_core.profit_research import (Assumptions, Candidate, STEP, SYMBOLS, breach,
                                        candidates, indicators, select, simulate)


def fixture(count=12):
    start = int(datetime(2025, 1, 1, tzinfo=timezone.utc).timestamp()) - 220 * STEP
    data = {}
    for s in SYMBOLS:
        rows = [{'t': start + i * STEP, 'o': 100., 'h': 101., 'l': 99., 'c': 100., 'v': 1_000_000.}
                for i in range(220 + count)]
        data[s] = {'trade': rows, 'mark': [dict(r) for r in rows],
                   'funding': [{'t': r['t'], 'hours': 8, 'rate': .001}
                               for r in rows if r['t'] % 28800 == 0]}
    features = {s: [{'direction': 1 if s == SYMBOLS[0] else 0,
                     'exit_long': False, 'exit_short': False, 'atr': 1.} for _ in range(220 + count)] for s in SYMBOLS}
    return data, features


class ProfitResearchTests(unittest.TestCase):
    def setUp(self):
        self.a = Assumptions()
        self.c = Candidate('trend', 20, 50, .5, True)

    def test_frozen_grid_and_invalid_assumptions(self):
        grid = candidates()
        self.assertEqual(len({c.id for c in grid}), 36)
        for kw in ({'capital_thb': -1}, {'fee': float('nan')}, {'gross_fraction': 2}, {'participation': .1}):
            with self.assertRaises(ValueError):
                Assumptions(**kw)

    def test_indicators_prefix_invariance_every_family(self):
        data, _ = fixture(50)
        rows = data[SYMBOLS[0]]['trade']
        for i, r in enumerate(rows):
            r.update(o=100 + i, c=100.5 + i, h=102 + i, l=98 + i)
        for c in candidates()[::6]:
            full = indicators(rows, c)
            self.assertEqual(indicators(rows[:240], c), full[:240])
            changed = [dict(r) for r in rows]
            for r in changed[240:]:
                r.update(o=1., h=1e9, l=.1, c=1e8)
            self.assertEqual(indicators(changed, c)[:240], full[:240])

    def test_breakout_excludes_current_high(self):
        data, _ = fixture()
        rows = data[SYMBOLS[0]]['trade']
        rows[220].update(c=103, h=104)
        c = Candidate('breakout', 20, 200, .5, True)
        self.assertEqual(indicators(rows, c)[220]['direction'], 1)
        rows[220].update(c=97, h=100, l=96)
        self.assertEqual(indicators(rows, replace(c, short=False))[220]['direction'], 0)

    def test_next_bar_signal_and_futures_cash_identity(self):
        data, f = fixture()
        r = simulate(data, self.c, 2025, self.a, f, True)
        entry = next(e for e in r['events'] if e['kind'] == 'entry')
        self.assertEqual(entry['signal_bar_t'] + STEP, entry['t'])
        ledger = self.a.capital_thb / self.a.fx
        for e in r['events']:
            if e['kind'] == 'entry':
                ledger -= e['fee']
                self.assertLessEqual(e['planned_risk'], e['risk_budget'])
            elif e['kind'] == 'exit':
                ledger += e['pnl_before_fee'] - e['fee']
            elif e['kind'] == 'funding':
                ledger += e['payment']
            else:
                ledger -= e['amount']
        self.assertAlmostEqual(ledger * self.a.fx, r['metrics']['final_thb'])
        self.assertEqual(r['bars'][-1]['positions'], {})
        self.assertAlmostEqual(sum(m['net_pnl_thb'] for m in r['monthly']), r['metrics']['net_pnl_thb'])

    def test_funding_preexisting_position_only_and_sign(self):
        data, f = fixture()
        long = simulate(data, self.c, 2025, self.a, f, True)
        entry_t = next(e['t'] for e in long['events'] if e['kind'] == 'entry')
        fs = [e for e in long['events'] if e['kind'] == 'funding']
        self.assertTrue(fs)
        self.assertTrue(all(e['t'] > entry_t and e['payment'] < 0 for e in fs))
        for row in f[SYMBOLS[0]]:
            row['direction'] = -1
        short = simulate(data, self.c, 2025, self.a, f, True)
        self.assertGreater(short['metrics']['funding_net_thb'], 0)

    def test_gap_stop_fills_actual_open_not_old_stop(self):
        data, f = fixture()
        for kind in ('trade', 'mark'):
            data[SYMBOLS[0]][kind][222].update(o=90., h=91., l=89., c=90.)
        r = simulate(data, self.c, 2025, self.a, f, True)
        gap = next(e for e in r['events'] if e.get('reason') == 'stop_gap')
        self.assertEqual(gap['reference'], 90.)
        self.assertAlmostEqual(gap['fill'], 90 * (1 - self.a.slippage))
        self.assertFalse(any(e['kind'] == 'entry' and e['t'] == gap['t'] for e in r['events']))

    def test_same_bar_stop_and_entry_risk_budget(self):
        data, f = fixture()
        for kind in ('trade', 'mark'):
            data[SYMBOLS[0]][kind][220]['l'] = 90.
        r = simulate(data, self.c, 2025, self.a, f, True)
        entry = next(e for e in r['events'] if e['kind'] == 'entry')
        stop = next(e for e in r['events'] if e.get('reason') == 'stop')
        self.assertEqual(stop['t'], entry['t'])
        self.assertEqual(stop['reference'], entry['stop'])
        loss = (-stop['pnl_before_fee'] + stop['fee'] + entry['fee'])
        self.assertLessEqual(loss, entry['risk_budget'] + .02)

    def test_intrabar_hard_latch_cannot_restart_even_if_close_recovers(self):
        data, f = fixture()
        data[SYMBOLS[0]]['mark'][220]['l'] = 1.
        r = simulate(data, self.c, 2025, self.a, f, True)
        self.assertTrue(r['metrics']['hard_halted'])
        self.assertFalse(r['metrics']['risk_pass'])
        self.assertEqual(sum(e['kind'] == 'entry' for e in r['events']), 1)
        self.assertGreater(r['metrics']['max_adverse_drawdown_thb'], 1_000_000)
        self.assertEqual(next(e for e in r['events'] if e['kind'] == 'exit')['reason'], 'hard_halt_adverse')

    def test_absolute_and_percentage_drawdown_both_enforced(self):
        self.assertTrue(breach(20_000_000 / 35, 18_900_000 / 35, self.a))
        self.assertTrue(breach(8_000_000 / 35, 7_100_000 / 35, self.a))
        self.assertFalse(breach(10_000_000 / 35, 9_500_001 / 35, self.a, .5))
        self.assertTrue(breach(10_000_000 / 35, 9_500_000 / 35, self.a, .5))

    def test_daily_halt_resets_next_day_with_soft_risk_halved(self):
        data, f = fixture()
        for kind in ('trade', 'mark'):
            data[SYMBOLS[0]][kind][221].update(o=75., h=76., l=74., c=75.)
        r = simulate(data, replace(self.c, risk_pct=.75), 2025, self.a, f, True)
        entries = [e for e in r['events'] if e['kind'] == 'entry']
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[1]['t'], entries[0]['t'] + 86400)
        self.assertAlmostEqual(entries[1]['risk_budget'], entries[1]['equity_before'] * .0075 * .5)
        self.assertFalse(r['metrics']['hard_halted'])

    def test_future_prices_cannot_change_prior_simulation_bars(self):
        data, f = fixture(24)
        before = simulate(data, self.c, 2025, self.a, f, True)
        for s in SYMBOLS:
            for kind in ('trade', 'mark'):
                for r in data[s][kind][232:]:
                    r.update(o=1000., h=1002., l=998., c=1000.)
        after = simulate(data, self.c, 2025, self.a, f, True)
        self.assertEqual(before['bars'][:12], after['bars'][:12])

    def test_cash_is_not_monthly_profit_and_no_false_partial_year_pass(self):
        data, _ = fixture()
        r = simulate(data, None, 2025, self.a, record=True)
        self.assertAlmostEqual(r['metrics']['net_pnl_thb'], -5000)
        self.assertEqual(r['metrics']['months_target_hit'], 0)
        self.assertFalse(r['metrics']['strict_target_pass'])
        self.assertFalse(any(e['kind'] != 'expense' for e in r['events']))

    def test_training_selection_rejects_holdout_and_risk_failures(self):
        def row(name, hits, pnl, risk):
            return {'id': name, 'years': {str(y): {'months_target_hit': hits, 'net_pnl_thb': pnl, 'risk_pass': risk}
                                         for y in (2022, 2023, 2024)}}
        winner = row('eligible', 1, 100., True)
        overfit = row('risky', 12, 10_000_000., False)
        self.assertEqual(select([winner, overfit])['selected_id'], 'eligible')
        self.assertEqual(select([overfit])['selected_id'], 'CASH')
        self.assertEqual(select([row('loser', 0, -1., True)])['selected_id'], 'CASH')
        winner['years']['2025'] = winner['years']['2024']
        with self.assertRaises(ValueError):
            select([winner])


if __name__ == '__main__':
    unittest.main()
