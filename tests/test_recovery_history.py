import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from fetch_recovery_history import bridge_rows


class RecoveryHistoryTests(unittest.TestCase):
    def rows(self):
        return [dict(date=d,o=v,h=v+1,l=v-1,c=v,raw_close=v)
                for d,v in (('2026-09-29',100.),('2026-09-30',101.))]

    def test_append_bridges_total_return_scale_without_rewriting_history(self):
        old=self.rows();saved=copy.deepcopy(old)
        new=old+[dict(date='2026-10-01',o=102.,h=103.,l=101.,c=102.,raw_close=102.)]
        new=[dict(r,**{k:r[k]*.8 for k in ('o','h','l','c')}) for r in new]
        output,meta=bridge_rows(old,new)
        self.assertEqual(old,saved)
        self.assertEqual(output[:2],saved)
        self.assertAlmostEqual(output[-1]['c'],102.)
        self.assertAlmostEqual(meta['scale'],1.25)

    def test_revised_raw_prices_and_inconsistent_adjustments_fail_closed(self):
        old=self.rows();new=copy.deepcopy(old)
        new[0]['raw_close']+=1
        with self.assertRaises(ValueError):bridge_rows(old,new)
        new=copy.deepcopy(old);new[0]['c']*=.9
        with self.assertRaises(ValueError):bridge_rows(old,new)
        with self.assertRaises(ValueError):bridge_rows(old,old[1:])


if __name__=='__main__':unittest.main()
