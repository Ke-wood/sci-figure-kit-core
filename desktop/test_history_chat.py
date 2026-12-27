from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from studio import Studio,QApplication,QMessageBox
from assistant_cli import Cli


class Conversations(unittest.TestCase):
    def setUp(self):
        self.app=QApplication.instance() or QApplication([])
        root=TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.base=Path(root.name)
        self.folder=self.base/"project"
        self.folder.mkdir()
        self.host=Studio(self.base)
        self.host.new_path(self.folder,self.host.active.data())
        self.doc=self.host.active
        self.chat=self.doc.chat

    def ask(self,text):
        self.doc.draft.setPlainText(text)
        with patch.object(Cli,"start"):
            self.chat.start()
        return self.chat.client

    def test_switch_late_and_reopen(self):
        client=self.ask("private question")
        client.chunk("one")
        self.doc.tabs.setCurrentIndex(0)
        client.chunk("two")
        client.end()
        self.assertNotIn("onetwo",self.chat.log.toPlainText())
        self.doc.tabs.setCurrentIndex(1)
        self.assertIn("onetwo",self.chat.log.toPlainText())
        self.chat.channel.setCurrentIndex(1)
        client=self.ask("discussion")
        client.chunk("project entry")
        client.end()
        self.host.save()
        other=Studio(self.base)
        other.open_path(self.folder)
        chat=other.active.chat
        self.assertIn("onetwo",chat.log.toPlainText())
        self.assertNotIn("private question",chat.prompt())
        chat.continue_chat.setChecked(True)
        self.assertIn("private question",chat.prompt())
        other.active.backend.setCurrentIndex(1)
        self.assertNotIn("private question",chat.prompt())
        self.assertNotIn("onetwo",str(other.active.data()))
        with patch.object(QMessageBox,"question",return_value=QMessageBox.StandardButton.Yes):
            chat.reset_chat()
        self.assertFalse(chat.records())
        chat.channel.setCurrentIndex(1)
        self.assertIn("project entry",chat.log.toPlainText())

    def test_cancel_and_copy(self):
        self.ask("incomplete").cancel()
        self.assertFalse(self.chat.records())
        client=self.ask("private")
        client.chunk("reply")
        client.end()
        dest=self.base/"copy"
        dest.mkdir()
        self.host.new_path(dest,self.doc.data())
        self.assertFalse(self.host.active.chat.records())
        self.assertEqual(len(self.chat.store.search(self.chat.project,"reply")),1)
