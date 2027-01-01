import unittest
from copy import deepcopy
from native_bundles import manage,expanded,membership,guard_positions
from graph_style import validate_fine
from mark_group import arranged


class Bundles(unittest.TestCase):
    def test_reindex(self):
        fine = {"native":{"extra":[dict(group="A",role="error",style={}),dict(group="B:C",role="points",style={})]}}
        result = manage(fine,"create","Linked",["copy1:B:C","bar:A"])
        validate_fine(result)
        result["native"]["extra"].pop(0)
        validate_fine(result)
        self.assertEqual(expanded(result,["bar:A"]),{"bar:A","copy0:B:C"})
        result["native"]["extra"].clear()
        with self.assertRaises(ValueError):
            validate_fine(result)

    def test_lock(self):
        fine = manage({},"create","A",["density:G","box:G"])
        locked = manage(fine,"lock","A")
        with self.assertRaises(ValueError):
            arranged(locked,["box:G"],"even")
        updated = deepcopy(locked)
        updated["native"]["groups"] = {"G":{"density":{"shift":5}}}
        with self.assertRaises(ValueError):
            guard_positions(locked,updated)
        self.assertFalse(membership(manage(locked,"remove","A")))

    def test_reject_overlap(self):
        fine = manage({},"create","A",["bar:G","error:G"])
        for name,keys in [("a",["box:G","center:G"]),("b",["bar:G","center:G"]),("c",["bar:S"])]:
            with self.assertRaises(ValueError):
                manage(fine,"create",name,keys)
