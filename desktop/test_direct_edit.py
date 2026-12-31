from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication,QToolButton
from PySide6.QtTest import QTest
from studio import Studio
from canvas_edit import editable

LEFT = Qt.MouseButton.LeftButton


class Direct(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.w = Studio(self.tmp.name)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.show()
        self.app.processEvents()
        self.d = self.w.active
        self.p = self.d.plot
        self.p.grab()

    def tearDown(self):
        self.d.dirty = False
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()
        self.tmp.cleanup()

    def click(self,kind,key,mod=Qt.KeyboardModifier.NoModifier):
        p = self.p
        item = next(h for h in p.hits if h[0]==kind and h[1]==key and p.hit(p.box(h).center())==h)
        QTest.mouseClick(p,LEFT,mod,pos=p.box(item).center().toPoint())
        self.assertTrue(p.palette_bar.isVisible())
        return {b.text():b for b in p.palette_bar.findChildren(QToolButton)}

    def test_scoped_point_history(self):
        before = self.d.data()
        tools = self.click("point","Low")
        from direct_edit import capture_canvas
        self.assertNotEqual(capture_canvas(self.p).toImage(),self.p.grab().toImage())
        self.assertTrue(self.p.palette_bar.isVisible())
        self.assertEqual(self.d.data(),before)
        next(a for a in tools["点形"].menu().actions() if a.text()=="菱形").trigger()
        self.assertEqual(self.d.graph_panel.fine.data["symbols"],{"Low":{"shape":"diamond"}})
        self.d.graph_panel.undo.click()
        self.assertEqual(self.d.data(),before)
        self.d.graph_panel.redo.click()
        self.assertEqual(self.d.graph_panel.fine.data["symbols"]["Low"]["shape"],"diamond")

    def test_shared_selection(self):
        before = self.d.data()
        self.click("text","group:Low")
        buttons = self.click("text","group:High",Qt.KeyboardModifier.ControlModifier)
        self.assertIn("格式 ×2",buttons)
        self.assertNotIn("改文字",buttons)
        QTest.keyClick(self.p,Qt.Key.Key_Up,Qt.KeyboardModifier.ShiftModifier)
        moves = self.d.graph_panel.fine.data["moves"]
        self.assertEqual(set(moves),{"group:Low","group:High"})
        self.assertEqual(moves["group:High"],moves["group:Low"])
        self.assertLess(moves["group:Low"][1],0)
        self.d.graph_panel.undo.click()
        self.assertEqual(self.d.data(),before)
        self.assertFalse(editable(("text","0:y",[],"95% CI")))

    def test_navigation(self):
        s = self.d.side.widget(0)
        old = self.d.data()
        for target in (0,1,2,4,5,6,7):
            s.buttons[target].click()
            self.app.processEvents()
            self.assertEqual(self.d.graph_panel.fine.section.currentData(),target)
        self.assertEqual(old,self.d.data())
        self.assertTrue(s.head.isVisible())
        self.assertGreaterEqual(s.viewport().y(),s.head.height())
        self.d.tabs.setCurrentWidget(self.d.table)
        self.assertFalse(s.head.isVisible())

    def test_layout(self):
        with patch("pages.QInputDialog.getText",return_value=("Page",True)):
            self.d.manage("layout")
        p = self.d.tabs.currentWidget()
        self.d.layout_tools.add_current()
        self.app.processEvents()
        before = self.d.data()
        center = p.rect_for(p.item["panels"][0]).center().toPoint()
        QTest.mouseClick(p,LEFT,pos=center)
        self.assertTrue(p.palette_bar.isVisible())
        self.assertEqual(before,self.d.data())
        old = p.item["panels"][0]["x"]
        QTest.keyClick(p,Qt.Key.Key_Right)
        self.assertAlmostEqual(p.item["panels"][0]["x"],old+.1)
        p.travel()
        self.assertEqual(before,self.d.data())
        self.d.side.widget(0).buttons[5].click()
        self.assertEqual(self.d.layout_tools.selector.currentIndex(),5)
