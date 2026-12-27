import json
import tempfile
import unittest
from pathlib import Path

from studio import QApplication, Studio, QCheckBox, Settings, PluginCenter, ModCenter


class Centers(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_independent_controls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            d = root/"table-info"
            d.mkdir()
            (d/"mod.json").write_text('{"id":"table-info"}')
            state = root/"_state.json"
            original = json.dumps({"mods":{"table-info":{"phase":{"activated":True}}}})
            state.write_text(original)
            host = Studio(root)
            plugin = PluginCenter(host)
            check = plugin.findChild(QCheckBox)
            check.click()
            self.assertTrue(host.commands["table-info"].isVisible())
            mod = ModCenter(host, root, state)
            mod.search.setText("missing")
            self.assertFalse(mod.local.isEnabled())
            mod.search.clear()
            mod.local.click()
            self.assertEqual(host.active.references.count(), 1)
            self.assertTrue(check.isChecked())
            check.click()
            self.assertFalse(mod.local.isChecked())
            mod.local.click()
            host.active.insert_mod(1)
            self.assertEqual(host.active.draft.toPlainText(), "@mod/table-info ")
            self.assertFalse(host.commands["table-info"].isVisible())
            self.assertEqual(state.read_text(), original)

    def test_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            host = Studio(tmp)
            dialog = Settings(host)
            dialog.font_size.setCurrentText("12")
            dialog.error.setCurrentText("SEM")
            dialog.visibility[0].setChecked(False)
            dialog.cli.setCurrentText("claude")
            dialog.accept()
            self.assertEqual(host.active.error.currentText(),"SD")
            reopened = Studio(tmp)
            self.assertEqual(reopened.active.error.currentText(),"SEM")
            self.assertIn("12pt", reopened.styleSheet())
            self.assertFalse(reopened.visibility[0].isChecked())
            self.assertEqual(reopened.active.backend.currentIndex(), 1)
