import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt,QMimeData,QPointF
from PySide6.QtGui import QDropEvent,QDragEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from studio import Studio
from projects import read_project,write_project
from layout_view import MIME


class LayoutTest(unittest.TestCase):
    def test_links_and_drag(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as tmp:
            w = Studio(tmp)
            w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            w.show()
            app.processEvents()
            doc = w.active
            graph = doc.current
            with patch("pages.QInputDialog.getText",return_value=("Figure 1",True)):
                doc.manage("layout")
            uid = doc.current
            page = doc.pages[uid]
            app.processEvents()
            self.assertEqual(page.item["kind"],"layout")
            tree = w.objects
            node = w.nav[list(doc.pages).index(graph)]
            QTest.mousePress(tree.viewport(),Qt.MouseButton.LeftButton,pos=tree.visualItemRect(node).center())
            self.assertEqual(doc.current,uid)
            w.drag_graph.press = None
            data = QMimeData()
            data.setData(MIME,graph.encode())
            pt = page.frame()[0].center()
            args = (Qt.DropAction.CopyAction,data,Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier)
            app.sendEvent(page,QDragEnterEvent(pt.toPoint(),*args))
            event = QDropEvent(pt,*args)
            app.sendEvent(page,event)
            self.assertTrue(event.isAccepted())
            self.assertEqual(page.item["panels"][0]["graph"],graph)
            page.grab()
            before = page.image(graph).toImage()
            page.travel()
            self.assertFalse(page.item["panels"])
            page.travel(True)
            with self.assertRaises(ValueError):
                doc.book.remove(graph)
            doc.book.change(graph,name="Revised")
            doc.table.item(0,1).setText("40")
            self.assertNotEqual(before,page.image(graph).toImage())
            self.assertEqual(doc.current,uid)
            folder = Path(tmp)/"save"
            write_project(folder,doc.data(),None)
            doc.populate(read_project(folder)[0])
            doc.tabs.setCurrentWidget(doc.pages[uid])
            self.assertEqual(doc.pages[uid].item["panels"][0]["graph"],graph)
            self.assertIn("Revised",[doc.layout_tools.graphs.itemText(i) for i in range(doc.layout_tools.graphs.count())])
            doc.pages[uid].selected = {0}
            doc.pages[uid].remove()
            self.assertIn(graph,doc.book.items)
            tools = doc.layout_tools
            page = doc.pages[uid]
            for i in range(5):
                tools.add_grid()
            self.assertEqual(len(page.item["panels"]),5)
            tools.select_all()
            tools.mode.setCurrentIndex(0)
            tools.align()
            self.assertEqual({p["x"] for p in page.item["panels"]},{0})
            page.travel()
            tools.theme.setCurrentIndex(3)
            tools.family.setCurrentText("Arial")
            tools.unify()
            self.assertEqual(page.item["uniform"],{"theme":"mono","family":"Arial"})
            self.assertNotIn("appearance",doc.book.items[graph])
            doc.dirty = False
            w.close()
