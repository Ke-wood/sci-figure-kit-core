import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from graph_style import defaults,validate_style
from layout_notes import crop_rect
from page_style import prepare_page,validate
from style_transfer import portable


class PageStyle(unittest.TestCase):
    def test_order_and_override(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for i,names in enumerate((["A","B"],["B","A"])):
                root = folder/str(i)
                root.mkdir()
                style = dict(defaults({}),fine=dict(symbols={"A":{"edge":"#FF0000","shape":"diamond"}},
                                                   colors={"A":"#123456"},spread="SEM"))
                (root/"appearance.json").write_text(json.dumps(style),"utf8")
                (root/"description.json").write_text(json.dumps({"groups":[[n] for n in names]}),"utf8")
            item = dict(panels=[{},{}],uniform=dict(lock=True,legend=True,profile="nature"))
            styles,colors = prepare_page(folder,item)
            for graph in styles:
                validate_style(graph)
                self.assertEqual(graph["fine"]["colors"],colors)
                self.assertEqual(graph["fine"]["symbols"]["A"],dict(shape="diamond"))
                self.assertEqual(graph["fine"]["spread"],"SEM")
                self.assertNotIn("spread",portable(graph)["fine"])
                self.assertEqual(portable(graph)["fine"]["press"]["profile"],"nature")
            self.assertEqual(json.loads((root/"appearance.json").read_text("utf8")),style)

    def test_bad_options(self):
        for bad in [dict(lock=1),dict(legend=True),dict(lock=True,theme="mono"),dict(profile="invalid")]:
            with self.assertRaises(ValueError):
                validate(bad)
        for bad in [dict(spread="mean"),dict(press=dict(profile="nature",smart=1,legend="auto"))]:
            with self.assertRaises(ValueError):
                validate_style(dict(defaults({}),fine=bad))

    def test_inset(self):
        item = dict(height=100,uniform=dict(legend=True,lock=True),labels=True,
                    panels=[dict(graph="g",x=2,y=20,w=60,h=79)])
        self.assertEqual(crop_rect(item,dict(graph="g",crop=[0,0,1,1])),(0,(2,26,60,62)))
