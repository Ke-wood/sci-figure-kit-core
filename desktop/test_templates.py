import unittest
from methods import prepare_input,validate_plan
from sheet_formats import observations, FORMATS


def plan(key):
    return dict(method=key,annotation="none",unit="sample",
                interval="Source bounds" if key=="intervals" else "95% CI")


class TemplateInput(unittest.TestCase):
    def test_views(self):
        validate_plan(plan("games"))
        validate_plan(dict(plan("tukey"),view="raincloud",theme="mono"))
        for method,view,theme in (("pair_r","box","mono"),("games","unknown","color"),
                                  ("tukey","violin","custom")):
            with self.assertRaises(ValueError):
                validate_plan(dict(plan(method),view=view,theme=theme))

    def test_column_order_and_empty_cells(self):
        table=dict(layout="Column",headers=["B","A"],rows=[["","3"],["1","5"],["2","7"]])
        self.assertEqual(prepare_input(table,plan("games"))["rows"],
                         [["B","1"],["B","2"],["A","3"],["A","5"],["A","7"]])
        with self.assertRaises(ValueError):
            prepare_input(table,plan("pair_py"))
        table["rows"][0][0]="9"
        self.assertEqual(prepare_input(table,plan("pair_r"))["rows"][0],["1","9","3"])

    def test_pairs(self):
        table=dict(layout="Pairs",rows=[["01","1","3"],["02","5","2"]])
        self.assertEqual(prepare_input(table,plan("pair_py"))["rows"],table["rows"])
        for row in (["01","3","5"],["03","","4"],["04","inf","0"]):
            with self.assertRaises(ValueError):
                observations(dict(table,rows=table["rows"]+[row]))

    def test_bounds(self):
        table=dict(layout="Intervals",rows=[["a","1","0","2","Range"]])
        self.assertEqual(prepare_input(table,plan("intervals"))["columns"],FORMATS["Intervals"][0])
        for row in (["b","1","2","3","Range"],["b","1","0","2","CI"],["b","1","0","inf","Range"]):
            with self.assertRaises(ValueError):
                prepare_input(dict(table,rows=table["rows"]+[row]),plan("intervals"))
        unbounded=[["b","inf","1","inf","Conditional OR, pointwise 95% exact CI"]]
        self.assertEqual(observations(dict(table,rows=unbounded)),unbounded)
        with self.assertRaises(ValueError):
            prepare_input(dict(table,rows=[[str(i),"1","0","2","Range"] for i in range(17)]),plan("intervals"))

    def test_no_holm_or_arbitrary_options(self):
        for key in ("games","tukey","pair_py","pair_r","intervals"):
            for extra in (dict(interval="SD"),dict(annotation="letters"),dict(script="other")):
                with self.assertRaises(ValueError):
                    validate_plan(dict(plan(key),**extra))
