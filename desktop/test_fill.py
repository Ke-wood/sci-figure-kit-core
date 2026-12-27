import unittest
from PySide6.QtWidgets import QApplication, QTableWidgetSelectionRange
from grid import Grid


class Filling(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make_grid(self):
        return Grid(dict(
            layout="Column",
            headers=["A", "B", "C"],
            rows=[
                ["1", "2", "3"],
                ["4", "5", "6"],
                ["7", "8", "9"],
                ["10", "11", "12"],
            ],
        ))

    @staticmethod
    def cells(grid):
        return [
            [grid.item(row, column).text() for column in range(grid.columnCount())]
            for row in range(grid.rowCount())
        ]

    @staticmethod
    def select(grid, top, left, bottom, right):
        grid.clearSelection()
        grid.setRangeSelected(QTableWidgetSelectionRange(top, left, bottom, right), True)

    def test_fill_down(self):
        grid = self.make_grid()
        original = self.cells(grid)
        self.select(grid, 1, 0, 3, 1)

        grid.fill("down")

        expected = [
            ["1", "2", "3"],
            ["4", "5", "6"],
            ["4", "5", "9"],
            ["4", "5", "12"],
        ]
        self.assertEqual(self.cells(grid), expected)
        self.assertEqual(grid.state, (["A", "B", "C"], expected))
        grid.step()
        self.assertEqual(self.cells(grid), original)
        self.assertEqual(grid.state, (["A", "B", "C"], original))
        grid.step(True)
        self.assertEqual(self.cells(grid), expected)

    def test_fill_right(self):
        grid = self.make_grid()
        original = self.cells(grid)
        self.select(grid, 1, 1, 3, 2)

        grid.fill("right")

        expected = [
            ["1", "2", "3"],
            ["4", "5", "5"],
            ["7", "8", "8"],
            ["10", "11", "11"],
        ]
        self.assertEqual(self.cells(grid), expected)
        self.assertEqual(grid.state, (["A", "B", "C"], expected))
        grid.step()
        self.assertEqual(self.cells(grid), original)
        self.assertEqual(grid.state, (["A", "B", "C"], original))
        grid.step(True)
        self.assertEqual(self.cells(grid), expected)
