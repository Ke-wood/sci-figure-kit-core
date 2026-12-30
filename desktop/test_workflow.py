from copy import deepcopy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication
from studio import Studio
from linked import linked_sample
from workflow import preview,run


def example():
    return dict(op="workflow",graphs=[dict(name="Observations",view="dot"),
                                      dict(name="Means",view="bar",style=dict(title="Exposure"))],
                layout=dict(name="Figure 1",columns=2))


def analysis():
    return dict(name="One-way analysis",extension=dict(id="sci-figure/anova"),unit="animal")


class Workflow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.w = Studio(self.tmp.name)
        self.d = self.w.active
        self.d.populate(linked_sample())
        self.source = next(k for k,o in self.d.book.items.items() if o["kind"]=="analysis")
        self.d.tabs.setCurrentWidget(self.d.pages[self.source])
        self.orig = deepcopy(self.d.book.items)

    def tearDown(self):
        self.d.dirty = False
        self.w.close()
        self.w.deleteLater()
        self.tmp.cleanup()

    def test_reuse(self):
        proposal = preview(self.d,example())
        self.assertEqual(self.orig,self.d.book.items)
        with patch("workflow.calculate",side_effect=AssertionError):
            a,b,page = run(self.d.chat,proposal)
        self.assertEqual(self.d.current,page)
        for k in (a,b):
            self.assertEqual(self.d.book.items[k]["source"],self.source)
        self.assertEqual([p["graph"] for p in self.d.book.items[page]["panels"]],[a,b])
        self.assertEqual(self.d.chat.journal.events[0]["targets"],[a,b,page])
        self.assertEqual(self.d.book.items[b]["appearance"]["title"],"Exposure")

    def test_invalid(self):
        for cmd in (dict(example(),path="file"),dict(example(),graphs=[]),
                    dict(example(),graphs=[dict(name="a"),dict(name="a")]),
                    dict(example(),graphs=[dict(name="a",view="bogus")]),
                    dict(example(),graphs=[dict(name="a",style=dict(theme="bad"))]),
                    dict(example(),analysis=analysis())):
            with self.assertRaises(ValueError):
                preview(self.d,cmd)
        self.assertEqual(self.orig,self.d.book.items)

    def test_cancel(self):
        self.d.tabs.setCurrentWidget(self.d.pages[self.orig[self.source]["source"]])
        proposal = preview(self.d,dict(example(),analysis=analysis()))
        with patch("workflow.calculate",side_effect=ValueError("cancel")),self.assertRaises(ValueError):
            run(self.d.chat,proposal)
        self.assertEqual(self.orig,self.d.book.items)

    def test_stale(self):
        proposal = preview(self.d,example())
        self.d.book.change(self.source,name="Manual change")
        with self.assertRaises(ValueError):
            run(self.d.chat,proposal)
        self.assertEqual(self.d.book.items[self.source]["name"],"Manual change")

    def test_import_requires_local_valid_file(self):
        from pathlib import Path
        from workflow import select_file
        self.d.tabs.setCurrentWidget(self.d.pages[self.orig[self.source]["source"]])
        cmd = dict(example(),analysis=analysis(),import_name="Imported")
        proposal = preview(self.d,cmd)
        with self.assertRaises(ValueError):
            run(self.d.chat,proposal)
        path = Path(self.tmp.name)/"bad.csv"
        path.write_text("A,B\nControl,unknown\n",encoding="utf8")
        with patch("PySide6.QtWidgets.QFileDialog.getOpenFileName",return_value=(str(path),"")):
            with self.assertRaises(ValueError):
                select_file(self.d.chat,proposal)
        with self.assertRaises(ValueError):
            preview(self.d,dict(cmd,export=str(path)))
        self.assertEqual(self.orig,self.d.book.items)

    def test_analysis_only_and_no_direct_apply(self):
        self.d.tabs.setCurrentWidget(self.d.pages[self.orig[self.source]["source"]])
        cmd = dict(op="workflow",analysis=analysis(),graphs=[])
        b = self.d.chat.bridge
        b.cross.setChecked(True)
        b.mode.setCurrentIndex(1)
        b.toggle()
        req = dict(action="preview",revision=b.token(),command=cmd)
        self.assertEqual(b.request(req)["preview"]["graphs"],[])
        with self.assertRaises(ValueError):
            b.request(dict(req,action="apply"))
        self.assertEqual(self.orig,self.d.book.items)

    def test_failed_creation(self):
        proposal = preview(self.d,example())
        with patch.object(self.d,"redraw",side_effect=ValueError("failed")),self.assertRaises(ValueError):
            run(self.d.chat,proposal)
        self.assertEqual(self.orig,self.d.book.items)
        self.assertEqual(set(self.d.pages),set(self.orig))
        self.assertEqual(self.d.current,self.source)

    def test_readonly_review(self):
        b = self.d.chat.bridge
        b.cross.setChecked(True)
        b.toggle()
        req = dict(action="preview",revision=b.token(),command=example())
        self.assertTrue(b.request(req)["preview"]["reuse"])
        with self.assertRaises(ValueError):
            b.request(dict(req,action="apply"))
        self.assertTrue(b.request(dict(req,action="review"))["queued"])
        b.stop()
        self.assertIsNone(self.d.chat.pending)
        self.assertEqual(self.orig,self.d.book.items)
