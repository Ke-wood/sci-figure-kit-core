from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from PySide6.QtCore import QPoint,QPointF,Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from studio import Studio,QApplication

LEFT = Qt.MouseButton.LeftButton
MID = Qt.MouseButton.MiddleButton
CTRL = Qt.KeyboardModifier.ControlModifier


class CanvasNavigation(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Studio(tmp.name)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.resize(1500,900)
        self.w.show()
        self.app.processEvents()
        self.d = self.w.active
        self.addCleanup(self.cleanup)

    def cleanup(self):
        self.d.dirty = False
        self.w.close()

    def test_zoom_and_middle_button(self):
        p = self.d.plot
        initial = self.d.data()
        point = QPointF(p.rect().center())+QPointF(100,50)
        event = QWheelEvent(point,point,QPoint(),QPoint(0,120),Qt.MouseButton.NoButton,
                            Qt.KeyboardModifier.NoModifier,Qt.ScrollPhase.ScrollUpdate,False)
        self.app.sendEvent(p,event)
        view = p.viewport_state
        self.assertAlmostEqual(view.zoom,1.2)
        self.assertAlmostEqual((point.x()-p.frame().x())/p.frame().width(),point.x()/p.width())
        QTest.keyClick(p,Qt.Key.Key_Plus,CTRL)
        self.assertAlmostEqual(view.zoom,1.5)
        before = p.frame()
        pos = point.toPoint()
        QTest.mousePress(p,MID,pos=pos)
        QTest.mouseMove(p,pos+QPoint(30,-20))
        QTest.mouseRelease(p,MID,pos=pos+QPoint(30,-20))
        self.assertAlmostEqual(p.frame().x()-before.x(),30)
        self.assertEqual(self.w.zoom_strip.percent.text(),"150%")
        self.assertEqual(initial,self.d.data())
        self.assertFalse(self.d.dirty)
        QTest.keyClick(p,Qt.Key.Key_0,CTRL)
        self.assertEqual(view.zoom,1)
        self.assertEqual(view.offset,(0,0))

    def test_zoomed_hit_and_drag(self):
        p = self.d.plot
        p.grab()
        hit = next(h for h in p.hits if h[0]=="text")
        p.viewport_state.scale(2,p.box(hit).center())
        p.grab()
        original = p.box(hit).center()
        pt = original.toPoint()
        self.assertEqual(p.hit(pt)[1],hit[1])
        QTest.mousePress(p,LEFT,pos=pt)
        QTest.mouseRelease(p,LEFT,pos=pt+QPoint(28,16))
        p.grab()
        after = p.box(next(h for h in p.hits if h[1]==hit[1])).center()
        self.assertAlmostEqual(after.x()-original.x(),28,places=3)
        self.assertAlmostEqual(after.y()-original.y(),16,places=3)
        menu = p.viewport_state.menu(QPointF(after))
        menu.actions()[0].trigger()
        self.assertEqual(self.d.graph_panel.fine.section.currentData(),5)
        self.d.graph_panel.undo.click()
        self.assertNotIn("appearance",self.d.book.items[self.d.current])

    def test_layout_space_and_panel_position(self):
        with patch("pages.QInputDialog.getText",return_value=("Page",True)):
            self.d.manage("layout")
        p = self.d.pages[self.d.current]
        self.d.layout_tools.add_current()
        self.app.processEvents()
        view = p.viewport_state
        point = p.rect_for(p.item["panels"][0]).center()
        view.scale(2,point)
        pt = point.toPoint()
        before = self.d.data()
        QTest.keyPress(p,Qt.Key.Key_Space)
        QTest.mousePress(p,LEFT,pos=pt)
        QTest.mouseRelease(p,LEFT,pos=pt-QPoint(32,20))
        QTest.keyRelease(p,Qt.Key.Key_Space)
        self.assertEqual(self.d.data(),before)
        self.assertEqual(p.hit(point),0)
        old = p.item["panels"][0]
        scale = p.frame()[1]
        QTest.mousePress(p,LEFT,pos=pt)
        QTest.mouseRelease(p,LEFT,Qt.KeyboardModifier.AltModifier,pos=pt+QPoint(35,24))
        self.assertAlmostEqual(p.item["panels"][0]["x"]-old["x"],35/scale)
        self.assertTrue(any("打开源图" in a.text() for a in view.menu(point).actions()))
