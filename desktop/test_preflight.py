import unittest
from PySide6.QtWidgets import QApplication
from preflight import print_checks,layout_checks
from layout_model import new_layout


class Checks(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(print_checks(300,7,.5),[])
        self.assertEqual(len(print_checks(150,6,.4)),3)

    def test_collisions(self):
        app = QApplication.instance() or QApplication([])
        n = dict(kind="text",text="test",x=.05,y=.05,font=9,stroke=1,color="#223344")
        item = dict(new_layout(),labels=True,width=100,height=100,panels=[dict(x=5,y=5)],
                    annotations=[n,n.copy(),dict(n,x=.99)])
        hints = " ".join(layout_checks(item))
        for message in ("重叠","编号","超出"):
            self.assertIn(message,hints)
