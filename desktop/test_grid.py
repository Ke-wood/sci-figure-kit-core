import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt
from studio import QApplication, Studio
from grid import Grid, NewSheet, PastePreview, QTableWidgetSelectionRange
from projects import write_project,read_project
from linked import Book


class Editing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_wide(self):
        book = Book(dict(rows=[["A","1"]],points=True,error="SD",draft=""))
        t = book.sheet("wide","Column")
        grid = Grid(book.items[t])
        def update():
            cols,rows = grid.state
            book.change(t,headers=cols,rows=rows)
        grid.edited.connect(update)
        grid.paste_text("A\tB\n1\t3\n2\t4\n",True)
        a = book.create("analysis","test",t)
        self.assertEqual(book.result(a)[0][0][2],1.5)
        with self.assertRaises(ValueError):
            grid.paste_text("A\tA\n2\t3",True)
        self.assertEqual(grid.state[0],["A","B"])
        grid.paste_text("5\t6\n8\t9")
        self.assertEqual(book.result(a)[0][0][2],6.5)
        QTest.keyClick(grid,Qt.Key.Key_Z,Qt.KeyboardModifier.ControlModifier)
        self.assertEqual(book.result(a)[0][0][2],1.5)
        grid.step(True)
        grid.resize_grid("add")
        grid.resize_grid("append")
        self.assertEqual(grid.rowCount(),3)
        self.assertEqual(grid.columnCount(),3)
        with TemporaryDirectory() as tmp:
            write_project(Path(tmp),book.export(""),None)
            self.assertEqual(Book(read_project(tmp)[0]).items[t],book.items[t])

    def test_linked_grid(self):
        with TemporaryDirectory() as tmp:
            w = Studio(tmp)
            doc = w.active
            grid = doc.table
            doc.tabs.setCurrentWidget(grid)
            grid.paste_text("A\t4\nA\t6\nB\t9\nB\t11")
            self.assertEqual(doc.plot.groups[0][2],5)
            grid.step()
            self.assertEqual(doc.plot.groups[0][2],11.5)
            grid.selectAll()
            grid.selection(True)
            self.assertTrue(doc.plot.problem)
            grid.step()
            self.assertFalse(doc.plot.problem)
            dlg = NewSheet(doc.tabs,"Data 2")
            self.assertEqual(dlg.kind.currentText(),"Column")

    def test_preview(self):
        grid=Grid(dict(layout="Column",headers=["A","B"],rows=[["1","2"]]))
        before=grid.state
        preview=PastePreview(grid,'"A,1",B,C\n2,3,4\n5,6,7')
        preview.replace.setChecked(True)
        self.assertTrue(preview.ok.isEnabled())
        self.assertEqual(preview.candidate[0],["A,1","B","C"])
        preview.reject()
        self.assertEqual(grid.state,before)
        invalid=PastePreview(grid,"A,A\n1,2")
        invalid.replace.setChecked(True)
        self.assertFalse(invalid.ok.isEnabled())
        with self.assertRaises(ValueError):
            grid.paste_text("1\t2\n3")
        self.assertEqual(grid.state,before)

    def test_rectangle(self):
        grid=Grid(dict(layout="Column",headers=list("ABCD"),rows=[list("1234") for _ in range(4)]))
        before=grid.state
        for op,size in [("drop",(2,4)),("remove",(4,2)),("insert",(6,4)),("insert_col",(4,6))]:
            grid.clearSelection()
            grid.setRangeSelected(QTableWidgetSelectionRange(1,1,2,2),True)
            self.assertIn("Mean  2.5",grid.summary())
            grid.resize_grid(op)
            self.assertEqual((grid.rowCount(),grid.columnCount()),size)
            grid.step()
            self.assertEqual(grid.state,before)
        grid.setCurrentCell(3,1)
        QTest.keyClick(grid,Qt.Key.Key_Return)
        self.assertEqual((grid.currentRow(),grid.currentColumn()),(4,1))
        QTest.keyClick(grid,Qt.Key.Key_Return,Qt.KeyboardModifier.ShiftModifier)
        self.assertEqual(grid.currentRow(),3)
