import unittest
from page_axes import assign,prune,validate


class Links(unittest.TestCase):
    def setUp(self):
        self.item = dict(panels=[dict(graph=k) for k in "abcd"],uniform={"share_y":True})

    def test_split(self):
        cfg = assign(self.item,"ab","y",{"min":0})
        self.assertEqual([g["graphs"] for g in cfg["axis_groups"]],[list("cd"),list("ab")])
        self.assertTrue(self.item["uniform"]["share_y"])
        self.item["uniform"] = cfg
        self.item["uniform"] = assign(self.item,"bc","x",{})
        result = assign(self.item,"b","y",None)
        self.assertEqual([g["graphs"] for g in result["axis_groups"]],[list("cd"),["a"],list("bc")])
        self.assertEqual(len(prune(result,{"a"})["axis_groups"]),1)

    def test_invalid(self):
        for k,a,s in [("z","x",{}),("a","z",{}),("a","x",{"step":0}),("c","y",{"max":float("nan")})]:
            with self.assertRaises(ValueError):
                assign(self.item,k,a,s)

    def test_duplicate(self):
        cfg = assign(self.item,"ab","x",{})
        cfg["axis_groups"] *= 2
        with self.assertRaises(ValueError):
            validate(dict(self.item,uniform=cfg))
