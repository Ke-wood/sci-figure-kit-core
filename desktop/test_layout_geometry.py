from copy import deepcopy
import unittest
from layout_geometry import align,snap


class Geometry(unittest.TestCase):
    def setUp(self):
        self.panels = [dict(graph=str(n),x=x,y=y,w=w,h=h) for n,(x,y,w,h) in
                       enumerate([(4,10,38,26),(55,62,45,30),(124,107,52,32)])]
        self.original = deepcopy(self.panels)

    def test_snap(self):
        a,b,c = self.panels
        p,x,y = snap(dict(b,x=42.9,y=36.5),[a,c],180,150,1)
        self.assertEqual((p["x"],p["y"],x,y),(42,36,42,36))
        p,x,y = snap(dict(b,x=67.8,y=60.3),[],180,150,1)
        self.assertEqual((x,y),(90,75))
        p,x,y = snap(dict(b,x=-99,y=222),[],180,150,0)
        self.assertEqual((p["x"],p["y"]),(0,120))
        self.assertEqual(self.panels,self.original)

    def test_align(self):
        for mode,key,span,fraction in (("left","x","w",0),("right","x","w",1),
                ("top","y","h",0),("bottom","y","h",1),
                ("center_x","x","w",.5),("center_y","y","h",.5)):
            a,b,c = align(self.panels,{0,2},mode)
            self.assertEqual(a[key]+fraction*a[span],c[key]+fraction*c[span])
            self.assertEqual(b,self.panels[1])
        self.assertEqual(self.panels,self.original)

    def test_distribute(self):
        for key,size in (("x","w"),("y","h")):
            mode = "distribute_"+key
            a,b,c = align(self.panels,{0,1,2},mode)
            self.assertAlmostEqual(b[key]-a[key]-a[size],c[key]-b[key]-b[size])
            with self.assertRaises(ValueError):
                align(self.panels,[1,2],mode)
            with self.assertRaises(ValueError):
                align([a,a,a],[0,1,2],mode)
        self.assertEqual(self.panels,self.original)
