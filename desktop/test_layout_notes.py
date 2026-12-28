import unittest
from layout_model import new_layout,validate_layout
from layout_notes import geometry


class NotesTest(unittest.TestCase):
    def setUp(self):
        self.item = new_layout()
        self.note = dict(kind="scale",text="µm",length=50,rate=5,color="#112233",font=9,stroke=1,x=.1,y=.2)
        self.item["annotations"] = [self.note]

    def test_physical(self):
        validate_layout(self.item,{})
        self.assertEqual(geometry(self.item,self.note)[2],10)
        self.item["width"] = 90
        self.assertEqual(geometry(self.item,self.note)[2],10)

    def test_invalid(self):
        for k,v in (("rate",0),("text",""),("length",None),("font",float("nan")),
                    ("color","red"),("kind",[]),("x",1),("extra",True)):
            with self.subTest(k=k),self.assertRaises(ValueError):
                validate_layout(dict(self.item,annotations=[dict(self.note,**{k:v})]),{})

    def test_inset(self):
        panel = dict(graph="a",x=0,y=0,w=50,h=40)
        n = dict(kind="inset",x=.3,y=.3,dx=.1,dy=.1,graph="a",crop=[.1,.1,.2,.2],
                 stroke=1,font=9,color="#334455")
        item = dict(self.item,annotations=[n],panels=[panel])
        validate_layout(item,{"a":"graph"})
        for panels in ([],[panel,panel]):
            with self.assertRaises(ValueError):
                validate_layout(dict(item,panels=panels),{"a":"graph"})
        n["crop"][2]=1
        with self.assertRaises(ValueError):
            validate_layout(item,{"a":"graph"})
