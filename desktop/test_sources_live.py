import os
import time
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from studio import Studio,QApplication
from sources_live import SourceDialog
from external_reader import read_stable
from openpyxl import Workbook


class LinkedFiles(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.windows=[]
        self.folder=self.root/"project"
        self.folder.mkdir()
        self.csv=self.root/"measurements.csv"
        self.replace(2)
        self.host=self.open_window(True)
        self.doc=self.host.active
        self.doc.live.check()
        self.links=self.doc.sources
        self.uid=self.doc.book.lineage(self.doc.current)[0]

    def replace(self,n):
        tmp=self.csv.with_suffix(".tmp")
        tmp.write_text(f"Group,Value\nA,1\nA,{n}\nB,4\nB,5\n",encoding="utf8")
        # Windows cannot replace a destination held open by the initial link scan.
        # Let that read finish before simulating the next external save.
        if os.name=="nt" and hasattr(self,"links") and self.uid in self.links.jobs:
            self.links.jobs[self.uid].result(timeout=5)
        # Windows can retain a short sharing lock even after the read completes.
        # Retry only the simulated writer, without pumping Qt or skipping checks.
        deadline = time.monotonic()+1
        while True:
            try:
                os.replace(tmp,self.csv)
                break
            except PermissionError as exc:
                if getattr(exc,"winerror",None) not in (5,32) or time.monotonic()>=deadline:
                    raise
                time.sleep(.025)

    def open_window(self,new=False):
        host=Studio(self.root/"local")
        self.windows.append(host)
        host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        if new:
            host.new_path(self.folder,host.active.data())
        else:
            host.open_path(self.folder)
        return host

    def tearDown(self):
        for w in self.windows:
            for d in w.projects.values():
                d.dirty=False
                d.timer.stop()
            w.close()
            w.deleteLater()
        self.app.processEvents()

    def link(self,auto=True):
        dlg=SourceDialog(self.links,self.uid)
        dlg.set_path(str(self.csv),{})
        self.assertTrue(dlg.apply_button.isEnabled(),dlg.info.text())
        dlg.auto.setChecked(auto)
        dlg.confirm()
        self.assertTrue(dlg.result())
        self.save_project()

    def save_project(self):
        # A modal warning in a hidden test window would block the entire suite.
        with patch("studio.QMessageBox.warning") as warning:
            self.host.save()
        if warning.called:
            self.fail(str(warning.call_args.args[2]))

    def wait_for(self,condition):
        for _ in range(120):
            QTest.qWait(50)
            if condition():
                return
        self.fail(f"no update: {self.links.pending}")

    def test_atomic_update_undo_and_conflict(self):
        self.link()
        self.assertEqual(self.doc.plot.groups[0][2],1.5)
        self.replace(7)
        self.wait_for(lambda:self.doc.plot.groups[0][2]==4)
        self.assertTrue(self.doc.dirty)
        self.doc.table.step()
        self.assertEqual(self.doc.plot.groups[0][2],1.5)
        self.save_project()
        self.replace(10)
        self.wait_for(lambda:self.uid in self.links.pending)
        self.assertEqual(self.doc.plot.groups[0][2],1.5)
        self.assertIn("本地",self.links.pending[self.uid])
        self.assertNotIn(str(self.csv),str(self.doc.data()))

    def test_preview_stale_and_unlink(self):
        self.link(False)
        self.replace(6)
        self.wait_for(lambda:self.uid in self.links.pending)
        self.assertEqual(self.doc.plot.groups[0][2],1.5)
        dlg=SourceDialog(self.links,self.uid)
        self.assertEqual(dlg.count,1)
        self.replace(8)
        with patch("sources_live.QMessageBox.warning") as warn:
            dlg.confirm()
            warn.assert_called_once()
        self.assertEqual(self.doc.plot.groups[0][2],1.5)
        dlg.preview()
        dlg.confirm()
        self.assertEqual(self.doc.plot.groups[0][2],4.5)
        self.save_project()
        other=self.open_window()
        self.assertIn(self.uid,other.active.sources.links)
        other.active.sources.forget(self.uid)
        self.assertNotIn(self.uid,self.open_window().active.sources.links)

    def test_xlsx_formula_sheet_and_reconnect(self):
        path=self.root/"book.xlsx"
        def create(value):
            book=Workbook()
            ws=book.create_sheet("观测")
            for row in (["Group","Value"],["A",1],["A",value],["B",2],["B",4]):
                ws.append(row)
            book.save(path)
            book.close()
        create(5)
        dlg=SourceDialog(self.links,self.uid)
        dlg.set_path(str(path),{})
        dlg.sheet.setCurrentText("观测")
        dlg.preview()
        dlg.auto.setChecked(True)
        dlg.confirm()
        self.save_project()
        self.assertEqual(self.doc.plot.groups[0][2],3)
        create("=1+4")
        self.wait_for(lambda:self.uid in self.links.pending)
        self.assertEqual(self.doc.plot.groups[0][2],3)
        create(11)
        self.wait_for(lambda:self.doc.plot.groups[0][2]==6)

    def test_shape_and_missing(self):
        self.link()
        cfg=self.links.links[self.uid]
        self.csv.write_text("Group,Value\nA,2\nA,3\n",encoding="utf8")
        self.links.evaluate(self.uid,cfg,*read_stable(cfg))
        self.assertIn("行列数",self.links.pending[self.uid])
        self.csv.unlink()
        self.links.scan()
        self.assertEqual(len(self.doc.table.state[1]),4)
        self.assertIn("不可用",self.links.pending[self.uid])
