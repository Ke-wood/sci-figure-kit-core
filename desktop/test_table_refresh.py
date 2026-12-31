import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from PySide6.QtWidgets import QApplication,QTableWidgetSelectionRange
from studio import Studio
from clean_dialog import Cleanup
from grid import Grid


class Refresh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_clean(self):
        for inline in (False,True):
            grid = Grid(dict(layout="Column",headers=["A","B"],rows=[[" ０１ ","NA"],[" 2 ","1,3"]]))
            original = grid.state
            if inline:
                grid.toggle_inline()
            t = grid.surface()
            t.setRangeSelected(QTableWidgetSelectionRange(0,0,t.rowCount()-1,t.columnCount()-1),True)
            dlg = Cleanup(grid)
            dlg.widths.setChecked(True)
            dlg.decimal.setChecked(True)
            dlg.markers.setText("NA")
            self.assertEqual(dlg.changes.rowCount(),4)
            self.assertIs(grid.state,original)
            dlg.apply()
            self.assertEqual(grid.state[1],[["01",""],["2","1.3"]])
            grid.step()
            self.assertEqual(grid.state,original)

    def test_stale(self):
        grid = Grid(dict(layout="Column",headers=["A","B"],rows=[[" 1 ","2"]]))
        dlg = Cleanup(grid)
        grid.resize_grid("append")
        with self.assertRaises(ValueError):
            dlg.apply()
        self.assertEqual(grid.rowCount(),2)

    def test_policy(self):
        with TemporaryDirectory() as tmp:
            w = Studio(tmp)
            d = w.active
            try:
                grid = d.table
                d.tabs.setCurrentWidget(grid)
                uid = d.book.analysis(d.current,"Welch",dict(method="welch",annotation="letters",unit="sample",interval="SD"))
                d.make_page(uid)
                d.update_branch(uid)
                auto = d.automatic
                grid.item(0,1).setText("12")
                self.assertFalse(auto.queue)
                d.linked_status.set_delay(uid,1)
                with patch.object(d.pages[uid],"start") as start:
                    grid.item(0,1).setText("15")
                    grid.item(1,1).setText("18")
                    self.assertEqual(len(auto.queue),1)
                    self.assertEqual(auto.queue[uid][1],d.pages[uid].token)
                    auto.run()
                    start.assert_not_called()
                    with patch("auto_analysis.monotonic",return_value=1e15):
                        auto.run()
                        auto.run()
                    start.assert_called_once()
                    grid.item(1,1).setText("17")
                    d.linked_status.set_delay(uid,0)
                    self.assertFalse(auto.queue)
                    d.linked_status.set_delay(uid,1)
                    grid.item(0,0).setText("New Group")
                    self.assertNotIn(uid,auto.rules)
                    self.assertIn("手动",auto.notes[uid])
            finally:
                d.dirty = False
                w.close()
