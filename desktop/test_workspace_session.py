import unittest
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtWidgets import QApplication
from studio import Studio
from workspace_session import capture,KEY
from projects import write_project
from centers import Settings


class SessionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_reopen(self):
        with TemporaryDirectory() as tmp,patch("analyze.Report.start",side_effect=AssertionError("analysis")):
            w = Studio(tmp)
            folder = Path(tmp).resolve()
            first,second = folder/"first",folder/"second"
            with patch("pages.QInputDialog.getText",return_value=("Figure 1",True)):
                w.active.manage("layout")
            data = w.active.data()
            w.active.dirty = False
            for path in (first,second):
                write_project(path,data,None)
                w.open_path(path)
            doc = w.projects[first]
            w.workspace.setCurrentItem(doc.node)
            tabs = doc.tabs
            page = next(p for k,p in doc.pages.items() if doc.book.items[k]["kind"]=="layout")
            graph = next(p for k,p in doc.pages.items() if doc.book.items[k]["kind"]=="graph")
            tabs.setCurrentWidget(graph)
            tabs.setCurrentWidget(page)
            tabs.tabBar().moveTab(tabs.indexOf(page),0)
            tabs.dismiss(1)
            page.viewport_state.zoom,page.viewport_state.offset = 2.,(15,-8)
            graph.viewport_state.zoom = 1.5
            saved = capture(doc)
            self.assertTrue(w.close())
            w = Studio(tmp)
            self.assertEqual(w.active.folder,first)
            self.assertIn(second,w.projects)
            self.assertEqual(capture(w.active),saved)
            self.assertFalse(w.active.dirty)
            saved = json.loads(w.options.value(KEY))
            self.assertTrue(w.close())
            saved["projects"][0]["identity"]="changed"
            saved["projects"].append(dict(path=str(folder/"missing")))
            w.options.setValue(KEY,json.dumps(saved))
            w.options.sync()
            w = Studio(tmp)
            self.assertNotIn(first,w.projects)
            self.assertEqual(w.active.folder,second)
            settings = Settings(w)
            settings.session.setChecked(False)
            settings.accept()
            self.assertTrue(w.close())
            w = Studio(tmp)
            self.assertNotIn(second,w.projects)
            self.assertFalse(w.options.contains(KEY))
            self.assertTrue(w.close())
