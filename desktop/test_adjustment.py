import unittest
from followup import adjust, ADJUST
from linked import Book


class Families(unittest.TestCase):
    def test_unsorted_and_ties(self):
        raw = [.04,.01,.01,.8]
        for method,expected in zip(ADJUST,[[.08,.04,.04,.8],[.16,.04,.04,1],[.16/3,.02,.02,.8]]):
            for a,b in zip(adjust(raw,method),expected):
                self.assertAlmostEqual(a,b)
        for invalid in ([],[float("nan")],[1.2]):
            with self.assertRaises(ValueError):
                adjust(invalid,"Holm")

    def test_dependency(self):
        book = Book(dict(rows=[["g","1"]],points=True,error="SD",draft=""))
        t,g,a=book.items
        plan=dict(method="welch",interval="SD",unit="sample",annotation="none")
        x=book.analysis(t,"raw",plan)
        f=book.create("adjustment","correct",x)
        self.assertEqual(book.lineage(f),[t,x,f])
        with self.assertRaises(ValueError):
            book.analysis(t,"other",dict(plan,method="oneway"),x)
        with self.assertRaises(ValueError):
            book.change(f,source=a)
