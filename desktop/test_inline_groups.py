import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QTableWidgetSelectionRange
from grid import Grid
from inline_groups import batch


class InlineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.grid = g = Grid(dict(layout="Grouped",headers=["Time","Vehicle","Drug"],
            rows=[[str(i),str(i+k),str(i+10+k)] for k in range(3) for i in range(30)]))
        g.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        g.resize(430,300)
        g.show()
        g.toggle_inline()
        self.app.processEvents()
        self.v = g.surface()
        self.addCleanup(g.close)

    def test_frozen(self):
        t = self.v
        head = t.horizontalHeader()
        old = head.geometry()
        t.scrollToBottom()
        t.horizontalScrollBar().setValue(45)
        self.app.processEvents()
        self.assertEqual(head.geometry(),old)
        t.horizontalScrollBar().setValue(0)
        x = t.columnWidth(0)
        p = QPoint(x-1,head.height()-10)
        QTest.mousePress(head.viewport(),Qt.MouseButton.LeftButton,pos=p)
        QTest.mouseMove(head.viewport(),p+QPoint(30,0))
        QTest.mouseRelease(head.viewport(),Qt.MouseButton.LeftButton,pos=p+QPoint(30,0))
        self.assertGreater(t.columnWidth(0),x)
        QTest.mouseClick(head.viewport(),Qt.MouseButton.LeftButton,pos=QPoint(10,10))
        self.assertEqual(t.selectedRanges()[0].columnCount(),3)
        t.add_repeat()
        self.assertGreater(t.columnWidth(0),x)

    def test_rectangle(self):
        g,t = self.grid,self.v
        original = g.state
        t.write(0,2,[["-1","-2"],["-3","-4"]])
        self.assertEqual(g.state[1][60][1],"-1")
        self.assertEqual(g.state[1][1][2],"-4")
        g.step()
        self.assertEqual(g.state,original)
        t.clearSelection()
        t.setRangeSelected(QTableWidgetSelectionRange(1,2,2,3),True)
        with patch("inline_groups.QInputDialog.getText",return_value=("001",True)):
            batch(t,"value")
        self.assertEqual(g.state[1][61][1],"001")
        self.assertEqual(g.state[1][2][2],"001")
        g.step()
        self.assertEqual(g.state,original)

    def test_single(self):
        t = self.v
        t.item(0,3).setText("42")
        self.assertEqual(self.grid.state[1][0][2],"42")
        t.add_repeat()
        t.write(0,7,[["12"]])
        self.assertEqual(self.grid.state[1][-1],["0","","12"])
        t.set_level(0,"Base")
        self.assertEqual(self.grid.state[1][60][0],"Base")
        self.grid.toggle_inline()
        self.assertEqual(self.grid.item(0,2).text(),"42")

    def test_column(self):
        g = Grid(dict(layout="Column",headers=["A","B"],rows=[["",""]]*12))
        g.toggle_inline()
        g.inline.write(0,0,[["1","2","3","4","5","6"]])
        self.assertEqual(g.state[1][:3],[["1","4"],["2","5"],["3","6"]])
        g.step()
        self.assertFalse(any(map(any,g.state[1])))
