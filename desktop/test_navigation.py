from tempfile import TemporaryDirectory
import unittest
from PySide6.QtCore import Qt
from studio import Studio,QApplication


class Navigation(unittest.TestCase):
    def setUp(self):
        self.app = QApplication.instance() or QApplication([])
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        self.w = Studio(self.folder)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.show()
        self.app.processEvents()
        self.addCleanup(self.w.close)

    def test_move_hide_reopen(self):
        w = self.w
        doc = w.active
        before = doc.data()
        table,graph,analysis = doc.pages
        tabs = doc.tabs
        tabs.tabBar().moveTab(1,0)
        self.assertEqual(doc.current,graph)
        self.assertIs(tabs.currentWidget(),doc.pages[graph])
        w.objects.setCurrentItem(w.nodes[analysis])
        self.assertEqual(doc.current,analysis)
        tabs.dismiss(tabs.currentIndex())
        self.assertNotEqual(doc.current,analysis)
        tabs.reopen()
        self.assertEqual(doc.current,analysis)
        tabs.isolate(tabs.currentIndex())
        self.assertEqual(sum(tabs.isTabVisible(i) for i in range(3)),1)
        w.objects.setCurrentItem(w.nodes[graph])
        self.assertTrue(tabs.isTabVisible(tabs.indexOf(doc.pages[graph])))
        self.assertEqual(doc.current,graph)
        tabs.cycle(1)
        self.assertEqual(doc.current,analysis)
        tabs.cycle(-1)
        self.assertEqual(doc.current,graph)
        self.assertEqual(doc.data(),before)
        self.assertFalse(doc.dirty)

    def test_context_sections(self):
        doc = self.w.active
        graph = doc.graph_panel
        graph.base.expand(False)
        graph.details.expand(False)
        self.w.visibility[-1].setChecked(False)
        graph.inspect(("point","Low",[],""))
        self.assertTrue(graph.details.body.isVisible())
        self.assertEqual(graph.fine.symbols.scope.currentData(),"Low")
        self.assertFalse(graph.base.body.isVisible())
        graph.inspect(("title","title",[],""))
        self.assertTrue(graph.base.body.isVisible())
        doc.tabs.setCurrentIndex(0)
        self.assertFalse(graph.isVisible())
        self.assertTrue(doc.sections["table"].isVisible())
        self.assertTrue(doc.sections["links"].body.isVisible())
        doc.tabs.setCurrentIndex(2)
        self.assertFalse(doc.sections["table"].isVisible())
        self.assertTrue(doc.sections["stats"].body.isVisible())

    def test_search_and_sidebar_state(self):
        w = self.w
        doc = w.active
        w.objects.search.setText("unmatched-test")
        self.assertTrue(w.objects.empty.isVisible())
        w.objects.search.setText("Graph 1")
        self.assertFalse(w.objects.empty.isVisible())
        self.assertTrue(w.nav[0].isHidden())
        self.assertFalse(w.nav[1].isHidden())
        w.workspace.setCurrentItem(w.workspace.topLevelItem(1).child(0))
        self.assertFalse(w.objects.search.text())
        w.workspace.setCurrentItem(w.workspace.topLevelItem(0).child(0))
        self.assertIs(w.active,doc)
        self.assertEqual(w.objects.search.text(),"Graph 1")
        w.workspace.search.setText("恢复实验")
        self.assertTrue(w.workspace.topLevelItem(1).isHidden())
        w.visibility[0].setChecked(False)
        w.close()
        other = Studio(self.folder)
        self.assertFalse(other.visibility[0].isChecked())
        other.focus_search(0)
        self.assertTrue(other.visibility[0].isChecked())
        other.close()
