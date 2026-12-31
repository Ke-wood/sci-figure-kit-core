import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from layout_notes import attach,geometry,validate_notes
from page_axes import prune,validate
from page_style import prepare_page
from graph_style import defaults


class Links(unittest.TestCase):
    def setUp(self):
        self.item = dict(width=180,height=140,uniform={},annotations=[],
                         panels=[dict(graph="A",x=5,y=5,w=70,h=80),dict(graph="B",x=95,y=5,w=70,h=80)])
        self.note = dict(kind="box",x=.1,y=.2,dx=.2,dy=.2,font=10,stroke=1,color="#224466")

    def test_binding(self):
        item = self.item
        tied = attach(item,self.note,"A")
        item["annotations"] = [tied]
        validate_notes(item)
        self.assertEqual(geometry(item,self.note),geometry(item,tied))
        item["panels"].reverse()
        item["panels"][1].update(x=25,w=35)
        x,y,w,h = geometry(item,tied)
        self.assertAlmostEqual(x,31.5)
        self.assertAlmostEqual(w,18)
        loose = attach(item,tied,None)
        self.assertNotIn("anchor",loose)
        for before,after in zip(geometry(item,tied),geometry(item,loose)):
            self.assertAlmostEqual(before,after,places=10)
        item["panels"].append(item["panels"][1])
        with self.assertRaises(ValueError):
            validate_notes(item)

    def test_scope(self):
        item = self.item
        item["uniform"] = dict(legend=True,lock=True,legend_sources=["A"])
        validate(item)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i,group in enumerate(["A","Other"]):
                root = folder/str(i)
                root.mkdir()
                (root/"description.json").write_text(json.dumps(dict(groups=[[group]])),"utf8")
                (root/"appearance.json").write_text(json.dumps(dict(defaults({}),fine=dict(colors={group:"#123456"}))),"utf8")
            styles,colors = prepare_page(folder,item)
            self.assertEqual(list(colors),["A"])
            self.assertEqual(styles[1]["fine"]["colors"],{"Other":"#123456"})
        self.assertEqual(prune(item["uniform"],{"B"}),{})
        item["uniform"]["legend_sources"] = ["X"]
        with self.assertRaises(ValueError):
            validate(item)
