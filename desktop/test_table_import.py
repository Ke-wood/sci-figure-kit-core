from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from openpyxl import Workbook
from PySide6.QtCore import Qt
from studio import Studio,QApplication
from table_import import ImportTable
from external_reader import read_stable


class FileImport(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"weights.xlsx"
        self.host = Studio(tmp.name)
        self.host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.host.show()
        self.addCleanup(self.finish)
        self.write(" ４,１７ ")

    def finish(self):
        self.host.active.dirty = False
        self.host.close()
        self.host.deleteLater()
        self.app.processEvents()

    def write(self,value):
        book = Workbook()
        book.active.append(["a","b"])
        book.active.append(["ctrl","=1+1"])
        sheet = book.create_sheet("Raw")
        sheet.append(["Group","Weight"])
        sheet.append(["ctrl",value])
        sheet.append(["trt1",5.54])
        book.save(self.path)
        book.close()

    def test_independent_copy(self):
        d = self.host.active
        old = d.data()
        raw = self.path.read_bytes()
        dialog = ImportTable(self.host,self.path)
        self.assertFalse(dialog.ok.isEnabled())
        dialog.sheet.setCurrentText("Raw")
        self.assertTrue(dialog.ok.isEnabled())
        self.assertIn("待清洗",dialog.note.text())
        with self.assertRaises(ValueError):
            read_stable(dict(path=self.path,sheet="Raw",kind="Long",first_header=True,
                             current_headers=None,delimiter=",",encoding="utf-8-sig"))
        dialog.target.setCurrentIndex(0)
        dialog.accept()
        self.assertEqual(d.table.state[1][0],["ctrl"," ４,１７ "])
        self.assertEqual(self.path.read_bytes(),raw)
        self.assertEqual(len(d.data()["objects"]),len(old["objects"])+1)

    def test_changed_file(self):
        dialog = ImportTable(self.host,self.path)
        dialog.sheet.setCurrentText("Raw")
        dialog.target.setCurrentIndex(0)
        self.write(5.1)
        dialog.accept()
        self.assertFalse(dialog.result())
        self.assertIn("已变化",dialog.note.text())
        dialog.reject()
        self.assertFalse(self.host.active.dirty)
