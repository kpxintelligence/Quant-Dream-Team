"""The risk-budget comparison must reject altered assumptions and altered results."""
from pathlib import Path
import shutil
import tempfile
import unittest

from scripts.run_risk5m_research import DEFAULT, contract, engine, verify_comparison


class RiskBudgetComparisonTests(unittest.TestCase):
    def working_copy(self, destination):
        for name in ('frozen.json', 'study-contract.json', 'report.json', 'risk-comparison.json'):
            shutil.copyfile(DEFAULT/name, destination/name)

    def test_only_authorized_loss_budget_can_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp); self.working_copy(path)
            self.assertEqual(contract(path)['loss_budget_thb'], 5_000_000)
            frozen = engine.read(path/'frozen.json')
            frozen['budget']['fee'] *= 2
            engine.write(path/'frozen.json', frozen)
            record = engine.read(path/'study-contract.json')
            record['frozen_sha256'] = engine.sha((path/'frozen.json').read_bytes())
            engine.write(path/'study-contract.json', record)
            with self.assertRaisesRegex(ValueError, 'changes only'):
                contract(path)

    def test_rebuilds_comparison_and_rejects_tampered_profit_difference(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp); self.working_copy(path)
            result = verify_comparison(path)
            self.assertEqual(result['compared_accounts'], 186)
            comparison = engine.read(path/'risk-comparison.json')
            first = next(iter(comparison['cases'].values()))
            first['profit_change'] += 100_000
            engine.write(path/'risk-comparison.json', comparison)
            with self.assertRaisesRegex(ValueError, 'does not reproduce'):
                verify_comparison(path)


if __name__ == '__main__': unittest.main()
