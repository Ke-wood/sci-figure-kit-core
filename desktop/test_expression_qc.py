import unittest
from types import SimpleNamespace
from uuid import uuid4
from graph_style import views
from linked import Book
from methods import prepare_input


class QualityTests(unittest.TestCase):
    def setUp(self):
        self.table = dict(kind="table",name="Counts",id=str(uuid4()),layout="Counts",
                          headers=["ID","A:1","A:2","B:3","B:4"],rows=[["f","1","1","2","3"]])
        self.book = Book(dict(objects=[self.table],draft=""))
        self.de = dict(method="edger",interval="QL F-test",annotation="none",unit="sample")
        self.parent = self.book.analysis(self.table["id"],"edgeR",self.de)
        self.plan = dict(method="expr_qc",interval="Descriptive",annotation="none",unit="sample",
                         qc=dict(upstream=self.parent,top=30,direction="Both",batch={}))
        self.report = SimpleNamespace(snapshot=dict(sha256="source"),tables={
            "Samples":[["Sample","Group","Factor"],["1","A",1],["2","A",1],["3","B",1],["4","B",1]],
            "Summary":[["Metric","Value"],["engine","edgeR QL"],["comparison","B"],["reference","A"]],
            "Features":[["label","log2FC","q","status"],["f",-2,.01,"tested"]]})

    def test_alignment(self):
        data = prepare_input(self.table,self.plan,self.report)
        self.assertEqual(data["rows"],[["f",-2,.01,"tested","1","1","2","3"]])
        self.assertEqual(data["upstream_sha256"],"source")
        self.report.tables["Samples"][1][0] = "unknown"
        with self.assertRaises(ValueError):
            prepare_input(self.table,self.plan,self.report)

    def test_reject_bad_options(self):
        for params in [dict(top=151),dict(top=0),dict(direction="all"),dict(batch={"1":"B1"})]:
            with self.assertRaises(ValueError):
                prepare_input(self.table,dict(self.plan,qc=dict(self.plan["qc"],**params)),self.report)

    def test_links_and_views(self):
        qc = self.book.analysis(self.table["id"],"QC",self.plan)
        plot = self.book.create("graph","PCA",qc)
        self.assertEqual(list(self.book.affected(self.parent)),[self.parent,qc,plot])
        self.assertIn("ma",views("edger"))
        self.assertNotIn("ma",views("volcano"))
        self.assertEqual(len(views("expr_qc")),4)
        with self.assertRaises(ValueError):
            self.book.remove(self.parent)
