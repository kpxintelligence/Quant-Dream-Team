"""Quant deployments include the complete pack, without assistant installation."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from quant_core.state import SafetyError
from scripts.install_day_trader import install


class DayTraderInstallTests(unittest.TestCase):
    def test_bundle_runs_outside_checkout_with_no_assistant_skills(self):
        import shutil
        from quant_core.day_trader import ROOT
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp) / 'lib'
            library.mkdir()
            shutil.copytree(ROOT / 'quant_core', library / 'quant_core')
            result = install(library)
            self.assertFalse(result['assistant_skills_installed'])
            self.assertTrue((library / 'vendor/day-trader/LICENSE').is_file())
            self.assertFalse((Path(tmp) / 'skills').exists())
            process = subprocess.run([sys.executable, '-m', 'quant_core.day_trader', 'list'],
                                     cwd=library, capture_output=True, text=True, check=True)
            self.assertEqual(len(json.loads(process.stdout)['skills']), 11)
            self.assertEqual(install(library), result)

    def test_modified_runtime_bundle_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            library = Path(tmp)
            install(library)
            path = library / 'vendor/day-trader/trader-risk/check.py'
            path.write_text('user modification\n')
            with self.assertRaises(SafetyError):
                install(library)
            self.assertEqual(path.read_text(), 'user modification\n')

    def test_default_is_verify_in_place_without_copy(self):
        self.assertIsNone(install()['runtime_library'])
        self.assertEqual(install()['scope'], 'quant_project')
