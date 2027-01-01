import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from studio import Studio,QApplication


class Context(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Studio(tmp.name)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.show()
        self.doc = self.w.active
        self.nav = self.doc.side.widget(0)
        self.bar = self.nav.context
        self.app.processEvents()
        self.doc.plot.grab()

    def tearDown(self):
        self.doc.dirty = False
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_click(self):
        p = self.doc.plot
        before = self.doc.data()
        h = next(h for h in p.hits if h[:2]==("point","Low") and p.hit(p.box(h).center())==h)
        QTest.mouseClick(p,Qt.MouseButton.LeftButton,pos=p.box(h).center().toPoint())
        self.assertIn(("point","Low"),p.fixed_selection)
        from time import monotonic
        end = monotonic()+2.5
        while not self.bar.isVisible() and monotonic()<end:
            QTest.qWait(20)
        self.assertTrue(self.bar.isVisible(),
                        (self.bar.signature,self.nav.isVisible(),p.fixed_selection,self.bar.timer.isActive()))
        self.assertTrue(self.nav.buttons[4].isChecked())
        self.assertEqual(p.panel.fine.symbols.scope.currentData(),"Low")
        self.assertEqual(self.doc.data(),before)
        self.bar.follow.click()
        p.fixed_selection = {("axis","y")}
        self.bar.sync()
        self.assertTrue(self.nav.buttons[4].isChecked())
        self.bar.follow.click()
        self.assertTrue(self.nav.buttons[0].isChecked())
        self.assertEqual(self.doc.data(),before)
        self.doc.side.setCurrentIndex(1)
        p.fixed_selection = {("group","High")}
        self.bar.sync()
        self.assertEqual(self.doc.side.currentIndex(),1)
        self.doc.side.setCurrentIndex(0)
        self.bar.sync()
        self.assertEqual(p.panel.fine.group.currentText(),"High")
        p.fixed_selection.clear()
        self.bar.sync()
        self.assertFalse(self.bar.isVisible())

    def test_layout(self):
        with patch("pages.QInputDialog.getText",return_value=("Layout",True)):
            self.doc.manage("layout")
        self.doc.layout_tools.add_current()
        page = self.doc.tabs.currentWidget()
        page.selected = {0}
        page.sync()
        self.bar.sync(True)
        self.assertTrue(self.nav.buttons[3].isChecked())
        self.assertEqual(self.bar.quick.text(),"打开源图")
