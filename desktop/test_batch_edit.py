from copy import deepcopy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication
from studio import Studio
from linked import linked_sample
from actions import prepare


class Batch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.w = Studio(self.tmp.name)
        self.doc = self.w.active
        self.doc.populate(linked_sample())
        self.b = self.doc.chat.bridge
        self.b.mode.setCurrentIndex(1)
        self.b.cross.setChecked(True)
        self.b.toggle()
        self.a,self.c = [o["id"] for o in self.doc.book.items.values() if o["kind"]=="graph"][:2]
        self.doc.tabs.setCurrentWidget(self.doc.pages[self.a])
        self.steps = [
            dict(target=self.a,command=dict(op="graph",style=dict(title="Trial A"))),
            dict(target=self.c,command=dict(op="graph",style=dict(title="Trial B"))),
            dict(target=self.a,command=dict(op="graph",style=dict(theme="muted")))]
        self.batch = dict(op="batch",steps=self.steps)

    def call(self,command,action="apply"):
        return self.b.request(dict(action=action,revision=self.b.token(),command=command))

    def tearDown(self):
        self.doc.dirty = False
        self.w.close()
        self.tmp.cleanup()

    def test_inherited_appearance_in_both_directions(self):
        from batch_edit import describe
        from graph_style import defaults
        plan = dict(method="kruskal",theme="muted")
        items = {"a":dict(plan=plan)}
        graph = dict(kind="graph",name="Trial",source="a")
        before = {"g":graph}
        after = {"g":dict(graph,appearance=dict(defaults(plan),title="Treatment"))}
        for start,end in ((before,after),(after,before)):
            changes = describe(start,end,items)[0]["changes"]
            self.assertEqual([v["field"] for v in changes],["appearance.title"])

    def test_atomic_history(self):
        before = deepcopy(self.doc.book.items)
        preview = self.call(self.batch,"preview")["preview"]
        self.assertEqual(len(preview["diff"]),2)
        self.assertEqual(self.doc.book.items,before)
        self.assertEqual(self.b.request(dict(action="history"))["events"],[])
        self.call(self.batch)
        after = deepcopy(self.doc.book.items)
        self.assertEqual(after[self.a]["appearance"]["theme"],"muted")
        self.assertEqual(after[self.a]["appearance"]["title"],"Trial A")
        self.assertEqual(after[self.c]["appearance"]["title"],"Trial B")
        self.assertEqual(self.doc.current,self.a)
        self.call(dict(op="undo_batch"))
        self.assertEqual(self.doc.book.items,before)
        self.call(dict(op="redo_batch"))
        self.assertEqual(self.doc.book.items,after)
        self.assertEqual(len(self.b.request(dict(action="history"))["events"]),3)

    def test_invalid_and_interrupted(self):
        before = deepcopy(self.doc.book.items)
        self.steps[-1]["command"]["style"]["theme"] = "bad"
        with self.assertRaisesRegex(ValueError,"第 3 步"):
            self.call(self.batch)
        self.assertEqual(before,self.doc.book.items)
        self.assertFalse(self.doc.chat.journal.done)
        self.steps.pop()
        with patch.object(self.doc,"redraw",side_effect=[ValueError("failed"),None]):
            with self.assertRaises(ValueError):
                self.call(self.batch)
        self.assertEqual(before,self.doc.book.items)
        self.assertFalse(self.doc.chat.journal.done)

    def test_human_change(self):
        self.call(self.batch)
        self.call(dict(op="graph",style=dict(title="Manual")))
        with self.assertRaises(ValueError):
            self.call(dict(op="undo_batch"))
        self.assertEqual(self.doc.book.items[self.a]["appearance"]["title"],"Manual")
        self.call(dict(op="undo"))
        self.call(dict(op="undo_batch"))

    def test_permissions(self):
        self.b.stop()
        self.b.cross.setChecked(False)
        self.b.toggle()
        self.assertNotIn("canvases",self.b.state()["context"])
        with self.assertRaises(ValueError):
            self.call(self.batch)
        self.b.stop()
        self.b.mode.setCurrentIndex(0)
        self.b.cross.setChecked(True)
        self.b.toggle()
        self.call(self.batch,"preview")
        self.assertTrue(self.call(self.batch,"review")["queued"])
        self.assertTrue(self.doc.chat.preview.isEnabled())
        with self.assertRaises(ValueError):
            self.call(self.batch)
        self.b.stop()
        self.assertIsNone(self.doc.chat.pending)

    def test_layout_same_batch(self):
        with patch("pages.QInputDialog.getText",return_value=("Figure",True)):
            self.doc.manage("layout")
        page = self.doc.pages[self.doc.current]
        page.add(self.a)
        original = deepcopy(page.item)
        self.steps.append(dict(target=self.doc.current,command=dict(op="layout",panels=[dict(index=0,w=45,h=40)])))
        plan = prepare(self.doc,self.batch)
        self.doc.chat.apply_plan(plan)
        self.assertEqual(page.item["panels"][0]["w"],45)
        self.call(dict(op="undo_batch"))
        self.assertEqual(original,page.item)
