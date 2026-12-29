import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from analyze import Analyze, Report
from methods import prepare_input
from projects import read_project
from studio import Studio, QApplication, QMessageBox
from test_pages import action
from grid import NewSheet


class GroupedMatrix(unittest.TestCase):
    def test_metadata(self):
        plan = dict(method="pca",unit="sample",annotation="none",interval="95% CI")
        table = dict(layout="GroupedMatrix",headers=["ID","Group","X","Y"],
                     rows=[[str(i),"01",str(i),str(i*i)] for i in range(4)])
        self.assertEqual(prepare_input(table,plan)["rows"][0][1],"01")
        with self.assertRaises(ValueError):
            prepare_input(table,dict(plan,method="pearson"))
        for j,value in [(1,""),(0,"1"),(2,"NA")]:
            with self.assertRaises(ValueError):
                prepare_input(dict(table,rows=[table["rows"][0][:j]+[value]+table["rows"][0][j+1:],
                                               *table["rows"][1:]]),plan)

    def test_ordered_groups(self):
        from matrix_tables import tables
        result = tables(dict(method="cluster",ids=["S1","S2"],sample_groups=["B","A"],
                             variables=["x","y"],col_order=[1,0],row_order=[1,0],
                             z=[[1,2],[3,4]],col_linkage=[],support=[]))
        self.assertEqual(result["Row order"][1],[1,"S2","A"])
        self.assertEqual(result["Ordered Z"][1],["S2","A",4,3])


class Workflow(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.w = Studio(tmp.name)
        self.doc = self.w.active

    def test_choices(self):
        d = Analyze(self.doc)
        self.assertEqual([d.method.itemData(i) for i in range(d.method.count())],
                         ["describe","welch","oneway","welch_anova","kruskal","games","tukey"])
        d.method.setCurrentIndex(1)
        with patch.object(QMessageBox,"warning") as warn:
            d.accept()
            warn.assert_called_once()
        self.assertFalse(d.result())

    def test_template_first_and_reopen(self):
        for kind,methods in [("Column",["describe","welch","oneway","paired","welch_anova","kruskal","wilcoxon","friedman",
                                        "games","tukey","pair_py","pair_r","rm","mixed"]),
                             ("Pairs",["pair_py","pair_r"]),("Intervals",["intervals"]),
                             ("Grouped",["describe","factorial","two_post"]),
                             ("Counts",["deseq2","limma","edger"]),("LogExpression",["limma_log"]),
                             ("GroupedMatrix",["cluster","pca"]),
                             ("Matrix",["describe","partial","ols","logistic","km","cox","roc","pearson","spearman","cluster","pca"]),
                             ("ThreeWay",["three"]),("Volcano",["volcano"]),
                             ("Forest",["forest"]),("Enrichment",["enrich"]),
                             ("XY",["fit","dose"])]:
            dest = self.folder/kind
            dest.mkdir()
            def choose(dlg):
                dlg.kind.setCurrentText(kind)
                return 1
            with patch.object(self.w,"choose",return_value=dest),patch.object(NewSheet,"exec",choose):
                self.w.create_with_layout()
            self.assertEqual(self.w.active.table.kind,kind)
            self.assertEqual(len(self.w.active.pages),1)
            dialog = Analyze(self.w.active)
            self.assertEqual([dialog.method.itemData(i) for i in range(dialog.method.count())],methods)
            other = Studio(self.folder)
            other.open_path(dest)
            self.assertEqual(other.active.table.state,self.w.active.table.state)
            self.assertFalse(other.active.dirty)

    def test_invalidation(self):
        doc = self.doc
        table = doc.book.lineage(doc.current)[0]
        plan = dict(method="welch",annotation="letters",unit="sample",interval="SD")
        uid = doc.book.analysis(table,"compare",plan)
        doc.make_page(uid)
        doc.update_branch(uid)
        report = doc.pages[uid]
        self.assertIsInstance(report,Report)
        doc.tabs.setCurrentWidget(report)
        gid = action(doc,"graph","pairwise","compare")
        version = report.token
        report.message.setText("prior")
        doc.table.item(0,1).setText("bad")
        self.assertNotEqual(report.token,version)
        self.assertNotEqual(doc.pages[gid].problem,"prior")
        with self.assertRaises(ValueError):
            prepare_input(doc.book.items[table],plan)
        dest = self.folder/"analysis"
        dest.mkdir()
        self.w.new_path(dest,doc.data())
        self.assertEqual(read_project(dest)[0],doc.data())
        self.assertFalse(self.w.active.running())
        self.assertIsNone(self.w.active.pages[uid].tmp)

    def test_reject_wrong_source(self):
        book = self.doc.book
        col = book.sheet("paired","Column")
        plan = dict(method="paired",annotation="none",unit="sample",interval="95% CI")
        uid = book.analysis(col,"comparison",plan)
        with self.assertRaises(ValueError):
            book.change(uid,source=next(iter(book.items)))
        self.assertEqual(book.items[uid]["source"],col)
        with self.assertRaises(ValueError):
            book.analysis(col,"bad",dict(plan,executable="python"))
