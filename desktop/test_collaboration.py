from copy import deepcopy
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication
from studio import Studio
from linked import linked_sample
from hybrid import svg_layer
from actions import prepare


class TestCollaboration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = TemporaryDirectory()
        self.w = Studio(self.temp.name)
        self.d = self.w.active
        self.d.populate(linked_sample())
        self.b = self.d.chat.bridge
        self.go("Dot plot")
        self.b.mode.setCurrentIndex(1)
        self.b.toggle()
        self.assertTrue(self.b.key,self.b.note.text())

    def go(self,name):
        obj = next(o for o in self.d.book.items.values() if o["name"]==name)
        self.d.tabs.setCurrentWidget(self.d.pages[obj["id"]])

    def tearDown(self):
        self.d.dirty = False
        self.b.stop()
        self.w.close()
        self.temp.cleanup()

    def call(self,cmd,action="apply",rev=None):
        return self.b.request(dict(action=action,command=cmd,revision=rev or self.b.token()))

    def test_edit_and_history(self):
        before = deepcopy(self.d.book.items)
        state = self.b.request(dict(action="state"))
        self.assertNotIn("rows",state["context"]["graph"])
        cmd = dict(op="graph",style=dict(title="Study"),extensions=[dict(id="sci-figure/bars")])
        check = self.call(cmd,"preview")
        self.assertEqual(check["preview"]["title"],"Study")
        self.assertEqual(before,self.d.book.items)
        with patch("analyze.Report.start",side_effect=AssertionError):
            self.call(cmd)
            self.assertEqual(self.b.state()["context"]["graph"]["title"],"Study")
            self.call(dict(op="undo"))
            self.assertEqual(before,self.d.book.items)
            self.call(dict(op="redo"))
        with self.assertRaises(ValueError):
            self.call(cmd,rev=state["revision"])

    def test_table_and_selection(self):
        self.go("Exposure")
        state = self.b.state()
        self.d.table.setCurrentCell(2,1)
        self.assertNotEqual(state["revision"],self.b.token())
        cmd = dict(op="analyze",extension=dict(id="sci-figure/summary"),unit="animal",graph=True)
        self.call(cmd)
        self.assertEqual(self.b.state()["context"]["object"],"graph")

    def test_svg_and_chat(self):
        layer = svg_layer('<svg viewBox="0 0 30 30"><text id="a" x="0" y="10">First</text></svg>')
        from graph_style import defaults
        self.d.book.change(self.d.current,appearance=dict(defaults({}),fine=dict(hybrid=[layer])))
        cmd = dict(op="graph",edits=[dict(layer=0,ids=["a"],changes=dict(text="Second"))])
        elements = self.b.request(dict(action="elements",revision=self.b.token(),layer=0))
        self.assertEqual(elements["elements"][-1]["text"],"First")
        plan = prepare(self.d,cmd)
        self.d.chat.apply_plan(plan)
        self.assertIn("Second",self.d.book.items[self.d.current]["appearance"]["fine"]["hybrid"][0]["svg"])
        self.d.chat.revert()
        self.assertEqual(self.d.book.items[self.d.current]["appearance"]["fine"]["hybrid"][0],layer)
        self.d.chat.mode.setCurrentIndex(1)
        self.assertNotIn("First",self.d.chat.prompt())

    def test_readonly_and_switch(self):
        self.b.stop()
        self.b.mode.setCurrentIndex(0)
        self.b.toggle()
        cmd = dict(op="graph",style=dict(title="Test"))
        self.call(cmd,"preview")
        with self.assertRaises(ValueError):
            self.b.request(dict(action="canvas",revision=self.b.token()))
        with self.assertRaises(ValueError):
            self.call(cmd)
        self.d.populate(linked_sample())
        self.assertFalse(self.b.key)

    def test_reject_invalid_and_stale(self):
        old = self.b.token()
        self.go("Bar plot")
        self.go("Dot plot")
        with self.assertRaises(ValueError):
            self.call(dict(op="graph",view="box"),rev=old)
        for cmd in [dict(op="script"),dict(op="graph",style=dict(fine=dict(spread="SEM"))),
                    dict(op="graph",style=dict(grid="no")),dict(op="graph",edits=[dict(layer=0)])]:
            with self.assertRaises(ValueError):
                self.call(cmd)

    def test_layout(self):
        with patch("pages.QInputDialog.getText",return_value=("Sheet layout",True)):
            graph = self.d.current
            self.d.manage("layout")
        page = self.d.pages[self.d.current]
        page.add(graph)
        before = deepcopy(page.item)
        self.call(dict(op="layout",panels=[dict(index=0,w=40,h=35)]))
        self.assertEqual(page.item["panels"][0]["w"],40)
        self.call(dict(op="undo"))
        self.assertEqual(page.item,before)


    def test_sidebar_direct(self):
        from actions import stamp
        c = self.d.chat
        c.mode.setCurrentIndex(2)
        c.turn = (stamp(self.d),0,"change",2,"Dot plot")
        c.remainder = c.streaming = ""
        c.stream_scope = c.scope
        c.complete('updated\n@@ACTION {"op":"graph","style":{"title":"From AI"}}',"")
        self.assertEqual(self.b.state()["context"]["graph"]["title"],"From AI")
        c.revert()
        self.assertEqual(self.b.state()["context"]["graph"]["title"],"")

    def test_new_graph_and_switch(self):
        old = self.d.current
        self.call(dict(op="new_graph",name="Sibling"))
        self.assertNotEqual(old,self.d.current)
        self.assertEqual(self.d.book.items[old]["source"],self.d.book.items[self.d.current]["source"])
        self.d.dirty = False
        from pathlib import Path
        folder = Path(self.temp.name)/"second"
        folder.mkdir()
        self.w.new_path(folder,self.d.data())
        self.assertIsNot(self.w.active,self.d)
        self.assertFalse(self.b.key)
        with self.assertRaises(ValueError):
            self.b.request(dict(action="state"))
        self.w.active.dirty = False


    def test_native_drag_snap_against_frame(self):
        from PySide6.QtCore import QPointF,Qt
        plot = self.d.plot
        self.w.show()
        self.app.processEvents()
        plot.grab()
        item = next(h for h in plot.hits if h[0]=="text")
        box = plot.union_box(item)
        delta = QPointF(plot.frame().center().x()-box.center().x()+2,0)
        self.w.options.setValue("editing/snap",True)
        self.w.options.setValue("editing/guides",True)
        snapped = plot.aligned(item,delta,False)
        self.assertAlmostEqual(snapped.x(),delta.x()-2)
        self.assertAlmostEqual(plot.guides[0],plot.frame().center().x())
        self.assertEqual(plot.aligned(item,delta,Qt.KeyboardModifier.AltModifier),delta)
        self.w.options.setValue("editing/snap",False)
        self.assertEqual(plot.aligned(item,delta,False),delta)
        self.assertIsNotNone(plot.guides[0])
