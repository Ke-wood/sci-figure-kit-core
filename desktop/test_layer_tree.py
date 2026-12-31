from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from studio import Studio,QApplication
from layer_tree import align_graph

LEFT = Qt.MouseButton.LeftButton


class Tree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.host = Studio(self.tmp.name)
        self.host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.host.show()
        self.d = self.host.active
        self.p = self.d.plot
        self.d.sections["objects"].expand()
        self.app.processEvents()
        self.p.grab()
        self.layers = self.d.layer_tree
        self.layers.sync()

    def tearDown(self):
        self.d.dirty = False
        self.host.close()
        self.host.deleteLater()
        self.app.processEvents()
        self.tmp.cleanup()

    def test_selection(self):
        p,t = self.p,self.layers
        old = self.d.data()
        t.nodes["text","group:Low"].setSelected(True)
        t.nodes["text","group:High"].setSelected(True)
        self.assertEqual(p.chosen,{"group:High","group:Low"})
        self.assertEqual(self.d.data(),old)
        align_graph(p,"left")
        self.assertTrue(p.panel.fine.data["moves"])
        p.panel.undo.click()
        self.assertEqual(self.d.data(),old)
        p.grab()
        point = next(h for h in p.hits if h[0]=="point" and h[1]=="Low" and p.hit(p.box(h).center())==h)
        QTest.mouseClick(p,LEFT,pos=p.box(point).center().toPoint())
        t.sync()
        self.assertTrue(t.nodes["point","Low"].isSelected())

    def test_marquee(self):
        p = self.p
        a,b = QPoint(2,2),QPoint(p.width()-3,p.height()-3)
        QTest.mousePress(p,LEFT,pos=a)
        QTest.mouseMove(p,b)
        QTest.mouseRelease(p,LEFT,pos=b)
        self.assertIn("group:Low",p.chosen)
        self.assertIn("group:High",p.chosen)
        self.layers.sync()
        self.assertGreaterEqual(len(self.layers.tree.selectedItems()),2)
        QTest.keyClick(p,Qt.Key.Key_Escape)
        self.assertFalse(p.chosen)

    def test_layout(self):
        with patch("pages.QInputDialog.getText",return_value=("Pair",True)):
            self.d.manage("layout")
        page = self.d.tabs.currentWidget()
        self.d.layout_tools.add_current()
        self.app.processEvents()
        a,b = QPoint(1,1),QPoint(page.width()-2,page.height()-2)
        QTest.mousePress(page,LEFT,pos=a)
        QTest.mouseMove(page,b)
        QTest.mouseRelease(page,LEFT,pos=b)
        self.assertEqual(page.selected,{0})
        self.layers.sync()
        self.assertTrue(self.layers.nodes["panel",0].isSelected())
        self.layers.tree.clearSelection()
        self.assertFalse(page.selected)
