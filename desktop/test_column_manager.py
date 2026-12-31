import unittest
from unittest.mock import patch
from types import SimpleNamespace
from PySide6.QtWidgets import QApplication,QMenu,QMessageBox
from column_manager import Columns,describe
from grid import Grid
from relations import relatives,populate


class ColumnTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_stage(self):
        grid = Grid(dict(layout="Column",headers=["A","B"],rows=[["01","4"],["","6"]]))
        original = grid.state
        dialog = Columns(grid)
        dialog.tools[1].click()
        dialog.tools[2].click()
        dialog.list.item(0,0).setText("a")
        dialog.apply()
        self.assertIs(grid.state,original)
        dialog.list.item(0,0).setText("Dose")
        dialog.apply()
        self.assertEqual(grid.state,(["Dose","A","Group 1"],[["4","01",""],["6","",""]]))
        self.assertEqual(len(grid.past),1)
        grid.step()
        self.assertEqual(grid.state,original)
        grid.step(True)
        self.assertEqual(grid.state[0][0],"Dose")

    def test_fixed_and_cancel(self):
        grid = Grid(dict(layout="GroupedMatrix",headers=["ID","Group","A","B","C"],
                         rows=[["001","x","2","3","4"]]))
        dialog = Columns(grid)
        self.assertFalse(dialog.tools[1].isEnabled())
        dialog.list.setCurrentCell(2,0)
        self.assertFalse(dialog.tools[0].isEnabled())
        dialog.tools[3].click()
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.No) as ask:
            dialog.apply()
            ask.assert_called_once()
        dialog.reject()
        self.assertFalse(grid.past)
        self.assertEqual(grid.columnCount(),5)

    def test_changed_while_open(self):
        grid = Grid(dict(layout="Pairs",headers=["ID","Pre","Post"],rows=[["01","2","4"]]))
        dialog = Columns(grid)
        self.assertFalse(any(b.isEnabled() for b in dialog.tools))
        grid.resize_grid("append")
        dialog.apply()
        self.assertEqual(grid.rowCount(),2)
        self.assertIn("变化",dialog.status.text())

    def test_summary(self):
        self.assertEqual(describe("Column",["1"," ","3"]),("2","1","2 ± 1.4142"))
        self.assertEqual(describe("Column",["2"])[2],"2 ± —")
        self.assertEqual(describe("Column",["nan"])[2],"检查数值")
        self.assertEqual(describe("Matrix",["001","002"])[2],"—")

    def test_relations(self):
        items = dict(t={},meta={},a=dict(source="t",plan={"design":{"sheet":"meta"}}),
                     b=dict(source="t"),c=dict(source="t",plan={"joint":{"sources":["a","b"]}}),
                     g=dict(source="c"),other=dict(source="b"),
                     page=dict(panels=[{"graph":"g"},{"graph":"g"},{"graph":"other"}]))
        self.assertEqual(relatives(items,"meta")[1],["a","c","g","page"])
        self.assertEqual(relatives(items,"page")[0],["g","other","c","b","t","a","meta"])
        self.assertNotIn("other",relatives(items,"a")[1])

    def test_menu(self):
        opened = []
        doc = SimpleNamespace(current="t",book=SimpleNamespace(items={
            "t":dict(kind="table",name="x"),"a":dict(kind="analysis",source="t",name="A&B")}),
            pages={"a":"analysis"},tabs=SimpleNamespace(setCurrentWidget=opened.append))
        menu = QMenu()
        populate(menu,SimpleNamespace(active=doc),1)
        menu.actions()[-1].trigger()
        self.assertEqual(opened,["analysis"])
