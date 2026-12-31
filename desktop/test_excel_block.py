import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QMessageBox
from grid import Grid,PastePreview
from excel_block import expand
from linked_status import recompute
from studio import Studio


class Clipboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_merged(self):
        grid = Grid(dict(layout="Grouped",headers=["Time","A","B"],rows=[["","",""]]))
        p = PastePreview(grid,"Time\tVehicle\t\tDrug\t\r\n\tR1\tR2\tR1\tR2\r\n01\t1\t2\t3\t4\r\n")
        self.assertTrue(p.multi.isChecked())
        self.assertTrue(p.ok.isEnabled())
        self.assertEqual(p.candidate,(["Time","Vehicle","Drug"],[["01","1","3"],["01","2","4"]]))
        self.assertFalse(grid.past)

    def test_unequal(self):
        rows = [["A","A","B"],["R1","R2","R1"],["1","2","3"]]
        self.assertEqual(expand("Column",rows,"")[1],[["1","3"],["2",""]])
        rows[1][1] = "R3"
        with self.assertRaises(ValueError):
            expand("Column",rows,"")

    def test_auto(self):
        grid = Grid(dict(layout="Column",headers=["A","B"],rows=[["1","2"]]))
        p = PastePreview(grid,"Vehicle;Dose\n1;2\n3;4")
        self.assertEqual(p.separator.currentIndex(),2)
        self.assertTrue(p.replace.isChecked())
        self.assertEqual(p.candidate[0],["Vehicle","Dose"])
        self.assertFalse(PastePreview(grid,"001\t2\n3\t4").replace.isChecked())
        self.assertFalse(PastePreview(grid,"A\tB\tC\n1\t2").ok.isEnabled())

    def test_state(self):
        with TemporaryDirectory() as tmp:
            w = Studio(tmp)
            d = w.active
            try:
                grid = d.table
                d.tabs.setCurrentWidget(grid)
                uid = d.book.analysis(d.current,"compare",dict(method="welch",annotation="letters",unit="sample",interval="SD"))
                d.make_page(uid)
                d.update_branch(uid)
                self.assertIn("待处理 1",d.linked_status.text())
                d.linked_status.populate()
                with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes),patch.object(d.pages[uid],"start") as start:
                    recompute(d,uid)
                    start.assert_called_once()
                grid.item(0,1).setText("bad")
                self.assertIn("待处理 2",d.linked_status.text())
                grid.step()
                self.assertIn("待处理 1",d.linked_status.text())
            finally:
                d.dirty = False
                w.close()
