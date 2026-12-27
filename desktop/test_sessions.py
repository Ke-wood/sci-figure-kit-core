import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio import Studio, QApplication, read_project, QInputDialog, QMessageBox


class Sessions(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.a = self.root/"A"/"same"
        self.b = self.root/"B"/"same"
        for folder in (self.a,self.b):
            folder.mkdir(parents=True)
        self.win = Studio(self.root)

    def test_conflict_and_history(self):
        w = self.win
        w.new_path(self.a, w.active.data())
        other = Studio(self.root)
        other.open_path(self.a)
        original = w.active.data()
        w.active.draft.setPlainText("first")
        w.save()
        other.active.draft.setPlainText("second")
        with patch.object(QMessageBox, "warning") as warn:
            other.save()
            warn.assert_called_once()
        self.assertTrue(other.active.dirty)
        self.assertEqual(other.active.draft.toPlainText(), "second")
        self.assertEqual(read_project(self.a)[0]["draft"],"first")
        with patch.object(QInputDialog, "getItem", side_effect=lambda *x:(x[3][0],True)):
            w.restore()
        self.assertTrue(w.active.dirty)
        self.assertEqual(w.active.data(),original)
        self.assertFalse(w.active.timer.isActive())
        w.save()
        self.assertEqual(read_project(self.a)[0],original)

    def test_switched_autosave(self):
        w = self.win
        w.options.setValue("autosave",True)
        with patch.object(w, "choose", return_value=self.a):
            w.create()
        first = w.active
        first.table.item(0,0).setText("A")
        self.assertTrue(first.plot.problem)
        first.table.item(0,1).setText("1")
        first.table.item(1,0).setText("A")
        first.table.item(1,1).setText("2")
        self.assertEqual(first.plot.groups[0][2],1.5)
        self.assertTrue(first.timer.isActive())
        w.new_path(self.b,first.data())
        second = w.active
        second.draft.setPlainText("B")
        first.timer.timeout.emit()
        self.assertTrue(second.dirty)
        self.assertEqual(read_project(self.a)[0],first.data())
        self.assertEqual(read_project(self.b)[0]["draft"],"")
        w.save()
        fresh = Studio(self.root)
        with patch.object(fresh,"choose",return_value=self.b.parent):
            fresh.open_workspace()
        self.assertEqual(fresh.active.data(),second.data())
        fresh.open_path(self.a)
        self.assertEqual(fresh.active.data(),first.data())
