import unittest
from methods import prepare_input
from graph_style import defaults,views
from sheet_formats import check_grid


class ExpressionTests(unittest.TestCase):
    def setUp(self):
        self.table = dict(layout="Counts",headers=["Feature","A:1","B:2","A:3","B:4"],
                          rows=[["001","10","0","21","12"],["002","0","1","6","9"]])
        self.plan = dict(method="deseq2",unit="sample",annotation="none",interval="95% CI")

    def test_inputs(self):
        for value in ("-2","1.2","","NA","nan","inf"):
            self.table["rows"][0][1] = value
            with self.assertRaises(ValueError):
                prepare_input(self.table,self.plan)
        self.table["rows"][0][1] = "-2.3"
        log = dict(self.table,layout="LogExpression")
        self.assertEqual(prepare_input(log,dict(self.plan,method="limma_log"))["rows"][0][0],"001")
        with self.assertRaises(ValueError):
            prepare_input(log,self.plan)

    def test_design(self):
        for column in ("B:1","B:3","C:1","ID"," :1"):
            self.table["headers"][1] = column
            with self.assertRaises(ValueError):
                prepare_input(self.table,self.plan)

    def test_views_and_intervals(self):
        for key in ("deseq2","edger","limma"):
            plan = dict(self.plan,method=key)
            if key=="edger":
                with self.assertRaises(ValueError):
                    prepare_input(self.table,plan)
                plan["interval"] = "QL F-test"
            self.assertEqual(prepare_input(self.table,plan)["rows"],self.table["rows"])
            self.assertEqual(defaults(plan)["view"],"labelled")
            self.assertIn("plain",views(key))

    def test_limits(self):
        big = dict(self.table,rows=self.table["rows"]*3000)
        check_grid(big)
        with self.assertRaises(ValueError):
            check_grid(dict(big,layout="Matrix"))
        with self.assertRaises(ValueError):
            check_grid(dict(big,rows=big["rows"]*6))
