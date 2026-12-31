from tempfile import TemporaryDirectory
import unittest
from time import monotonic
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from studio import Studio,QApplication
from analyze import Analyze
from method_browser import feedback


class Browser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.w = Studio(tmp.name)
        self.addCleanup(self.w.close)
        self.doc = self.w.active
        self.d = Analyze(self.doc)
        self.d.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.d.show()
        self.addCleanup(self.d.reject)

    def test_live(self):
        d = self.d
        before = self.doc.data()
        d.find_method.setText("ANOVA")
        self.assertGreaterEqual(d.catalog.count(),2)
        self.assertFalse(d.run.isEnabled())
        d.catalog.setCurrentRow(0)
        self.assertTrue(d.run.isEnabled())
        self.assertEqual(d.method.currentData(),"oneway")
        d.error.setCurrentText("SEM")
        d.unit.setText("sample")
        d.confirm.setChecked(True)
        deadline = monotonic()+3
        while d.check_timer.isActive() and monotonic()<deadline:
            QTest.qWait(20)
        self.assertFalse(d.check_timer.isActive())
        self.assertIn("输入预检通过",d.feedback.text())
        self.assertIn("SEM",d.feedback.text())
        d.name.setText(d.source.currentText())
        feedback(d)
        self.assertIn("唯一",d.feedback.text())
        self.assertEqual(before,self.doc.data())

    def test_switch(self):
        d = self.d
        key = d.book.sheet("Paired","Column")
        d.book.items[key].update(headers=["A","B"],rows=[["1",""],["2","3"]])
        d.source.addItem("Paired",key)
        d.source.setCurrentIndex(d.source.count()-1)
        d.find_method.setText("配对")
        d.method.setCurrentIndex(d.method.findData("paired"))
        feedback(d)
        self.assertIn("检查输入",d.feedback.text())
        self.assertEqual(d.catalog.currentItem().data(Qt.ItemDataRole.UserRole),"paired")
        d.source.setCurrentIndex(0)
        self.assertEqual(d.catalog.count(),d.method.count())
        self.assertFalse(d.confirm.isChecked())
