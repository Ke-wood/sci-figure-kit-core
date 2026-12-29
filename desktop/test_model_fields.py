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

    def test_validation_settings(self):
        cfg = dict(folds=5,reps=500,seed=42,references={},robust=False,interactions=[])
        model = plan("logistic",["Event","X"])
        validate_plan(dict(model,options=cfg))
        for fields in [dict(folds=1),dict(reps=5),dict(seed=-3),dict(references={"Event":"0"}),
                       dict(interactions=[["X","X"]]),dict(seed=True)]:
            with self.assertRaises(ValueError):
                validate_plan(dict(model,options=dict(cfg,**fields)))

    def test_categorical_reference(self):
        from model_options import defaults
        for i,r in enumerate(self.table["rows"]):
            r[1] = ("Blue","Red")[i%2]
        model = plan("logistic",["Event","X"])
        cfg = defaults(self.table,"logistic",model["variables"])
        self.assertEqual(cfg["references"],{"X":"Blue"})
        result = prepare_input(self.table,dict(model,options=cfg))
        self.assertEqual(result["rows"][0][2],"Blue")
        with self.assertRaises(ValueError):
            prepare_input(self.table,dict(model,options=dict(cfg,references={"X":"Other"})))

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
