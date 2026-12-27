import tempfile
import unittest
from unittest.mock import patch
from PySide6.QtCore import Qt
from actions import stamp,prepare,parse
from assistant_cli import Cli,arguments
from studio import Studio,QApplication


class ChatChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])

    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.host=Studio(tmp.name)
        self.doc=self.host.active
        self.chat=self.doc.chat
        self.host.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.host.show()
        self.host.show_ai()

    def tearDown(self):
        for doc in self.host.projects.values():
            doc.dirty=False
        self.host.close()
        self.host.deleteLater()
        self.app.processEvents()

    def start(self):
        self.doc.draft.setPlainText("change")
        self.chat.mode.setCurrentIndex(1)
        with patch.object(Cli,"start"):
            self.chat.start()
        return self.chat.client

    def test_context(self):
        self.doc.table.item(0,0).setText("PRIVATE")
        self.assertNotIn("PRIVATE",self.chat.prompt())
        self.assertNotIn("课题 A",self.chat.prompt())
        self.doc.tabs.setCurrentWidget(self.doc.table)
        self.doc.table.setCurrentCell(3,1)
        self.assertIn("R4C2",self.doc.context.text())
        self.assertIn("selection_bounds",self.chat.prompt())
        self.assertNotIn("PRIVATE",self.chat.prompt())

    def test_pending(self):
        old=self.doc.data()
        client=self.start()
        client.chunk("可预览\\n@@AC")
        client.chunk('TION {"op":"style","style":"bar","points":true}')
        client.end()
        self.assertNotIn("@@ACTION",self.chat.log.toPlainText())
        self.assertEqual(self.doc.plot.style,"dot")
        self.assertIsNotNone(self.chat.pending)
        self.chat.apply_plan(self.chat.pending)
        self.assertEqual(self.doc.plot.style,"bar")
        self.chat.revert()
        self.assertEqual(self.doc.data(),old)

    def test_forbidden(self):
        for cmd in [{"op":"exec"},{"op":"rename","name":"A","script":"x"},
                    {"op":"style","style":"bar","points":"false"},{"op":"remove"}]:
            with self.assertRaises(ValueError):
                prepare(self.doc,cmd)
        with self.assertRaises(ValueError):
            parse("@@ACTION {} @@ACTION {}")
        self.assertIn("--tools",arguments("claude"))

    def test_stale(self):
        client=self.start()
        self.doc.table.item(0,1).setText("900")
        client.chunk('@@ACTION {"op":"rename","name":"X"}')
        client.end()
        self.assertIsNone(self.chat.pending)
        self.assertEqual(self.doc.plot.groups[0][1][0],900)

    def test_cancel_and_switch(self):
        client=self.start()
        client.chunk("unfinished")
        self.chat.cancel()
        self.assertFalse(self.doc.ai_busy)
        self.assertEqual(self.doc.draft.toPlainText(),"change")
        client=self.start()
        self.host.workspace.setCurrentItem(self.host.workspace.topLevelItem(1).child(0))
        other=self.host.active
        self.assertEqual(other.side.currentIndex(),1)
        client.chunk("late")
        client.end()
        self.assertIn("late",self.chat.log.toPlainText())
        self.assertNotIn("late",other.chat.log.toPlainText())

    def test_describe_and_rename(self):
        for cmd in (dict(op="describe",name="alternative",error="IQR",points=True,style="dot"),
                    dict(op="rename",name="other"),dict(op="copy",name="new")):
            old=self.doc.data()
            self.chat.apply_plan(prepare(self.doc,cmd))
            self.assertNotEqual(self.doc.data(),old)
            self.chat.revert()
            self.assertEqual(self.doc.data(),old)

    def test_method_preview(self):
        plan=prepare(self.doc,dict(op="analyze",method="welch"))
        with patch.object(self.doc,"analyze") as open_dialog:
            self.chat.apply_plan(plan)
            open_dialog.assert_called_once_with(preset="welch")
