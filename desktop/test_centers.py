import json
import tempfile
import unittest
from unittest.mock import patch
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

    def test_task_browser(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for mid in ("plot", "stats", "legacy"):
                (root/mid).mkdir()
                (root/mid/"mod.json").write_text(json.dumps({"id":mid}))
            catalog = {"tasks":[{"name":"Figures","tools":{"plot":"scatter"}},
                                {"name":"Models","tools":{"stats":"anova"}}],
                       "recommendations":[{"repo":"demo/demo","env":"R","summary":"test"}]}
            (root/"_catalog.json").write_text(json.dumps(catalog))
            host = Studio(root)
            dialog = ModCenter(host, root, root/"missing")
            self.assertEqual([row[0] for row in dialog.filtered], ["plot"])
            dialog.search.setText("ANOVA")
            self.assertEqual(dialog.filtered[0][0], "stats")
            dialog.search.clear()
            dialog.task.setCurrentText("全部 Mod")
            self.assertEqual(len(dialog.filtered), 3)
            dialog.task.setCurrentText("项目推荐")
            self.assertIn("github.com/demo/demo", dialog.detail.text())
            self.assertFalse(dialog.local.isEnabled() or dialog.folder.isEnabled())
            with patch("centers.QDesktopServices.openUrl") as launch:
                dialog.github.click()
                self.assertEqual(launch.call_args.args[0].toString(),"https://github.com/demo/demo")
            host.close()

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
