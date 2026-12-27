import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from linked import Book, summarize, interval
from projects import NAME, read_project, write_project


def sample():
    return dict(rows=[["A","1"], ["A","2"], ["A","4"], ["A","20"]],
                points=True, draft="draft", error="SD")


class LinkedTests(unittest.TestCase):
    def test_migrate_and_restore(self):
        with TemporaryDirectory() as folder:
            rev = write_project(folder,sample(),None)
            old = (Path(folder)/NAME).read_bytes()
            book = Book(read_project(folder)[0])
            self.assertEqual((Path(folder)/NAME).read_bytes(),old)
            saved = book.export("draft")
            write_project(folder,saved,rev)
            self.assertEqual(read_project(folder)[0],saved)
            self.assertEqual((Path(folder)/"history"/(rev+".json")).read_bytes(),old)

    def test_links(self):
        book = Book(sample())
        t, g, a = book.items
        t2 = book.copy(t,"B")
        a2 = book.create("analysis","B stats",t2)
        g2 = book.copy(g,"Another plot")
        self.assertEqual(book.children(a),[g,g2])
        old, other = book.result(a), book.result(a2)
        book.change(t,name="renamed")
        book.change(g,points=False)
        self.assertIs(book.result(a),old)
        with self.assertRaises(ValueError):
            book.remove(t)
        with self.assertRaises(ValueError):
            book.change(g,source=t)
        self.assertEqual(book.lineage(g),[t,a,g])
        book.change(t, rows=[["A","bad"]])
        self.assertTrue(book.result(a)[1])
        self.assertIs(book.result(a2),other)
        book.change(g2,source=a2)
        self.assertEqual(book.lineage(g2),[t2,a2,g2])
        book.change(a,source=t2)
        book.remove(t)
        self.assertEqual(book.result(a),other)
        with self.assertRaises(ValueError):
            book.remove(t2)

    def test_measures(self):
        rows = sample()["rows"]
        _,_,m,bounds = summarize(rows,"IQR")[0]
        self.assertEqual((m,bounds),(3,(1.75,8)))
        self.assertEqual(interval(m,bounds),bounds)
        sd = summarize(rows,"SD")[0][-1]
        self.assertAlmostEqual(sd,((421 - 27**2/4)/3)**0.5)
        self.assertAlmostEqual(summarize(rows,"SEM")[0][-1],sd/2)
