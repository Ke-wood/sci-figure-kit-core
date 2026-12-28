import unittest
from methods import prepare_input
from sheet_formats import observations


class DesignInput(unittest.TestCase):
    def setUp(self):
        self.table = dict(layout="Column",headers=["T0","T1","T2"],
                          rows=[["1","","3"],["","",""],["2","4","5"],["3","4","2"],["0","5","3"]])
        self.plan = dict(method="mixed",interval="95% CI",annotation="none",unit="mouse")

    def test_matching(self):
        rows = prepare_input(self.table,self.plan)["rows"]
        self.assertEqual(list(dict.fromkeys(r[0] for r in rows)),self.table["headers"])
        self.assertEqual([r[2] for r in rows if r[0]=="T1"],["3","4","5"])
        self.assertIn(["T2","3","1"],rows)
        with self.assertRaises(ValueError):
            prepare_input(self.table,dict(self.plan,method="rm"))
        for interval in ("SD","IQR","Source bounds"):
            with self.assertRaises(ValueError):
                prepare_input(self.table,dict(self.plan,interval=interval))

    def test_bad_values_do_not_become_missing(self):
        for value in ("?","NaN","inf","—"):
            self.table["rows"][0][1] = value
            with self.assertRaises(ValueError):
                prepare_input(self.table,self.plan)

    def test_three(self):
        t = dict(layout="ThreeWay",headers=["Site","Group","Sex","Response"],
                 rows=[["A","B","F","2.3"]])
        self.assertEqual(observations(t),t["rows"])
        with self.assertRaises(ValueError):
            prepare_input(t,self.plan)
        for pos in range(4):
            row = t["rows"][0].copy()
            row[pos] = ""
            with self.assertRaises(ValueError):
                observations(dict(t,rows=[row]))
