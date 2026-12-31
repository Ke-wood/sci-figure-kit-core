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

    def test_extra_schema(self):
        from native_layers import validate
        one = dict(group="A",role="points",style=dict(shift=10))
        validate(dict(extra=[one]))
        for entry in (dict(one,role="sig"),dict(one,values=[1,2]),dict(one,style=dict(mean=5)),
                      dict(one,hidden=1),dict(one,style=dict(shift=31))):
            with self.assertRaises(ValueError):
                validate(dict(extra=[entry]))
        with self.assertRaises(ValueError):
            validate(dict(extra=[one]*49))
        with self.assertRaises(ValueError):
            validate(dict(comparisons={"sig-label-0":{"hidden":True}}))

    def test_transfer_scope(self):
        from native_stack import transfer
        extra = dict(group="A",role="bar",style=dict(alpha=30))
        source = dict(appearance=dict(view="bar",fine=dict(layers={"A":["points","box"]},
            spread="SEM",native=dict(groups={"A":{"bar":{"ink":"#ffaa22"}}},extra=[extra],sig=dict(hidden=True)))))
        fine = dict(spread="SD",layers={"Other":["bar"]},native=dict(extra=[dict(extra,group="Other")]))
        transfer(fine,"Target",source,"A",False)
        self.assertEqual(fine["spread"],"SD")
        self.assertNotIn("sig",fine["native"])
        self.assertEqual(fine["layers"],{"Target":["points","box"],"Other":["bar"]})
        self.assertEqual([e["group"] for e in fine["native"]["extra"]],["Other","Target"])
        fine["native"]["extra"][1]["style"]["alpha"] = 70
        self.assertEqual(extra["style"]["alpha"],30)

    def test_last_layer(self):
        with self.assertRaises(ValueError):
            switch(["no_center","no_error","box"],"box",False)
        self.assertEqual(switch(["density","half","points"],"density",False),["points"])
