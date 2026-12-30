from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from studio import Studio, QApplication, QInputDialog, QMessageBox, Qt
from projects import write_project, NAME


def action(doc, op, name="", source=""):
    with patch.object(QInputDialog,"getText",return_value=(name,True)), \
            patch.object(QInputDialog,"getItem",return_value=(source,True)), \
            patch.object(QMessageBox,"warning",side_effect=AssertionError("unexpected warning")):
        doc.manage(op)
    return doc.current


def example(doc):
    t, g, a = doc.pages
    doc.tabs.setCurrentWidget(doc.pages[t])
    second = action(doc,"copy","Recovery")
    for i in range(12):
        v = doc.table.item(i,1)
        v.setText(f"{float(v.text())*0.7:.1f}")
    median = action(doc,"analysis","Median & IQR","Recovery")
    doc.error.setCurrentText("IQR")
    g2 = action(doc,"graph","Recovery plot","Median & IQR")
    doc.chart.setCurrentIndex(1)
    return t,g,a,second,median,g2


class PagesTests(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.w = Studio(self.root)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.show()
        self.app.processEvents()

    def test_point_and_text_gestures(self):
        # Exact cursor displacement is the free-drag contract, regardless of sidebar width.
        self.w.options.setValue("editing/snap",False)
        from PySide6.QtTest import QTest
        from PySide6.QtCore import QPoint
        doc = self.w.active
        plot,panel = doc.plot,doc.graph_panel
        self.app.processEvents()
        plot.grab()
        def center(kind):
            return plot.box(next(item for item in plot.hits if item[0]==kind)).center().toPoint()
        left = Qt.MouseButton.LeftButton
        QTest.mouseDClick(plot,left,pos=center("point"))
        symbols = panel.fine.symbols
        self.assertEqual(panel.fine.section.currentData(),4)
        self.assertEqual(symbols.scope.currentData(),"Control")
        symbols.shape.setCurrentIndex(symbols.shape.findData("triangle"))
        symbols.change("fill","#1432ac")
        plot.grab()
        start = center("text")
        QTest.mousePress(plot,left,pos=start)
        QTest.mouseRelease(plot,left,pos=start+QPoint(36,12))
        plot.grab()
        self.assertEqual(center("text"),start+QPoint(36,12))
        panel.undo.click()
        plot.grab()
        self.assertEqual(center("text"),start)

    def test_fine_descriptive_graph(self):
        doc = self.w.active
        panel = doc.graph_panel
        fine = panel.fine
        name = doc.plot.groups[0][0]
        before = doc.plot.grab().toImage()
        fine.set_value("colors",{name:"#ba1348"})
        fine.spins["cap"][0].setValue(0)
        fine.line.setCurrentIndex(2)
        fine.fields["min"].setText("0")
        fine.fields["max"].setText("20")
        fine.fields["step"].setText("5")
        fine.apply_axis()
        self.assertEqual(doc.plot.axis,(0,20,[0,5,10,15,20]))
        self.assertNotEqual(before,doc.plot.grab().toImage())
        panel.undo.click()
        self.assertIsNone(doc.plot.axis[2])
        self.assertEqual(fine.data["colors"][name],"#ba1348")
        doc.points.click()
        self.assertFalse(panel.redo.isEnabled())
        panel.undo.click()
        self.assertTrue(doc.points.isChecked())
        panel.reset()
        self.assertEqual(before,doc.plot.grab().toImage())

    def test_same_result_independent_appearance(self):
        doc = self.w.active
        first, source = doc.current, doc.analysis
        cached = doc.book.result(source)
        doc.variant.click()
        second = doc.current
        self.assertNotEqual(first,second)
        self.assertEqual(doc.analysis,source)
        panel = doc.graph_panel
        panel.title.setText("Validation")
        panel.theme.setCurrentIndex(2)
        panel.sizes["font"].setValue(120)
        doc.chart.setCurrentIndex(1)
        self.assertIs(cached,doc.book.result(source))
        self.assertNotIn("appearance",doc.book.items[first])
        saved = doc.data()
        doc.populate(saved)
        doc.tabs.setCurrentWidget(doc.pages[second])
        self.assertEqual(panel.title.text(),"Validation")
        self.assertEqual(panel.theme.currentData(),"mono")
        self.assertEqual(doc.plot.style,"bar")
        panel.reset()
        self.assertNotIn("appearance",doc.book.items[second])
        self.assertEqual(doc.pages[first].style,"dot")

    def test_reject_invalid_graph_preferences(self):
        from graph_style import defaults
        doc = self.w.active
        for fields in (dict(title="x\ny"), dict(font=500),dict(theme="unknown"),
                       dict(marker=True),dict(script="bad"),dict(view="unknown")):
            with self.assertRaises(ValueError):
                doc.book.change(doc.current,appearance=dict(defaults({}),**fields))
        self.assertNotIn("appearance",doc.book.items[doc.current])

    def test_branch_updates(self):
        doc = self.w.active
        t,g,a,t2,b,h = example(doc)
        self.assertEqual(self.w.objects.currentItem().text(0),"Recovery plot")
        self.assertIn("Median",doc.results.toPlainText())
        self.assertEqual(doc.pages[h].style,"bar")
        self.assertEqual(doc.pages[g].style,"dot")
        untouched = doc.book.result(b)
        self.w.objects.setCurrentItem(self.w.nav[1])
        third = action(doc,"copy","More")
        cached = doc.book.result(a)
        doc.points.setChecked(False)
        self.assertIs(cached,doc.book.result(a))
        self.assertTrue(doc.pages[g].points)
        self.assertFalse(doc.pages[third].points)
        doc.error.setCurrentText("SEM")
        self.assertEqual(doc.pages[g].error,"SEM")
        self.assertIs(doc.pages[third].groups,doc.pages[g].groups)
        doc.pages[t].item(0,1).setText("bad")
        for graph in [g,third]:
            self.assertFalse(doc.pages[graph].groups)
            self.assertTrue(doc.pages[graph].problem)
        self.assertIn("无法计算",doc.pages[a].toPlainText())
        self.assertIs(untouched,doc.book.result(b))
        doc.pages[t].item(0,1).setText("55")
        self.assertEqual(doc.pages[g].groups[0][2],22.75)
        action(doc,"link",source="Median & IQR")
        self.assertEqual(doc.pages[third].error,"IQR")
        self.assertIs(doc.pages[third].groups,doc.pages[h].groups)
        doc.follow(doc.related.findData(t2))
        self.assertEqual(doc.current,t2)
        action(doc,"rename","New table")
        self.assertIn("New table",doc.pages[b].toPlainText())
        with patch.object(QMessageBox,"warning") as warning:
            doc.manage("remove")
            warning.assert_called_once()
        self.assertIn(t2,doc.pages)
        doc.follow(doc.related.findData(third))
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            doc.manage("remove")
        self.assertNotIn(third,doc.pages)
        self.assertEqual(doc.current,b)
        self.assertEqual(len(self.w.nav),6)

    def test_copy_branch_and_table(self):
        doc = self.w.active
        t, g, a = doc.pages
        doc.tabs.setCurrentWidget(doc.pages[t])
        t2 = action(doc,"branch","Independent")
        a2, = doc.book.children(t2)
        g2, = doc.book.children(a2)
        self.assertEqual(len(self.w.nav),6)
        self.assertNotEqual(a2,a)
        self.assertNotEqual(g2,g)
        doc.table.item(0,1).setText("15")
        self.assertEqual(doc.pages[g].groups[0][2],11.5)
        self.assertEqual(doc.pages[g2].groups[0][2],12.75)
        page = doc.pages[a2]
        self.assertEqual(page.grid.item(0,2).text(),"12.75")
        with patch("pages.QApplication") as app:
            page.copy_button.click()
            output = app.clipboard.return_value.setText.call_args.args[0]
            self.assertTrue(output.startswith("Group\tn\tMean\tSD\nControl\t4\t12.75\t"))
        doc.table.item(0,1).setText("bad")
        self.assertFalse(page.copy_button.isEnabled())
        self.assertEqual(page.grid.rowCount(),0)

    def test_old_project_to_multiple_and_restore(self):
        folder = self.root/"old"
        old = dict(rows=[["X","2"],["X","4"]],error="SEM",points=False,draft="prior")
        write_project(folder,old,None)
        before = (folder/NAME).read_bytes()
        self.w.open_path(folder)
        doc = self.w.active
        self.assertEqual(before,(folder/NAME).read_bytes())
        action(doc,"table","Imported")
        action(doc,"analysis","Other","Imported")
        action(doc,"graph","Next","Other")
        self.w.save()
        saved = doc.data()
        other = Studio(self.root)
        other.open_path(folder)
        self.assertEqual(other.active.data(),saved)
        self.assertEqual(len(other.nav),6)
        self.assertEqual(other.active.pages[doc.current].groups,[])
        with patch.object(QInputDialog,"getItem",side_effect=lambda *a:(a[3][0],True)):
            self.w.restore()
        self.assertEqual(len(self.w.nav),3)
        self.assertEqual(doc.error.currentText(),"SEM")
        self.assertEqual(doc.draft.toPlainText(),"prior")
        self.assertFalse(doc.points.isChecked())
        self.assertTrue(doc.dirty)
        self.w.save()
        self.assertEqual(len(list((folder/"history").glob("*.json"))),2)

    def test_project_switch_and_relink(self):
        doc = self.w.active
        t,g,a,t2,b,h = example(doc)
        doc.tabs.setCurrentWidget(doc.pages[b])
        action(doc,"link",source="Data 1")
        self.assertEqual(doc.book.lineage(h),[t,b,h])
        self.assertEqual(doc.pages[h].groups[0][2],11.5)
        self.assertEqual(doc.pages[g].error,"SD")
        self.w.workspace.setCurrentItem(self.w.workspace.topLevelItem(1).child(0))
        self.assertEqual(len(self.w.nav),3)
        self.assertIsNot(doc,self.w.active)
        self.w.workspace.setCurrentItem(self.w.workspace.topLevelItem(0).child(0))
        self.assertEqual(len(self.w.nav),6)
        self.assertEqual(self.w.objects.currentItem().text(0),"Median & IQR")

    def test_bundled_example(self):
        self.w.workspace.setCurrentItem(self.w.workspace.topLevelItem(2).child(0))
        doc = self.w.active
        self.assertEqual(len(self.w.nav),7)
        self.assertEqual(len(doc.book.children(doc.analysis)),2)
        self.assertFalse(doc.dirty)
        self.assertEqual(doc.error.currentText(),"SD")
        folder = self.root/"example"
        folder.mkdir()
        self.w.new_path(folder,doc.data())
        self.assertEqual(self.w.active.data(),doc.data())
