import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path

from hybrid import svg_layer,validate
from svg_model import parse,edit_svg,export_svg,svg_elements
from svg_ui import VectorEditor
from alignment import align,preferences
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt,QRectF,QPointF
from PySide6.QtTest import QTest
from centers import Settings
from studio import Studio

SAMPLE = b'<svg viewBox="0 0 100 100"><g id="bars"><rect id="A" x="10" y="20" width="15" height="30" fill="#006688"/><rect id="B" x="52" y="41" width="15" height="30"/></g><text id="note" x="2" y="90">Trial</text></svg>'


class SvgTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_safe(self):
        for xml in ['<!DOCTYPE svg [<!ENTITY bad "h">]><svg/>','<svg><script/></svg>',
                    '<svg><use href="file:///missing"/></svg>','<svg onload="test()"/>',
                    '<svg><image href="a.png"/></svg>','<svg><path fill="url(http://xyz)"/></svg>',
                    '<svg><g id="a"/><g id="a"/></svg>','<svg><use href="#a" id="a"/></svg>']:
            with self.assertRaises(ValueError):
                svg_layer(xml)

    def test_groups(self):
        original = svg_layer(SAMPLE)
        layer = edit_svg(original,["bars"],"ungroup")
        layer = edit_svg(layer,["A","B"],fill="#882244")
        layer = edit_svg(layer,["note"],text="Revised")
        layer = edit_svg(layer,["A","B"],"group")
        validate([layer])
        root = parse(export_svg(layer))
        self.assertEqual(root[0].tag,"g")
        self.assertEqual([x.get("fill") for x in root[0]],["#882244"]*2)
        self.assertIn("Revised",layer["svg"])
        self.assertNotIn("Revised",original["svg"])

    def test_guides(self):
        with TemporaryDirectory() as tmp:
            host = Studio(tmp)
            dlg = Settings(host)
            editor = VectorEditor(host,svg_layer(SAMPLE))
            self.assertEqual(preferences(editor.preview),(True,True))
            for guides in [True,False]:
                for snap in [True,False]:
                    dlg.guides.setChecked(guides)
                    dlg.snap.setChecked(snap)
                    dlg.accept()
                    self.assertEqual(preferences(editor.preview),(guides,snap))
                    args = editor.preview,QRectF(0,0,10,10),[],QRectF(0,0,100,100),QPointF(44,44)
                    d,lines = align(*args)
                    self.assertEqual(d.x(),45 if snap else 44)
                    self.assertEqual(lines[0],50 if guides else None)
                    self.assertEqual(align(*args,True),(QPointF(44,44),(None,None)))
            restored = Settings(host)
            self.assertFalse(restored.guides.isChecked())
            self.assertFalse(restored.snap.isChecked())
            host.active.dirty = False
            host.close()

    def test_editor(self):
        editor = VectorEditor(None,svg_layer(SAMPLE))
        editor.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        editor.show()
        self.app.processEvents()
        editor.items["note"].setSelected(True)
        editor.inputs["text"].setText("Updated")
        self.assertTrue(editor.apply_fields(),editor.info.text())
        self.assertIn("Updated",editor.layer["svg"])
        editor.action("undo")
        self.assertNotIn("Updated",editor.layer["svg"])
        editor.action("redo")
        preview = editor.preview
        area,ratio = preview.area()
        pt = (area.topLeft()+QPointF(17,33)*ratio).toPoint()
        QTest.mousePress(preview,Qt.MouseButton.LeftButton,pos=pt)
        QTest.mouseRelease(preview,Qt.MouseButton.LeftButton,pos=pt+QPointF(37,0).toPoint())
        self.assertIn("translate",editor.layer["svg"])
        editor.close()
