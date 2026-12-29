import unittest
from types import SimpleNamespace
from uuid import uuid4

from linked import Book
from methods import prepare_input,validate_plan


class JointTests(unittest.TestCase):
    def setUp(self):
        self.table = dict(kind="table",name="Counts",id=str(uuid4()),layout="Counts",
                          headers=["ID","1","2","3","4"],rows=[["f","1","1","2","3"]])
        self.book = Book(dict(objects=[self.table],draft=""))
        self.sheet = self.book.sheet("Metadata","SampleInfo")
        self.sources = []
        self.reports = {}
        for i in (1,-1):
            spec = dict(sheet=self.sheet,weights=dict(A=i,B=-i))
            plan = dict(method="edger",interval="QL F-test",annotation="none",unit="sample",design=spec)
            uid = self.book.analysis(self.table["id"],str(i),plan)
            self.sources.append(uid)
            self.reports[uid] = SimpleNamespace(snapshot=dict(sha256=uid),tables={
                "Summary":[["Metric","Value"],["engine","edgeR"],["R","4"],["packages","a"],
                           ["comparison",str(i)],["reference","base"]],
                "Samples":[["Sample","Group"],["1","A"]],
                "Features":[["label","log2FC","q","status","lower95","upper95"],
                            ["f",i,.01,"tested",None,None],["g",0,.3,"tested",None,None]]})
        self.cfg = dict(sources=self.sources,top=12,direction="Both",focus="",mask="01",exact=True)
        self.plan = dict(method="joint",interval="Model intervals",unit="feature",annotation="none",joint=self.cfg)
        self.uid = self.book.analysis(self.table["id"],"Joint",self.plan)

    def request(self):
        return prepare_input(self.table,self.plan,self.reports,self.book.items)

    def test_identity_and_order(self):
        feats = self.reports[self.sources[1]].tables["Features"]
        feats[1:] = feats[:0:-1]
        self.assertEqual(self.request()["rows"][0][2],[-1,.01,None,None,"tested"])
        feats.pop()
        with self.assertRaises(ValueError):
            self.request()

    def test_reject_incompatible(self):
        left,right = self.sources
        spec = self.book.items[right]["plan"]
        spec["method"] = "limma"
        with self.assertRaises(ValueError):
            self.request()
        spec["method"] = "edger"
        spec["design"] = self.book.items[left]["plan"]["design"]
        with self.assertRaises(ValueError):
            self.request()
        self.reports[left].snapshot = None
        with self.assertRaises(ValueError):
            self.request()

    def test_branch(self):
        self.assertEqual(list(self.book.affected(self.sheet)).count(self.uid),1)
        with self.assertRaises(ValueError):
            self.book.remove(self.sources[0])
        copy = self.book.copy_branch(self.table["id"],"Counts 2")
        children = self.book.children(copy)
        clone = next(k for k in children if "joint" in self.book.items[k]["plan"])
        self.assertEqual(set(self.book.items[clone]["plan"]["joint"]["sources"]),set(children)-{clone})
        self.assertNotIn(clone,self.book.affected(self.sources[0]))

    def test_bad_mask(self):
        for params in [dict(mask="00"),dict(mask="1"),dict(exact=1),dict(sources=self.sources[:1]*2)]:
            with self.assertRaises(ValueError):
                validate_plan(dict(self.plan,joint=dict(self.cfg,**params)))
