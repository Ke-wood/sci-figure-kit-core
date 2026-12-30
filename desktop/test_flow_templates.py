from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest

import flow_templates
from flow_templates import DATABASE, instantiate, load, names, save


def workflow():
    return {
        "op": "workflow",
        "import_name": "Fresh table",
        "analysis": {
            "name": "ANOVA result",
            "extension": {
                "id": "sci-figure/anova",
                "params": {"interval": "95% CI"},
            },
            "unit": "animal",
        },
        "graphs": [
            {
                "name": "Means",
                "view": "bar",
                "style": {
                    "title": "Exposure",
                    "theme": "muted",
                    "fine": {"colors": {"Control": "#112233"}},
                },
                "points": True,
                "extensions": [{"id": "sci-figure/bars"}],
            },
            {"name": "Dots", "view": "dot"},
        ],
        "layout": {"name": "Figure 1", "columns": 2},
        "export": True,
    }


class FlowTemplateTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.folder = self.root / "settings"

    def assertChineseValueError(self, callback, *args):
        with self.assertRaises(ValueError) as caught:
            callback(*args)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")

    def test_sqlite_roundtrip_preserves_only_workflow_and_returns_copies(self):
        cmd = workflow()
        expected = deepcopy(cmd)

        save(self.folder, "完整流程", cmd)
        cmd["graphs"][0]["style"]["theme"] = "mono"

        database = self.folder / DATABASE
        self.assertTrue(database.is_file())
        self.assertEqual(names(self.folder), ["完整流程"])
        loaded = load(self.folder, "完整流程")
        self.assertEqual(loaded, expected)
        self.assertEqual(
            set(loaded),
            {"op", "import_name", "analysis", "graphs", "layout", "export"},
        )

        with closing(sqlite3.connect(database)) as db:
            rows = db.execute(
                "SELECT name, command FROM flow_templates"
            ).fetchall()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], "完整流程")
        self.assertEqual(json.loads(rows[0][1]), expected)

        loaded["graphs"][0]["style"]["theme"] = "mono"
        self.assertEqual(load(self.folder, "完整流程"), expected)

    def test_missing_directory_is_empty_and_duplicate_save_never_overwrites(self):
        self.assertEqual(names(self.folder), [])
        self.assertIsNone(load(self.folder, "missing"))
        self.assertFalse(self.folder.exists())

        first = workflow()
        save(self.folder, "paper", first)
        second = workflow()
        second["graphs"][1]["name"] = "Other dots"

        self.assertChineseValueError(save, self.folder, "paper", second)
        self.assertEqual(load(self.folder, "paper"), first)
        self.assertEqual(names(self.folder), ["paper"])

        save(self.folder, "second", second)
        self.assertEqual(names(self.folder), ["paper", "second"])

    def test_rejects_non_workflow_paths_data_state_and_extra_fields(self):
        base = workflow()
        invalid = [
            None,
            [],
            {"op": "graph", "graphs": []},
            dict(base, path="C:/private/data.csv"),
            dict(base, data=[["Control", "1"]]),
            dict(base, rows=[["Control", "1"]]),
            dict(base, status="done"),
            dict(base, report={"rows": []}),
            dict(base, snapshot={"sha256": "x"}),
            dict(base, extra=True),
            dict(base, analysis=dict(base["analysis"], plan={"method": "welch"})),
            dict(base, graphs=[dict(base["graphs"][0], source="table-id")]),
            dict(base, layout=dict(base["layout"], panels=[])),
        ]
        for cmd in invalid:
            with self.subTest(cmd=cmd):
                self.assertChineseValueError(
                    save, self.folder, "invalid", cmd
                )
        self.assertFalse((self.folder / DATABASE).exists())

    def test_rejects_invalid_shapes_unsafe_values_and_duplicate_names(self):
        base = workflow()
        invalid = [
            dict(base, export="yes"),
            {key: value for key, value in base.items() if key != "layout"},
            dict(base, graphs=[]),
            dict(base, graphs=[{"name": "Graph 1"}] * 9),
            dict(base, graphs=[{"view": "dot"}]),
            dict(base, graphs=[{"name": "Same"}, {"name": "same"}]),
            dict(base, analysis=dict(base["analysis"], name="Means")),
            dict(base, layout={"name": "Figure", "columns": 0}),
            dict(base, graphs=[{"name": "A"}], layout={"name": "L", "columns": 2}),
            dict(base, graphs=[{"name": "A", "style": []}]),
            dict(base, graphs=[{"name": "A", "points": 1}]),
            dict(base, graphs=[{"name": "A", "style": {"width": float("nan")}}]),
            dict(base, graphs=[{"name": "A", "extensions": [object()]}]),
        ]
        for cmd in invalid:
            with self.subTest(cmd=cmd):
                self.assertChineseValueError(
                    save, self.folder, "invalid", cmd
                )
        self.assertFalse((self.folder / DATABASE).exists())

    def test_load_and_names_filter_invalid_rows(self):
        save(self.folder, "good", workflow())
        database = self.folder / DATABASE
        bad_non_workflow = {
            "op": "graph",
            "graphs": [],
        }
        bad_path = dict(workflow(), path="C:/private/data.csv")
        with closing(sqlite3.connect(database)) as db:
            db.execute(
                "INSERT INTO flow_templates(name, command) VALUES (?, ?)",
                ("graph", json.dumps(bad_non_workflow)),
            )
            db.execute(
                "INSERT INTO flow_templates(name, command) VALUES (?, ?)",
                ("path", json.dumps(bad_path)),
            )
            db.commit()

        self.assertEqual(names(self.folder), ["good"])
        self.assertIsNone(load(self.folder, "graph"))
        self.assertIsNone(load(self.folder, "path"))

    def test_instantiate_deep_copies_and_renames_against_used_names(self):
        cmd = workflow()
        original = deepcopy(cmd)
        used = {
            "fresh table",
            "FRESH TABLE 2",
            "anova result",
            "means",
            "Means 2",
            "figure 1",
        }
        used_before = set(used)

        result = instantiate(cmd, used)

        self.assertEqual(cmd, original)
        self.assertEqual(used, used_before)
        self.assertIsNot(result, cmd)
        for old, new in zip(cmd["graphs"], result["graphs"]):
            self.assertIsNot(old, new)
        self.assertIsNot(
            result["graphs"][0]["style"],
            cmd["graphs"][0]["style"],
        )
        self.assertEqual(result["import_name"], "Fresh table 3")
        self.assertEqual(result["analysis"]["name"], "ANOVA result 2")
        self.assertEqual(
            [graph["name"] for graph in result["graphs"]],
            ["Means 3", "Dots"],
        )
        self.assertEqual(result["layout"]["name"], "Figure 1 2")

        result["graphs"][0]["style"]["fine"]["colors"]["Control"] = "#ffffff"
        self.assertEqual(
            cmd["graphs"][0]["style"]["fine"]["colors"]["Control"],
            "#112233",
        )
        self.assertEqual(instantiate(cmd, used), instantiate(cmd, used))

    def test_instantiate_keeps_unused_names_and_reserves_other_template_names(self):
        cmd = {
            "op": "workflow",
            "graphs": [
                {"name": "Means"},
                {"name": "Means 2"},
                {"name": "Dots"},
            ],
        }
        result = instantiate(cmd, {"Means"})
        self.assertEqual(
            [graph["name"] for graph in result["graphs"]],
            ["Means 3", "Means 2", "Dots"],
        )
        self.assertEqual(
            instantiate(cmd, {"Existing"}),
            cmd,
        )

    def test_instantiate_bounds_renamed_length_without_mutating_inputs(self):
        long_name = "A" * 80
        cmd = {"op": "workflow", "graphs": [{"name": long_name}]}
        used = {long_name}

        result = instantiate(cmd, used)

        renamed = result["graphs"][0]["name"]
        self.assertLessEqual(len(renamed), 80)
        self.assertTrue(renamed.endswith(" 2"))
        self.assertEqual(cmd["graphs"][0]["name"], long_name)
        self.assertEqual(used, {long_name})

    def test_invalid_instantiate_inputs_raise_chinese_value_error(self):
        cmd = workflow()
        self.assertChineseValueError(instantiate, dict(cmd, op="graph"), set())
        self.assertChineseValueError(
            instantiate,
            dict(cmd, graphs=[{"name": "A"}, {"name": "a"}]),
            set(),
        )
        self.assertChineseValueError(instantiate, cmd, {"ok", 3})
        self.assertChineseValueError(instantiate, cmd, "Means")
        self.assertEqual(names(self.folder), [])


if __name__ == "__main__":
    unittest.main()
