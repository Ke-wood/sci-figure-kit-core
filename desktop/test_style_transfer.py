import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from studio import Studio
from graph_style import defaults
from style_transfer import portable,transfer


class Transfer(unittest.TestCase):
    def test_matching(self):
        source = dict(defaults({}),title="Source",view="box",theme="mono",
                      fine=dict(colors={"A":"#123456","Z":"#ffffff"},line="dashed",
                                axes={"y":{"max":3}},posthoc=True,moves={"title":[.1,.2]},
                                symbols={"A":{"alpha":77},"Z":{"width":4}}))
        target = dict(defaults({}),title="Target",view="dot",
                      fine=dict(axes={"y":{"min":-3}},moves={"title":[0,.2]}))
        copy = portable(source)
        self.assertEqual(set(copy["fine"]),{"colors","symbols","line"})
        result = transfer(copy,target,{"A","B"})
        self.assertEqual(result["title"],"Target")
        self.assertEqual(result["view"],"dot")
        self.assertEqual(result["fine"]["moves"],target["fine"]["moves"])
        self.assertEqual(result["fine"]["axes"],target["fine"]["axes"])
        self.assertEqual(set(result["fine"]["colors"]),{"A"})
        self.assertEqual(set(result["fine"]["symbols"]),{"A"})
        result["fine"]["symbols"]["A"]["alpha"] = 20
        self.assertEqual(source["fine"]["symbols"]["A"]["alpha"],77)

    def test_workspaces(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp:
            w = Studio(tmp)
            w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            w.show()
            app.processEvents()
            source = w.active
            panel = source.graph_panel
            panel.title.setText("Source")
            panel.theme.setCurrentIndex(2)
            panel.styles.copy_button.click()
            with patch("style_transfer.QInputDialog.getText",return_value=("Paper",True)):
                panel.styles.manage("save")
            w.workspace.setCurrentItem(w.workspace.topLevelItem(1).child(0))
            doc = w.active
            self.assertIsNot(doc,source)
            dst = doc.graph_panel
            dst.title.setText("Target")
            dst.styles.paste_button.click()
            self.assertEqual(dst.theme.currentData(),"mono")
            self.assertEqual(dst.title.text(),"Target")
            dst.undo.click()
            self.assertEqual(dst.theme.currentData(),"color")
            dst.redo.click()
            self.assertEqual(dst.theme.currentData(),"mono")
            other = Studio(tmp)
            bar = other.active.graph_panel.styles
            bar.populate()
            next(a for a in bar.menu.actions() if a.text()=="Paper").trigger()
            self.assertEqual(other.active.graph_panel.theme.currentData(),"mono")
            self.assertFalse(other.active.graph_panel.title.text())
            source.dirty = doc.dirty = other.active.dirty = False
            other.close()
            w.close()
