import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from hybrid import validate
import operations as op


class Contracts(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)/"analysis"
        self.data = op.table(["group","value"],[["A",1],["A",3],["B",5],["B",8]])

    def test_pure_descriptive(self):
        with patch("operations.subprocess.run",side_effect=AssertionError):
            op.analyze(self.data,self.path,"describe","animal")
        self.assertEqual(op.verify(self.path)["interval"],"SD")
        self.assertEqual(op.load(self.path/"analysis.json")["groups"][0][2],2)
        self.assertFalse(list(self.path.glob("*.png")))
        with self.assertRaises(FileExistsError):
            op.analyze(self.data,self.path,"describe","animal")

    def test_integrity(self):
        op.analyze(self.data,self.path,"describe","animal")
        (self.path/"estimates.csv").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            op.verify(self.path)

    def test_invalid_layers(self):
        for invalid in [dict(kind="script"),dict(kind="text",x=0,y=1,text="ok",url="bad"),
                        dict(kind="line",x=[1],y=[]),dict(kind="points",x=[float("nan")],y=[1]),
                        dict(kind="image",extent=[0,1,0,1],png="no")]:
            with self.assertRaises(ValueError):
                validate([invalid])

    def test_discover(self):
        for method,entry in op.capabilities().items():
            if method!="describe" and not entry["needs_parent"]:
                spec = dict(method=method,annotation="none",unit="sample",interval=entry["default_interval"])
                if method in op.MODEL_SCRIPTS:
                    spec["variables"] = ["a","b","c"]
                op.validate_plan(spec)

    def test_partial_cleanup(self):
        with self.assertRaises(RuntimeError):
            with op.output(self.path):
                raise RuntimeError
        self.assertFalse(self.path.exists())
