import unittest
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtCore import QPointF,QRectF,Qt
from mark_drag import binding,constrain,move


class Geometry(unittest.TestCase):
    def test_limits(self):
        self.assertEqual(constrain("bar",35,100,False),(16,100))
        self.assertEqual(constrain("bar",30,120,True),(30,58))
        self.assertEqual(constrain("box",-50,80,False),(-35,80))
        self.assertEqual(constrain("points",0,-20,True),(0,10))
        self.assertEqual(constrain("error",40,150,False,True),(40,150))

    def test_slot(self):
        from composition import default_group,split
        fine = dict(composition=dict(groups={"A:B":split(default_group("A:B"))}),
                    native=dict(extra=[dict(group="A:B",role="bar",style=dict(shift=15))]))
        self.assertEqual(binding(fine,"points:A:B"),("points",20,81,True))
        self.assertEqual(binding(fine,"copy0:A:B"),("bar",15,100,False))

    def test_snap_and_zoom(self):
        key = "points:A"
        page = SimpleNamespace(marks={key:(.5,.2,[.45,.2,.1,.2],None)},
                               mark_drag=dict(key=key,old=(-10,100),start=QPointF(100,50),
                                              edge=0,role="points",series=False),
                               frame=lambda:QRectF(50,10,1000,800),
                               box=lambda _:QRectF(500,100,80,55),update=lambda:None)
        e = SimpleNamespace(position=lambda:QPointF(122,410),modifiers=lambda:Qt.KeyboardModifier.NoModifier)
        with patch("mark_drag.QApplication.startDragDistance",return_value=10):
            for prefs,x,guide in [((True,True),0,550),((False,True),0,None),
                                  ((True,False),1,550),((False,False),1,None)]:
                with patch("mark_drag.preferences",return_value=prefs):
                    move(page,e)
                self.assertEqual(page.mark_drag["new"],(x,100))
                self.assertEqual(page.mark_drag["guide"],guide)
                self.assertEqual(page.mark_drag["box"].top(),100)
            e.modifiers = lambda:Qt.KeyboardModifier.AltModifier
            with patch("mark_drag.preferences",return_value=(True,True)):
                move(page,e)
            self.assertEqual(page.mark_drag["new"],(1,100))
