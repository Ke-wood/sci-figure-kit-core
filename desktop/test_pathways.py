import unittest
from types import SimpleNamespace
from uuid import uuid4
from linked import Book
from methods import prepare_input
from pathways import parse_gmt


class PathwayTests(unittest.TestCase):
    def setUp(self):
        self.table = dict(kind="table",name="Counts",id=str(uuid4()),layout="Counts",
                          headers=["ID","A:1","A:2","B:3","B:4"],rows=[["f","1","1","2","3"]])
        self.book = Book(dict(objects=[self.table],draft=""))
        self.de = dict(method="edger",interval="QL F-test",annotation="none",unit="sample")
        self.parent = self.book.analysis(self.table["id"],"edgeR",self.de)
        self.plan = dict(method="gsea",interval="Permutation FDR",annotation="none",unit="feature",
                         pathway=dict(upstream=self.parent,gmt="term\tinfo\tf",library="GO",direction="Both"))
        self.target = self.book.analysis(self.table["id"],"GSEA",self.plan)
        self.graph = self.book.create("graph","GSEA view",self.target)

    def test_dependency(self):
        self.assertEqual(list(self.book.affected(self.parent)),[self.parent,self.target,self.graph])
        self.assertEqual(len(list(self.book.affected(self.table["id"]))),4)
        old = self.book.versions[self.target]
        self.book.analysis(self.table["id"],"edgeR",self.de,self.parent)
        self.assertGreater(self.book.versions[self.target],old)
        with self.assertRaises(ValueError):
            self.book.remove(self.parent)
        with self.assertRaises(ValueError):
            self.book.analysis(self.table["id"],"invalid",dict(self.plan,pathway=dict(
                self.plan["pathway"],upstream=self.target)))

    def test_copy_entire_branch(self):
        for uid in (self.table["id"],self.parent):
            other = self.book.copy_branch(uid,"copy "+uid)
            source = other if uid==self.parent else self.book.children(other)[0]
            derived, = self.book.pathways_for(source)
            self.assertNotEqual(derived,self.target)
            self.assertEqual(self.book.items[derived]["source"],self.book.items[source]["source"])

    def test_signed_statistic(self):
        with self.assertRaises(ValueError):
            prepare_input(self.table,self.plan)
        parent = SimpleNamespace(snapshot=dict(sha256="test"),tables={
            "Summary":[["Metric","Value"],["engine","edgeR QL"],["comparison","B"],["reference","A"]],
            "Features":[["label","log2FC","q","statistic","status"],["f",-2,.01,9,"tested"]]})
        req = prepare_input(self.table,self.plan,parent)
        self.assertEqual(req["rows"][0][3],-3)
        self.assertEqual(req["contrast"],"B vs A")

    def test_gmt(self):
        self.assertEqual(parse_gmt("t\tinfo\ta\ta\tA"),{"t":["a","A"]})
        for bad in ("no tab","term\tdesc","t\t\tg\nt\t\tg"):
            with self.assertRaises(ValueError):
                parse_gmt(bad)
