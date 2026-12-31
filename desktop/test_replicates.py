import unittest
from PySide6.QtWidgets import QApplication
from grid import Grid
from replicates import Replicates
from sheet_formats import observations


class Repeats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_interleaved(self):
        grid = Grid(dict(layout="Grouped",headers=["Time","A","B"],
                         rows=[["0","01","2"],["1","3","4"],["0","5","6"]]))
        dlg = Replicates(grid)
        self.assertEqual(dlg.candidate(),grid.state)
        dlg.repeat()
        dlg.table.item(0,5).setText("Drug")
        dlg.table.item(2,6).setText("7")
        dlg.level()
        dlg.table.item(4,0).setText("2")
        dlg.table.setCurrentCell(4,1)
        dlg.table.paste([["8","","","","9"]])
        original = grid.state
        dlg.apply()
        self.assertEqual(grid.state[1],[["0","01","2"],["1","3","4"],["0","5","7"],["2","8","9"]])
        self.assertEqual(Replicates(grid).candidate(),grid.state)
        grid.step()
        self.assertEqual(grid.state,original)

    def test_pairs(self):
        grid = Grid(dict(layout="Column",headers=["A","B"],rows=[["1","2"],["",""],["5","6"]]))
        dlg = Replicates(grid)
        dlg.repeat()
        dlg.group()
        dlg.table.item(2,9).setText("3")
        dlg.table.item(2,11).setText("7")
        cols,rows = dlg.candidate()
        self.assertEqual(rows,[["1","2","3"],["","",""],["5","6","7"]])
        self.assertEqual(observations(dict(layout="Column",headers=cols,rows=rows),paired=True)[-1][-1],"3")
        dlg.reject()
        self.assertFalse(grid.past)

    def test_guard(self):
        grid = Grid(dict(layout="Grouped",headers=["Time","A","B"],rows=[["0","1","2"]]))
        dlg = Replicates(grid)
        dlg.level()
        dlg.table.item(3,0).setText("0")
        with self.assertRaises(ValueError):
            dlg.candidate()
        with self.assertRaises(ValueError):
            dlg.table.paste([["3"]*7])
        self.assertFalse(grid.past)

    def test_empty(self):
        grid = Grid(dict(layout="Column",headers=["A","B"],rows=[["",""]]*12))
        dlg = Replicates(grid)
        self.assertEqual(dlg.candidate(),grid.state)
        dlg.table.paste([["1","2","3","4","5","6"]])
        dlg.apply()
        self.assertEqual(grid.state[1][:3],[["1","4"],["2","5"],["3","6"]])
