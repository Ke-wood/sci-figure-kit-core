import unittest
from uuid import uuid4
from methods import prepare_input,validate_plan


def plan(method,names):
    return dict(method=method,variables=names,interval="95% CI",annotation="none",unit="sample")


class ModelColumns(unittest.TestCase):
    def setUp(self):
        self.table = dict(layout="Matrix",headers=["ID","X","Event","Time","unused"],kind="table",
                          name="Matrix",id=str(uuid4()),rows=[[str(i),str(i+1),str(i%2),str(i+2),""] for i in range(8)])

    def test_column_roles(self):
        for method,order in [("roc",["Event","X"]),("km",["Time","Event"]),("cox",["Time","Event","X"]),
                             ("partial",["Time","X"]),("logistic",["Event","X"]),("ols",["X","Time"])]:
            req = prepare_input(self.table,plan(method,order))
            self.assertEqual(req["columns"],["ID",*order])
            self.assertEqual(req["rows"][0],[self.table["rows"][0][self.table["headers"].index(k)] for k in req["columns"]])

    def test_invalid_roles(self):
        for method,order in [("roc",list("abcdefghij")),("km",list("abcd")),("cox",["a","b"]),
                             ("logistic",["Event","Event"]),("ols",["Y"])]:
            with self.assertRaises(ValueError):
                validate_plan(plan(method,order))

    def test_changed_or_incomplete(self):
        for name in ("renamed","unused"):
            with self.assertRaises(ValueError):
                prepare_input(self.table,plan("ols",["Time",name]))
        self.table["rows"][1][0] = "0"
        with self.assertRaises(ValueError):
            prepare_input(self.table,plan("km",["Time","Event"]))
