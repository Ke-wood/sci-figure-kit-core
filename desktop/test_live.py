import tempfile
import unittest
from pathlib import Path

import projects
from PySide6.QtTest import QTest
from studio import QApplication, Studio


class LiveReloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = temp.name
        self.folder = Path(self.root) / "project"
        self.folder.mkdir()
        self.windows = []

    def tearDown(self):
        for window in self.windows:
            for doc in window.projects.values():
                doc.timer.stop()
                doc.dirty = False
            window.close()
            window.deleteLater()
        self.app.processEvents()

    def open_project(self):
        window = Studio(self.root)
        self.windows.append(window)
        window.new_path(self.folder, window.active.data())
        return window, window.active

    @staticmethod
    def write_external_draft(folder, draft):
        data, revision = projects.read_project(folder)
        data["draft"] = draft
        projects.write_project(folder, data, revision)

    def test_clean_project_refreshes_on_external_change(self):
        _, doc = self.open_project()
        self.assertFalse(doc.dirty)
        self.assertEqual(doc.live.conflict, "")

        self.write_external_draft(self.folder, "外部草稿")
        doc.live.check()
        self.assertEqual(doc.live.conflict, "")
        self.assertEqual(doc.draft.toPlainText(), "外部草稿")
        self.assertEqual(doc.data()["draft"], "外部草稿")
        self.assertFalse(doc.dirty)

    def test_two_atomic_replacements(self):
        w,doc = self.open_project()
        doc.tabs.setCurrentIndex(0)
        doc.table.setCurrentCell(3,1)
        doc.live.check()
        for name in ("first","second"):
            self.write_external_draft(self.folder,name)
            for _ in range(80):
                QTest.qWait(50)
                if doc.draft.toPlainText()==name:
                    break
            self.assertEqual(doc.draft.toPlainText(),name)
            self.assertEqual(doc.tabs.currentIndex(),0)
            self.assertEqual(doc.table.currentRow(),3)
            self.assertEqual(w.objects.currentItem().text(0),"Data 1")

    def test_edit_conflict_keeps_local_changes_and_stops_timer(self):
        window = Studio(self.root)
        self.windows.append(window)
        window.options.setValue("autosave", True)
        window.new_path(self.folder, window.active.data())
        doc = window.active
        doc.draft.setPlainText("本地草稿")
        self.assertTrue(doc.dirty)
        self.assertTrue(doc.timer.isActive())

        self.write_external_draft(self.folder, "外部草稿")
        doc.live.check()

        self.assertTrue(doc.live.conflict)
        self.assertEqual(doc.draft.toPlainText(), "本地草稿")
        self.assertTrue(doc.dirty)
        self.assertFalse(doc.timer.isActive())
        self.assertEqual(projects.read_project(self.folder)[0]["draft"], "外部草稿")

        doc.live.reload()
        self.assertEqual(doc.live.conflict, "")
        self.assertEqual(doc.draft.toPlainText(), "外部草稿")
        self.assertFalse(doc.dirty)

    def test_damaged_json_preserves_open_document(self):
        window, doc = self.open_project()
        doc.draft.setPlainText("保留现场")
        window.save()
        before = doc.data()
        self.assertFalse(doc.dirty)

        (self.folder / projects.NAME).write_text("{broken", encoding="utf-8")
        doc.live.check()

        self.assertTrue(doc.live.conflict)
        self.assertEqual(doc.data(), before)
        self.assertEqual(doc.draft.toPlainText(), "保留现场")
        self.assertFalse(doc.dirty)
