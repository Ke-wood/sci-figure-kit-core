import unittest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt
from result_preview import descriptive_tables,Results
from linked import summarize


class Preview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_error(self):
        rows = [["a","1"],["a","3"],["a","2"]]
        for error in ("SD","SEM","IQR"):
            groups = summarize(rows,error)
            table = descriptive_tables(groups,error)["Summary"]
            self.assertEqual(table[1][:3],["a",3,2])
            if error=="IQR":
                self.assertEqual(table[0][2:],["Median","Q1","Q3"])
                self.assertEqual(table[1][3:],[1.5,2.5])
            else:
                self.assertEqual(table[0][-1],error)
                self.assertEqual(table[1][-1],groups[0][3])

    def test_readonly(self):
        rows = [["feature","value"]]+[[str(i),i] for i in range(30000)]
        panel = Results({"Features":rows,"Stats":[["n"],[30000]]},"Counts")
        model = panel.table.model()
        self.assertEqual(model.rowCount(),30000)
        self.assertIs(model.rows,rows)
        self.assertFalse(model.flags(model.index(0,0)) & Qt.ItemFlag.ItemIsEditable)
        panel.choice.setCurrentIndex(1)
        self.assertEqual(panel.table.model().rowCount(),1)
        panel.close()
