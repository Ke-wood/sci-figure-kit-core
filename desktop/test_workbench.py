"""Workbench navigation never changes data or sends a message."""
from tempfile import TemporaryDirectory
import unittest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolBar
from studio import Studio,QApplication
from workbench import Commands


class Workbench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.w = Studio(self.tmp.name)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.resize(1100,700)
        self.w.show()
        self.app.processEvents()
        self.d = self.w.active
        self.addCleanup(self.finish)

    def finish(self):
        for doc in self.w.projects.values():
            doc.dirty = False
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()

    def test_focus_restore(self):
        w = self.w
        w.visibility[0].setChecked(False)
        self.app.processEvents()
        sizes = w.split.sizes()
        w.focus_action.trigger()
        self.app.processEvents()
        self.assertEqual(w.split.sizes(),[0,0,w.split.width(),0])
        w.focus_action.trigger()
        self.app.processEvents()
        self.assertEqual([a.isChecked() for a in w.visibility],[False,True,True])
        self.assertTrue(all(abs(a-b)<5 for a,b in zip(sizes,w.split.sizes())))
        w.focus_action.trigger()
        self.d.graph_panel.inspect(("title","title",[],""))
        self.assertFalse(w.focus_action.isChecked())
        self.assertTrue(self.d.side.isVisible())
        w.focus_action.trigger()
        w.close()
        other = Studio(self.tmp.name)
        self.assertEqual([a.isChecked() for a in other.visibility],[False,True,True])
        other.close()

    def test_commands(self):
        w,d = self.w,self.d
        old = d.data()
        dlg = Commands(w)
        for action in w.commands.values():
            if not action.isVisible():
                self.assertFalse(any(action.text() in item.text() for item,_ in dlg.targets))
        for command in ("Analyze","Graph","Mod 中心","Plugin 中心","设置","外部数据","图型图库"):
            self.assertIn(command,[a.text() for a in w.quick_actions])
        dlg.search.setText("no-object-found")
        dlg.select()
        self.assertIsNone(dlg.selected)
        uid = next(k for k,o in d.book.items.items() if o["kind"]=="table")
        d.tabs.dismiss(d.tabs.indexOf(d.pages[uid]))
        dlg.search.setText("数据表 "+d.book.items[uid]["name"])
        dlg.select()
        dlg.selected()
        self.assertEqual(d.current,uid)
        self.assertTrue(d.tabs.isTabVisible(d.tabs.currentIndex()))
        self.assertEqual(old,d.data())
        self.assertFalse(d.dirty)
        dlg.deleteLater()

    def test_inspector_and_zoom(self):
        d = self.d
        d.graph_panel.details.expand(False)
        jump = d.jump.menu()
        jump.aboutToShow.emit()
        next(a for a in jump.actions() if a.text()=="元素与出版").trigger()
        QTest.qWait(40)
        self.assertTrue(d.graph_panel.details.body.isVisible())
        self.assertGreater(d.side.widget(0).verticalScrollBar().value(),0)
        strip = self.w.zoom_strip
        next(a for a in strip.percent.menu().actions() if a.text()=="150%").trigger()
        self.assertEqual(strip.percent.text(),"150%")
        strip.percent.click()
        self.assertEqual(strip.percent.text(),"100%")
        self.assertFalse(d.dirty)

    def test_ai_space_and_connection(self):
        w,d = self.w,self.d
        w.show_ai()
        QTest.qWait(50)
        c = d.chat
        self.assertGreaterEqual(c.log.height(),120)
        self.assertFalse(c.bridge.isVisible())
        c.connection.click()
        self.assertTrue(c.bridge.isVisible())
        self.assertFalse(c.bridge.key)
        c.bridge.start.click()
        self.assertIn("已连接",c.connection.text())
        w.show_ai()
        self.assertTrue(c.log.isVisible())
        self.assertTrue(c.bridge.key)
        w.workspace.setCurrentItem(w.workspace.topLevelItem(1).child(0))
        self.assertFalse(c.bridge.key)
        self.assertNotIn("已连接",c.connection.text())

    def test_compact_commands(self):
        w = self.w
        w.resize(1040,680)
        QTest.qWait(60)
        self.assertLessEqual(w.height(),680)
        bar = w.findChild(QToolBar,"commandBar")
        for a in bar.actions():
            if a.text() in ("Analyze","Graph","AI 助手","查找","专注画布"):
                self.assertTrue(bar.widgetForAction(a).isVisible(),a.text())
        self.assertEqual(w.focus_action.shortcut().toString(),"F11")
        self.assertEqual(next(a for a in bar.actions() if a.text()=="查找").shortcut().toString(),"Ctrl+K")

    def test_pending_external_sources_stay_visible(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        with patch.object(self.d,"sources",SimpleNamespace(pending={"sheet":None})):
            self.w.source_status()
            self.assertIn("1 待查",self.w.tools_button.text())
        self.w.source_status()
        self.assertNotIn("待查",self.w.tools_button.text())
