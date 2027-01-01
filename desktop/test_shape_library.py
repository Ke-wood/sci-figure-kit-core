from copy import deepcopy
from tempfile import TemporaryDirectory
import unittest
from native_bundles import manage,membership
from shape_library import capture,apply_recipe,Shapes


class Recipes(unittest.TestCase):
    def setUp(self):
        fine = dict(spread="SD",layers={"secret-A":["box","points"],"secret-B":["bar"]},
            native=dict(extra=[dict(group="secret-A",role="points",style={"shift":10})],
                        sig=dict(hidden=True)),symbols={"secret-A":{"shape":"square"}})
        self.fine = manage(fine,"create","Visual",["box:secret-A","copy0:secret-A"])
        self.obj = dict(appearance=dict(view="dot",title="private",fine=self.fine))

    def test_repeated(self):
        recipe = capture(self.obj,["secret-A"])
        with TemporaryDirectory() as folder:
            library = Shapes(folder)
            library.save("A",recipe)
            library.rename("A","B")
            self.assertNotIn("secret-A",library.path.read_text("utf8"))
            self.assertNotIn("private",library.path.read_text("utf8"))
            loaded = Shapes(folder).list_all()["B"]
            with self.assertRaises(ValueError):
                library.save("bad",dict(loaded,rows=[]))
            library.remove("B")
            self.assertFalse(library.list_all())
        target = dict(spread="SEM",native=dict(sig=dict(ink="#009900")))
        out = apply_recipe(target,["New:A","New:B"],loaded)
        self.assertEqual(out["spread"],"SEM")
        self.assertEqual(out["native"]["sig"],target["native"]["sig"])
        self.assertEqual(len(membership(out)),4)
        self.assertEqual(len({t["uid"] for t in out["native"]["extra"]}),2)
        self.assertNotIn("layers",target)

    def test_multi(self):
        recipe = capture(self.obj,["secret-A","secret-B"])
        applied = apply_recipe({},["X","Y"],recipe)
        self.assertEqual(applied["layers"],{"X":["box","points"],"Y":["bar"]})
        with self.assertRaises(ValueError):
            apply_recipe({},["X"],recipe)
        locked = manage(applied,"lock","Visual")
        with self.assertRaises(ValueError):
            apply_recipe(locked,["X","Y"],recipe)

    def test_mapping(self):
        from shape_library import apply_mapping
        recipe = capture(self.obj,["secret-A","secret-B"])
        out = apply_mapping({"layers":{"keep":["points"]}},{"X":"1","Y":"0","Z":"0"},recipe)
        self.assertEqual(out["layers"],{"keep":["points"],"X":["bar"],"Y":["box","points"],"Z":["box","points"]})
        self.assertEqual(len(membership(out)),4)
        for bad in ({},{"X":"9"}):
            with self.assertRaises(ValueError):
                apply_mapping({},bad,recipe)
        self.obj["appearance"]["fine"] = manage(self.fine,"create","Pair",["points:secret-A","bar:secret-B"])
        pair = capture(self.obj,["secret-A","secret-B"])
        with self.assertRaises(ValueError):
            apply_mapping({},{"X":"0"},pair)
        self.assertEqual(len(membership(apply_mapping({},{"X":"1","Y":"0"},pair))),4)

    def test_cross_boundary(self):
        target = manage({},"create","M",["box:X","box:Other"])
        before = deepcopy(target)
        with self.assertRaises(ValueError):
            apply_recipe(target,["X"],capture(self.obj,["secret-A"]))
        self.assertEqual(before,target)
