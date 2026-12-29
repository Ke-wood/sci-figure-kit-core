from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from extensions import compose,discover,analyze_plan
from linked import linked_sample,validate_links


class RegistryTests(unittest.TestCase):
    def test_local_discovery(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"local"
            path.mkdir()
            (path/"mod.json").write_text('{"id":"local"}')
            entry = dict(kind="graph",id="bars",label="My bars",methods=["describe"],patch=dict(add=["bar"]))
            manifest = dict(schema="sci-figure/extensions/1",version="1",entries=[entry])
            file = path/"extensions.json"
            file.write_text(json.dumps(manifest))
            self.assertIn("local/bars",discover(tmp,{})["entries"])
            self.assertFalse(discover(tmp,{"local":{"enabled":False}})["entries"])
            manifest["entries"].append(entry)
            file.write_text(json.dumps(manifest))
            self.assertIn("local",discover(tmp,{})["issues"])
            manifest["entries"].pop()
            entry["command"] = "no"
            file.write_text(json.dumps(manifest))
            self.assertFalse(discover(tmp,{})["entries"])

    def test_version_and_options(self):
        entries = discover(state={})["entries"]
        plan,_ = analyze_plan(entries,dict(id="sci-figure/summary",params=dict(interval="SEM")),"animal")
        self.assertEqual(plan["interval"],"SEM")
        for step in (dict(id="sci-figure/summary",version="0"),dict(id="sci-figure/summary",params=dict(interval="invented"))):
            with self.assertRaises(ValueError):
                analyze_plan(entries,step,"animal")

    def test_composition(self):
        entries = discover(state={})["entries"]
        data = linked_sample()
        graph = next(o for o in data["objects"] if o["name"]=="Bar plot")
        table = data["objects"][0]
        before = deepcopy(graph)
        steps = [dict(id="sci-figure/box",groups=["Low"]),dict(id="ggpubfigs/flank"),dict(id="khroma/muted")]
        changed = compose(entries,steps,graph,{},table)
        fine = changed["appearance"]["fine"]
        self.assertEqual(set(fine["layers"]["Low"]),{"points","bar","box"})
        self.assertNotIn("box",fine["layers"]["Control"])
        self.assertEqual(len(changed["extensions"]),3)
        with self.assertRaises(ValueError):
            compose(entries,steps+[dict(id="sci-figure/bars",params=dict(width=-2))],graph,{},table)
        with self.assertRaises(ValueError):
            compose(entries,steps,graph,dict(method="logistic"),table)
        self.assertEqual(before,graph)
        graph.update(changed)
        with patch("extensions.discover",side_effect=AssertionError):
            validate_links(json.loads(json.dumps(data)))

    def test_workbench(self):
        from PySide6.QtWidgets import QApplication,QToolBar
        from studio import Studio
        from extension_dialog import Extensions
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as root,patch("analyze.Report.start",side_effect=AssertionError), \
                patch("extension_dialog.discover",return_value=discover(state={})):
            w = Studio(root)
            doc = w.active
            try:
                doc.populate(linked_sample())
                table = next(iter(doc.book.items))
                doc.tabs.setCurrentWidget(doc.pages[table])
                dlg = Extensions(w)
                dlg.menu.setCurrentIndex(dlg.menu.findData("sci-figure/summary"))
                dlg.unit.setText("animal")
                dlg.apply_analysis()
                graph = doc.current
                before = deepcopy(doc.book.items[graph])
                bar = w.findChild(QToolBar)
                for text,needle in [("Graph","Bar ·"),("Analyze","Descriptive statistics")]:
                    action = next(a for a in bar.actions() if a.text()==text)
                    menu = bar.widgetForAction(action).menu()
                    menu.aboutToShow.emit()
                    self.assertTrue(any(needle in a.text() for a in menu.actions()))
                dlg = Extensions(w)
                for key in ("sci-figure/bars","ggpubfigs/flank","khroma/muted"):
                    dlg.menu.setCurrentIndex(dlg.menu.findData(key))
                    dlg.enqueue()
                dlg.apply_graph()
                after = deepcopy(doc.book.items[graph])
                self.assertEqual(len(after["extensions"]),3)
                doc.graph_panel.travel("undo")
                self.assertEqual(doc.book.items[graph],before)
                doc.graph_panel.travel("redo")
                self.assertEqual(doc.book.items[graph],after)
                validate_links(doc.book.export(""))
            finally:
                doc.dirty = False
                w.close()
