from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from studio import Studio,QApplication
from page_axes import assign
from live_proof import compose_page,picture


class ProofTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.w = Studio(self.tmp.name)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.show()
        self.app.processEvents()
        self.d = self.w.active

    def tearDown(self):
        self.d.dirty = False
        self.w.close()
        self.w.deleteLater()
        self.app.processEvents()
        self.tmp.cleanup()

    def test_graph(self):
        d = self.d
        p = d.plot
        old = d.data()
        source = picture(p).toImage()
        p.chosen = {"group:Low"}
        self.assertEqual(picture(p).toImage(),source)
        proof = d.live_proof
        d.sections["proof"].expand()
        proof.gray.setChecked(True)
        proof.refresh()
        self.assertTrue(proof.image.source.toImage().allGray())
        self.assertEqual(old,d.data())
        d.graph_panel.fine.preset("strong")
        self.assertEqual(d.graph_panel.fine.data["cap"],5)
        d.graph_panel.undo.click()
        self.assertEqual(old,d.data())

    def test_page(self):
        d = self.d
        a = d.current
        b = d.linked_graph(d.analysis,True)
        with patch("pages.QInputDialog.getText",return_value=("Test page",True)):
            d.manage("layout")
        p = d.tabs.currentWidget()
        p.change(panels=[dict(graph=a,x=0,y=0,w=65,h=42),dict(graph=b,x=75,y=0,w=50,h=35)])
        p.change(uniform=assign(p.item,[a,b],"y",{}))
        p.selected = {1}
        d.layout_tools.peers("y")
        self.assertEqual(p.selected,{0,1})
        d.layout_tools.match_size()
        self.assertEqual(p.item["panels"][1]["w"],65)
        p.travel()
        self.assertEqual(p.item["panels"][1]["w"],50)
        p.change(panels=[p.item["panels"][0],dict(p.item["panels"][1],x=130)])
        p.selected = {0,1}
        before = d.data()
        with self.assertRaises(ValueError):
            d.layout_tools.match_size()
        self.assertEqual(d.data(),before)
        p.job.delay.stop()
        p.job.images = [QPixmap(100,80),QPixmap(100,80)]
        for pix in p.job.images:
            pix.fill(Qt.GlobalColor.red)
        self.assertFalse(compose_page(p).isNull())
        p.job.images = []
        self.assertIsNone(compose_page(p))
