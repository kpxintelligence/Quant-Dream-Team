import shutil
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.install_day_trader import SOURCE, install
from scripts import install_day_trader as installer


class DayTraderInstallTests(unittest.TestCase):
    def test_install_and_repeat_preserve_identical_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'skills'
            first = install(dest)
            self.assertEqual(first['count'], 11)
            self.assertEqual(first, install(dest))
            self.assertEqual(first, install(dest, verify_only=True))
            self.assertTrue((dest / 'day-trader-LICENSE.txt').exists())

    def test_modified_existing_skill_aborts_before_any_new_skill_is_copied(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'skills'
            modified = dest / 'trader-risk'
            shutil.copytree(SOURCE / 'trader-risk', modified)
            (modified / 'check.py').write_text('# user modification\n')
            with self.assertRaisesRegex(RuntimeError, 'Existing skill differs'):
                install(dest,upgrade_known=True)
            self.assertEqual((modified / 'check.py').read_text(), '# user modification\n')
            self.assertEqual([p.name for p in dest.iterdir()], ['trader-risk'])

    def test_upgrade_only_a_known_previous_version_and_keep_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / 'skills'
            install(dest)
            old = '# known previous version\n'
            (dest / 'trader-risk/check.py').write_text(old)
            manifest = json.loads((installer.ROOT / 'vendor/day-trader.lock.json').read_text())
            manifest['upstream_files']['trader-risk/check.py'] = hashlib.sha256(old.encode()).hexdigest()
            (root / 'vendor').mkdir()
            (root / 'vendor/day-trader.lock.json').write_text(json.dumps(manifest))
            shutil.copyfile(installer.ROOT / 'vendor/day-trader-qdt.patch',root / 'vendor/day-trader-qdt.patch')
            with patch.object(installer,'ROOT',root):
                install(dest,upgrade_known=True)
            self.assertEqual((dest / 'trader-risk/check.py').read_bytes(),(SOURCE / 'trader-risk/check.py').read_bytes())
            backups=list((dest / '.day-trader-backups').glob('*/trader-risk/check.py'))
            self.assertEqual(len(backups),1)
            self.assertEqual(backups[0].read_text(),old)


if __name__ == '__main__':
    unittest.main()
