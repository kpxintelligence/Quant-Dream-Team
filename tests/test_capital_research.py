import copy
import unittest

from quant_core.capital_research import CapitalAccount, CapitalBudget, Candidate, choose, grid, plans, simulate
from scripts.validate_capital_research import audit
from tests.test_etf_research import fixture


def data_fixture():
    data = fixture()
    for rs in data['etf'].values():
        for r in rs: r['raw_close'] = r['c']
    return data


class CapitalResearchTests(unittest.TestCase):
    def test_grid_and_budget_are_bounded(self):
        self.assertEqual(len(grid()), 93)
        for bad in (0, -1, float('nan'), 50_000_000):
            with self.assertRaises(ValueError): CapitalBudget(loss_budget_thb=bad)
        self.assertEqual(CapitalBudget(capital=10_000_000).opex, CapitalBudget().opex)
        with self.assertRaises(ValueError): Candidate('future', .99, 'carry')

    def test_monthly_marks_are_not_claimed_as_realized_cash(self):
        data = data_fixture()
        for mode in ('carry', 'monthly'):
            r = simulate(data, Candidate('spy', .25, mode), CapitalBudget(), '2026-01-01', '2026-10-30', 10)
            checks = audit(r, data)
            self.assertEqual(checks['months'], 10)
            self.assertFalse(r['trace'][-1]['positions'])
            self.assertAlmostEqual(r['metrics']['opex'], 50_000)
            self.assertAlmostEqual(sum(x['realized'] for x in r['monthly']), r['metrics']['pnl'], places=5)
            if mode == 'carry': self.assertGreater(r['monthly'][1]['pnl'], r['monthly'][1]['realized'])
            else:
                for m in r['monthly']: self.assertAlmostEqual(m['pnl'], m['realized'], places=5)

    def test_cost_stress_and_all_caps_have_independent_ledger(self):
        data = data_fixture()
        for fraction in (.1, .25, .5, .75, .99):
            r = simulate(data, Candidate('balanced', fraction, 'carry'),
                         CapitalBudget(fee=.001, slip=.001), '2026-01-01', '2026-01-30', 1)
            audit(r, data)
            for d in r['decisions']:
                self.assertLessEqual(d['risky'], fraction*d['after_equity']+.001)
                self.assertLessEqual(d['gross'], .99*d['after_equity']+.001)

    def test_future_prices_and_volume_do_not_change_plan(self):
        data = data_fixture(); original = plans(data, 'sector-63-3', '2026-01-01', '2026-10-30')[0]
        for rs in data['etf'].values():
            for r in rs[original['index']:]:
                for k in ('o', 'h', 'l', 'c', 'raw_close', 'v'): r[k] *= 100
        self.assertEqual(original, plans(data, 'sector-63-3', '2026-01-01', '2026-10-30')[0])

    def test_absolute_halt_budget_does_not_scale_with_capital(self):
        for limit in (1_000_000, 5_000_000):
            a = CapitalAccount(Candidate('spy', .99, 'carry'), CapitalBudget(loss_budget_thb=limit), 1)
            a.resize({'etf:SPY': 100, 'etf:SGOV': 100}, {'SPY': 1.}, 1, True)
            a.mark(2, {'etf:SPY': 89, 'etf:SGOV': 100}, 'open')
            self.assertEqual(a.state, 'DEAD')
            self.assertTrue(a.liquidate_pending({'etf:SPY': 89, 'etf:SGOV': 100}, 2, 1))
            self.assertFalse(a.resume(100, 3))
            self.assertFalse(a.resize({'etf:SPY': 100, 'etf:SGOV': 100}, {'SPY': 1.}, 3, True))

    def test_daily_soft_limit_tracks_explicit_loss_budget(self):
        for limit, expected in [(1_000_000, 'PAUSE_PENDING'), (5_000_000, 'ACTIVE')]:
            a = CapitalAccount(Candidate('spy', .99, 'carry'), CapitalBudget(loss_budget_thb=limit), 1)
            a.resize({'etf:SPY': 100, 'etf:SGOV': 100}, {'SPY': 1.}, 1, True)
            a.mark(2, {'etf:SPY': 99.5, 'etf:SGOV': 100}, 'open')
            self.assertEqual(a.state, expected)

    def test_capacity_and_auditor_detect_bad_assumptions(self):
        data = data_fixture()
        for rs in data['etf'].values():
            for r in rs: r['v'] = 1
        r = simulate(data, Candidate('spy', .99, 'carry'), CapitalBudget(), '2026-01-01', '2026-01-30', 1)
        audit(r, data); self.assertFalse(r['metrics']['capacity_pass'])
        broken = copy.deepcopy(r); broken['monthly'][0]['realized'] += 100
        with self.assertRaises(AssertionError): audit(broken, data)

    def test_selection_maximizes_profit_not_monthly_hits(self):
        months = [dict(month=f'{y}-{m:02}') for y in range(2022, 2026) for m in range(1, 13)]
        def case(profit, hits): return dict(monthly=months, metrics=dict(pnl=profit, hits=hits,
                                           risk_pass=True, capacity_pass=True, adverse_dd=100))
        cases = {'high': {c: case(1_000, 0) for c in ('base', 'double_cost')},
                 'steady': {c: case(500, 48) for c in ('base', 'double_cost')}}
        self.assertEqual(choose(cases)['selected'], 'high')
        cases['high']['double_cost']['metrics']['capacity_pass'] = False
        self.assertEqual(choose(cases)['selected'], 'steady')
        cases['steady']['base']['monthly'] = [dict(month='2026-01')]
        with self.assertRaises(ValueError): choose(cases)

    def test_cash_and_sgov_controls_reconcile(self):
        data = data_fixture()
        for rule in ('cash', 'sgov'):
            r = simulate(data, Candidate(rule, 0, 'carry'), CapitalBudget(), '2026-01-01', '2026-01-30', 1)
            audit(r, data)
            if rule == 'cash': self.assertAlmostEqual(r['metrics']['pnl'], -5_000)

    def test_liquidity_clipping_keeps_uninvestable_cash_and_rebuilds_quantities(self):
        from quant_core.capital_liquidity_research import simulate as liquid_simulate
        from scripts.validate_capital_liquidity_research import audit as liquid_audit
        data = data_fixture()
        for r in data['etf']['SGOV']: r['v'] = 5_000
        for mode in ('carry', 'monthly'):
            result = liquid_simulate(data, Candidate('spy', .25, mode), CapitalBudget(),
                                     '2026-01-01', '2026-10-30', 10)
            checked = liquid_audit(result, data)
            self.assertTrue(result['metrics']['capacity_pass'])
            self.assertGreater(result['trace'][1]['cash']*35, 30_000_000)
            self.assertGreater(checked['liquidity_capped_quantities_rebuilt'], 0)
            corrupt = copy.deepcopy(result); corrupt['decisions'][0]['scale'] = .5
            with self.assertRaises(AssertionError): liquid_audit(corrupt, data)

    def test_gap_can_breach_risk_limit_even_with_liquidity_cap(self):
        from quant_core.capital_liquidity_research import simulate as liquid_simulate
        from scripts.validate_capital_liquidity_research import audit as liquid_audit
        data = data_fixture(); r = next(r for r in data['etf']['SPY'] if r['date'] == '2026-01-05')
        for field in ('o', 'h', 'l', 'c', 'raw_close'): r[field] *= .5
        result = liquid_simulate(data, Candidate('spy', .99, 'carry'), CapitalBudget(),
                                 '2026-01-01', '2026-01-30', 1)
        liquid_audit(result, data)
        self.assertTrue(result['metrics']['hard_halt'])
        self.assertFalse(result['metrics']['risk_pass'])
        self.assertEqual(result['metrics']['final_state'], 'DEAD')


if __name__ == '__main__': unittest.main()
