from unittest import TestCase
from graph_style import defaults,resolve,validate_style
from methods import MATRIX_METHODS,prepare_input
from matrix_tables import tables


class MatrixTests(TestCase):
    def setUp(self):
        self.sheet = dict(layout="Matrix",headers=["ID","m","n"],
                          rows=[[" 01 ","1","4"],["02","2","5"],["","",""],["03","3","4"],["04","4","8"]])
        self.plan = dict(method="pca",interval="95% CI",unit="sample",annotation="none")

    def test_aligned_rows(self):
        for method in MATRIX_METHODS:
            plan = dict(self.plan,method=method)
            if method=="cluster":
                with self.assertRaises(ValueError):
                    prepare_input(self.sheet,plan)
                plan["interval"] = "Branch support"
            request = prepare_input(self.sheet,plan)
            self.assertEqual(request["rows"][0],["01","1","4"])
            self.assertEqual(len(request["rows"]),4)
            self.assertEqual(request["columns"],self.sheet["headers"])
            validate_style(defaults(plan))

    def test_invalid_cells(self):
        for row in (["01","3","4"],["A","","4"],["A","2","nan"],["","2","3"]):
            with self.assertRaises(ValueError):
                prepare_input(dict(self.sheet,rows=self.sheet["rows"]+[row]),self.plan)
        with self.assertRaises(ValueError):
            prepare_input(dict(self.sheet,rows=self.sheet["rows"][:4]),self.plan)

    def test_independent_view(self):
        original = defaults(self.plan)
        second = dict(original,view="scree")
        validate_style(second)
        self.assertEqual(resolve(dict(appearance=second),self.plan)["view"],"scree")
        self.assertEqual(original["view"],"scores")
        self.assertEqual(resolve(dict(appearance=second),dict(self.plan,method="pearson"))["view"],"matrix")

    def test_linked_scree_only(self):
        from preflight import layout_proof,PCA_HINT
        items = {"x":{"plan":{"method":"pca"}},"y":{"plan":{"method":"pca"}},
                 "a":{"source":"x"},"b":{"source":"y"},"c":{"source":"x","appearance":{"view":"scree"}}}
        notes = ["A · "+PCA_HINT,"B · "+PCA_HINT,"C · 解释方差区间不可用"]
        self.assertEqual(layout_proof(notes,[dict(graph=k) for k in "abc"],items),notes[1:])

    def test_order(self):
        r = dict(method="cluster",variables=["X","Y"],ids=["01","02"],col_order=[1,0],row_order=[1,0],
                 z=[[1,2],[3,4]],col_linkage=[[1,0,2.,2]],support=[None],valid_boot=900,bootstrap=1000)
        self.assertEqual(tables(r)["Ordered Z"],[["Sample","Y","X"],["02",4,3],["01",2,1]])
