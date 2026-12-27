import tempfile
import unittest

from studio import QApplication, Qt, Studio
from preview import summarize


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_error(self):
        rows = [["a", str(i)] for i in range(1, 5)]
        self.assertAlmostEqual(summarize(rows, "SD")[0][-1], (5/3)**0.5)
        self.assertAlmostEqual(summarize(rows, "SEM")[0][-1], (5/3)**0.5/2)
        self.assertEqual(summarize(rows + [["",""]],"SD"), summarize(rows,"SD"))
        for bad in (rows[:1], rows+[["a","nan"]], [["",""]], rows+[["","4"]], rows+[["a",""]]):
            with self.assertRaises(ValueError):
                summarize(bad, "SD")

    def test_session(self):
        with tempfile.TemporaryDirectory() as tmp:
            w = Studio(tmp)
            w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            w.show()
            self.app.processEvents()
            a = w.active
            self.assertTrue(a.plot.isVisible())
            for action in w.visibility:
                action.trigger()
                action.trigger()
            switch = lambda n: w.workspace.setCurrentItem(w.workspace.topLevelItem(n).child(0))
            w.objects.setCurrentItem(w.nav[0])
            self.assertEqual(a.tabs.currentIndex(), 0)
            a.table.item(0, 1).setText("")
            self.assertTrue(a.plot.problem)
            self.assertFalse(a.plot.groups)
            toggle = w.menu.actions()[0]
            toggle.trigger()
            self.assertEqual(a.side.currentIndex(), 2)
            self.assertIn("空单元格    1", a.extra["table-info"][1].text())
            a.table.item(0, 1).setText("14")
            self.assertEqual(a.plot.groups[0][2], 12.5)
            a.error.setCurrentText("SEM")
            self.assertIn("SEM", a.results.toPlainText())
            w.show_ai()
            a.draft.setPlainText("Project A")
            for _ in range(5):
                switch(1)
                self.app.processEvents()
                self.assertTrue(w.active.plot.isVisible())
                self.assertFalse(w.active.draft.toPlainText())
                self.assertEqual(w.active.error.currentText(), "SD")
                self.assertIn("课题 B", w.active.extra["table-info"][1].text())
                switch(0)
                self.assertEqual(w.active.draft.toPlainText(), "Project A")
                self.assertTrue(a.table.isVisible())
            self.assertTrue(Studio(tmp).commands["table-info"].isVisible())
            toggle.trigger()
            self.assertFalse(w.commands["table-info"].isVisible())
            self.assertTrue(all(d.side.count() == 2 for d in w.projects.values()))
            a.dirty = False
            w.close()
