from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from PySide6.QtWidgets import QApplication,QMenu,QInputDialog
from assistant_cli import Cli
from flow_tools import undo,menu
from flow_visual import codex_input,claude_input
from linked import linked_sample
from studio import Studio
from test_workflow import example
from workflow import preview,run


class Review(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.host = Studio(self.tmp.name)
        self.doc = self.host.active
        self.doc.populate(linked_sample())
        self.chat = self.doc.chat
        self.source = next(k for k,o in self.doc.book.items.items() if o["kind"]=="analysis")
        self.select(self.source)

    def select(self,key):
        self.doc.tabs.setCurrentWidget(self.doc.pages[key])

    def tearDown(self):
        self.doc.dirty = False
        self.host.close()
        self.host.deleteLater()
        self.app.processEvents()
        self.tmp.cleanup()

    def test_undo_requires_unchanged_project(self):
        old = self.doc.data()
        a,b,page = run(self.chat,preview(self.doc,example()))
        self.doc.book.change(a,name="Manual")
        with self.assertRaises(ValueError):
            undo(self.chat)
        self.assertIn(page,self.doc.book.items)
        self.doc.book.change(a,name="Observations")
        undo(self.chat)
        self.assertEqual(self.doc.data(),old)
        self.assertEqual(self.doc.current,self.source)
        self.assertFalse(self.chat.flows)

    def test_recipe_menu(self):
        class RecipeMenu(QMenu):
            index=0
            def exec(self,*args):
                return self.actions()[self.index]
        run(self.chat,preview(self.doc,example()))
        with patch("flow_tools.QMenu",RecipeMenu),patch.object(QInputDialog,"getText",return_value=("Compare",True)):
            menu(self.chat)
        self.assertIn("已收藏",self.chat.status.text())
        self.select(self.source)
        RecipeMenu.index=-1
        with patch("flow_tools.QMenu",RecipeMenu),patch.object(self.chat,"preview_change") as show:
            menu(self.chat)
            show.assert_called_once()
        self.assertEqual(self.chat.pending["command"]["graphs"][0]["name"],"Observations 2")
        with patch("workflow.calculate",side_effect=AssertionError):
            self.chat.apply_plan(self.chat.pending)
        self.assertEqual(self.doc.book.items[self.doc.current]["name"],"Figure 1 2")

    def test_private_followup(self):
        task = preview(self.doc,example())
        task["discussion"] = dict(provider="Codex",question="original question",answer="original reply")
        run(self.chat,task)
        self.chat.mode.setCurrentIndex(1)
        self.chat.summary.setChecked(True)
        self.assertNotIn("original question",self.chat.prompt())
        self.chat.continue_chat.setChecked(True)
        self.assertIn("original question",self.chat.prompt())
        self.chat.reset_chat()
        self.assertNotIn("original question",self.chat.prompt())

    def test_visual_opt_in(self):
        self.assertEqual(len(codex_input("hello",None)),1)
        self.chat.visual.setChecked(True)
        self.select(next(k for k,o in self.doc.book.items.items() if o["kind"]=="graph"))
        self.assertFalse(self.chat.visual.isChecked())
        self.chat.mode.setCurrentIndex(2)
        self.chat.visual.setChecked(True)
        self.doc.draft.setPlainText("review")
        with patch.object(Cli,"start"),patch("flow_visual.capture",return_value="PNG"):
            self.chat.start()
        self.assertFalse(self.chat.visual.isChecked())
        self.assertEqual(self.chat.turn[3],1)
        self.assertEqual(self.chat.client.canvas_png,"PNG")
        self.assertEqual(codex_input("hello","PNG")[1]["url"],"data:image/png;base64,PNG")
        self.assertEqual(claude_input("hello","PNG")["message"]["content"][0]["source"]["data"],"PNG")
        self.chat.complete("done","")
        self.assertNotIn("PNG",str(self.chat.records()))

    def test_image_transport(self):
        client = Cli(self.chat)
        client.canvas_png = "PNG"
        client.prompt = "audit"
        with patch.object(client,"rpc") as rpc:
            client.codex(dict(id=2,result=dict(thread=dict(id="local"))))
            self.assertEqual(rpc.call_args.args[2]["input"],codex_input("audit","PNG"))
        self.assertIsNone(client.canvas_png)
        client.provider = "claude"
        client.canvas_png = "PNG"
        with patch.object(client,"send") as send,patch.object(client.process,"closeWriteChannel"):
            client.started()
            send.assert_called_once_with(claude_input("audit","PNG"))
        self.assertIsNone(client.canvas_png)

    def test_temporary_lock(self):
        from analyze import cleanup_worker
        from unittest.mock import Mock
        tmp = Mock()
        lock = PermissionError("locked")
        lock.winerror = 32
        tmp.cleanup.side_effect = [lock,None]
        with patch("analyze.QTimer.singleShot",side_effect=lambda _,callback:callback()):
            cleanup_worker(tmp)
        self.assertEqual(tmp.cleanup.call_count,2)
