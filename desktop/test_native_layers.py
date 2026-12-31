import unittest
from graph_style import validate_fine
from native_layers import switch,visible
from group_layers import layers


class Native(unittest.TestCase):
    def test_default_and_mix(self):
        for view in ("dot","bar"):
            flags = layers(dict(appearance=dict(view=view)),"A")
            self.assertTrue(visible(flags,"error"))
            self.assertEqual(visible(flags,"bar"),view=="bar")
            self.assertTrue(visible(flags,"points"))
            flags = switch(switch(flags,"box",True),"error",False)
            self.assertFalse(visible(flags,"error"))
            self.assertTrue(visible(flags,"center"))
            self.assertTrue(visible(flags,"box"))

    def test_guard(self):
        for spec in ({"alpha":True},{"shift":36},{"ink":"none"},{"p":.03},{"y":4},
                     {"shift":30,"scale":110},{"packing":"invalid"},{"stroke":float("nan")}):
            with self.assertRaises(ValueError):
                validate_fine(dict(native=dict(groups={"A":{"points":spec}})))
        validate_fine(dict(native=dict(groups={"A":{"points":dict(shift=22,scale=75,packing="right")}},
                                       sig=dict(hidden=False,ink="#234567"))))
        with self.assertRaises(ValueError):
            validate_fine(dict(native=dict(sig={"text":"p<0.001"})))

    def test_last_layer(self):
        with self.assertRaises(ValueError):
            switch(["no_center","no_error","box"],"box",False)
        self.assertEqual(switch(["density","half","points"],"density",False),["points"])
