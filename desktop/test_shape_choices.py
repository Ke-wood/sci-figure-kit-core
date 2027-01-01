"""Graph picker candidates never re-fit a model or overwrite a source graph."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from shape_choices import candidates
from shape_library import Shapes
from graph_style import defaults


class ChoiceTests(TestCase):
    def test_partial_plan_mapping(self):
        plan = dict(method="welch",interval="SEM",unit="sample",annotation="brackets")
        obj = dict(style="dot",points=True,appearance=defaults(plan))
        obj["appearance"]["fine"] = {"layers":{"C":["points"]}}
        before = deepcopy(obj)
        with TemporaryDirectory() as tmp, patch("shape_choices.discover",return_value=dict(entries={},issues={})):
            Shapes(tmp).save("Pair",dict(layers={"0":["bar"],"1":["box"]},native={},symbols={}))
            root = Path(tmp)
            (root/"request.json").write_text(json.dumps(dict(rows=[["B",1],["B",2],["A",4],["C",6]])),"utf8")
            (key,label,card), = candidates(tmp,obj,plan,{},root,None,None)
            self.assertEqual(key,"personal/Pair")
            self.assertEqual(card["mapping"],["B ← 1","A ← 2"])
            self.assertEqual(card["style"]["fine"]["layers"],{"B":["bar"],"A":["box"],"C":["points"]})
            self.assertEqual(before,obj)

    def test_incompatible_or_disabled(self):
        entries = {"example/x":{"kind":"graph","methods":["pca"]}}
        with TemporaryDirectory() as tmp, patch("shape_choices.discover",return_value=dict(entries=entries,issues={})):
            self.assertEqual(list(candidates(tmp,None,{}, {},Path(tmp),[],"SD")),[])
            Shapes(tmp).path.write_text("broken","utf8")
            (key,reason,card), = candidates(tmp,None,{}, {},Path(tmp),[],"SD")
            self.assertIsNone(key)
            self.assertIn("读取失败",reason)
            self.assertIsNone(card)
