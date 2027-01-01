from tempfile import TemporaryDirectory
from unittest import TestCase
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QTabWidget,QApplication
from studio import Studio
from workspace_controls import Preferences,PRESETS,mapping


class WorkspaceControls(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.folder = tmp.name
        self.addCleanup(tmp.cleanup)
        self.host = self.open()

    def open(self):
        w = Studio(self.folder)
        w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        w.show()
        self.app.processEvents()
        self.addCleanup(w.close)
        return w

    def test_persist(self):
        w = self.host
        before = w.active.data()
        self.assertEqual(mapping(w,{}),w.defaults)
        ui = Preferences(w)
        ui.fill(PRESETS["作图与属性"])
        ui.names.setEditText("Figures")
        ui.store.setChecked(True)
        ui.edits["objects"].setKeySequence(QKeySequence("Ctrl+Alt+P"))
        ui.edits["focus"].setKeySequence(QKeySequence("F9"))
        ui.accept()
        self.assertTrue(ui.result(),ui.note.text())
        self.assertEqual(w.active.data(),before)
        self.assertEqual(w.targets["objects"].key().toString(),"Ctrl+Alt+P")
        self.assertFalse(any(s.key().toString()=="Ctrl+P" for s in w.nav_shortcuts))
        self.assertEqual(w.focus_action.shortcut().toString(),"F9")
        w.close()
        other = self.open()
        self.assertEqual(other.profiles["Figures"],PRESETS["作图与属性"])
        self.assertEqual(other.bindings,w.bindings)
        self.assertFalse(other.visibility[0].isChecked())
        self.assertTrue(other.compact)
        for doc in other.projects.values():
            self.assertEqual(doc.tabs.tabPosition(),QTabWidget.TabPosition.South)
        ui = Preferences(other)
        ui.reset()
        ui.accept()
        self.assertEqual(other.bindings,other.defaults)

    def test_reject(self):
        w = self.host
        ui = Preferences(w)
        ui.fill(PRESETS["宽画布"])
        for key in ("Ctrl+S","Ctrl+Z","F2","Ctrl+C"):
            ui.edits["objects"].setKeySequence(QKeySequence(key))
            ui.accept()
            self.assertFalse(ui.result())
            self.assertTrue(ui.note.text())
            self.assertTrue(w.visibility[0].isChecked())
            self.assertEqual(w.bindings,w.defaults)
