import unittest
from copy import deepcopy
from composition import default_group
from graph_style import validate_fine
from mark_drag import binding
from mark_group import translated,arranged


class Multi(unittest.TestCase):
    def test_shared_limit(self):
        fine = dict(native=dict(groups={"A":{"bar":{"shift":14}}},extra=[
            dict(group="B",role="points",style={"shift":-15})]))
        items = ["bar:A","copy0:B"]
        self.assertEqual(translated(fine,items,12),2)
        self.assertEqual(translated(fine,items,-15),-4)

    def test_even_categories(self):
        fine = dict(native=dict(groups={"A":{"box":{"ink":"#123456"}}}))
        old = deepcopy(fine)
        result = arranged(fine,["density:A","box:A","points:A","bar:B"],"even")
        validate_fine(result)
        self.assertEqual(fine,old)
        x = [binding(result,r+":A")[1] for r in ("density","box","points")]
        self.assertEqual(x[2]-x[1],x[1]-x[0])
        self.assertGreater(x[2],0)
        self.assertNotIn("B",result["native"]["groups"])
        self.assertEqual(result["native"]["groups"]["A"]["box"]["ink"],"#123456")

    def test_series_and_copies(self):
        fine = dict(composition=dict(groups={"A:B":default_group("A:B")}),
                    native=dict(extra=[dict(group="A:B",role="density",style={})]))
        for mode,sign in (("right",1),("left",-1)):
            result = arranged(fine,["points:A:B","copy0:A:B","error:A:B"],mode)
            validate_fine(result)
            self.assertEqual(result["composition"]["groups"]["A:B"]["points"],mode)
            self.assertEqual(binding(result,"copy0:A:B")[1],-11*sign)
            self.assertEqual(binding(result,"points:A:B")[1],19*sign)
            self.assertNotEqual(result["native"]["extra"][0]["style"]["wing"],mode)

    def test_free_half(self):
        items = ["box:A","points:A","bar:A","density:A"]
        for action,sign in (("zone_left",-1),("zone_right",1)):
            result = arranged({},items,action)
            validate_fine(result)
            centers = [binding(result,k)[1] for k in items]
            self.assertEqual(len(set(centers)),4)
            self.assertTrue(all(x*sign>0 for x in centers))
            self.assertNotIn("layers",result)

    def test_invalid(self):
        with self.assertRaises(ValueError):
            arranged({},["points:A","points:B"],"even")
        with self.assertRaises(ValueError):
            validate_fine({"native":{"groups":{"G":{"points":{"wing":"left"}}}}})
