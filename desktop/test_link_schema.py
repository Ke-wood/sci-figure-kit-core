import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from linked import upgrade
from projects import read_project, validate, write_project


OLD_DATA = {
    "rows": [["A", "1"], ["A", "2"]],
    "points": True,
    "error": "SD",
    "draft": "hello",
}


def replace_error(value, error):
    if isinstance(value, dict):
        if "error" in value:
            value["error"] = error
            return 1
        return sum(replace_error(item, error) for item in value.values())
    if isinstance(value, list):
        return sum(replace_error(item, error) for item in value)
    return 0


class LinkSchemaTests(unittest.TestCase):
    def migrated(self):
        data = upgrade(deepcopy(OLD_DATA))
        self.assertEqual(set(data), {"objects", "draft"})
        self.assertEqual(data["draft"], OLD_DATA["draft"])
        self.assertIsInstance(data["objects"], list)
        self.assertTrue(data["objects"])
        return data

    def first_of_kind(self, data, kind):
        for item in data["objects"]:
            if item["kind"] == kind:
                return item
        self.fail(f"缺少 {kind} 对象")

    def assert_valid_links(self, data):
        kinds_by_id = {}
        names = []
        for item in data["objects"]:
            self.assertIsInstance(item, dict)
            for key in ("id", "name", "kind"):
                self.assertIn(key, item)
            self.assertIsInstance(item["id"], str)
            self.assertIsInstance(item["name"], str)
            self.assertIn(item["kind"], {"table", "analysis", "graph"})
            self.assertNotIn(item["id"], kinds_by_id)
            kinds_by_id[item["id"]] = item["kind"]
            names.append(item["name"])
        self.assertEqual(len(names), len(set(names)))

        for item in data["objects"]:
            if item["kind"] == "analysis":
                self.assertEqual(kinds_by_id.get(item.get("source")), "table")
            elif item["kind"] == "graph":
                self.assertEqual(kinds_by_id.get(item.get("source")), "analysis")

    def test_validate_accepts_old_and_upgraded_data(self):
        validate(deepcopy(OLD_DATA))

        data = self.migrated()

        self.assert_valid_links(data)
        validate(data)

    def test_rejects_duplicate_id(self):
        data = self.migrated()
        table = self.first_of_kind(data, "table")
        graph = self.first_of_kind(data, "graph")
        graph["id"] = table["id"]

        with self.assertRaises(ValueError):
            validate(data)

    def test_rejects_cross_type_sources(self):
        invalid_projects = []

        data = self.migrated()
        analysis = self.first_of_kind(data, "analysis")
        graph = self.first_of_kind(data, "graph")
        analysis["source"] = graph["id"]
        invalid_projects.append(("analysis -> graph", data))

        data = self.migrated()
        table = self.first_of_kind(data, "table")
        graph = self.first_of_kind(data, "graph")
        graph["source"] = table["id"]
        invalid_projects.append(("graph -> table", data))

        for label, data in invalid_projects:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    validate(data)

    def test_rejects_missing_sources(self):
        invalid_projects = []

        data = self.migrated()
        self.first_of_kind(data, "analysis").pop("source")
        invalid_projects.append(("analysis without source", data))

        data = self.migrated()
        self.first_of_kind(data, "graph").pop("source")
        invalid_projects.append(("graph without source", data))

        data = self.migrated()
        self.first_of_kind(data, "analysis")["source"] = "missing-table"
        invalid_projects.append(("analysis with missing target", data))

        data = self.migrated()
        self.first_of_kind(data, "graph")["source"] = "missing-analysis"
        invalid_projects.append(("graph with missing target", data))

        for label, data in invalid_projects:
            with self.subTest(label):
                with self.assertRaises(ValueError):
                    validate(data)

    def test_rejects_duplicate_names(self):
        data = self.migrated()
        table = self.first_of_kind(data, "table")
        graph = self.first_of_kind(data, "graph")
        graph["name"] = table["name"]

        with self.assertRaises(ValueError):
            validate(data)

    def test_rejects_unknown_error(self):
        data = self.migrated()

        self.assertGreater(replace_error(data, "unknown"), 0)
        with self.assertRaises(ValueError):
            validate(data)

    def test_upgraded_project_write_read_roundtrip(self):
        data = upgrade(deepcopy(OLD_DATA))
        validate(data)

        with TemporaryDirectory() as temporary:
            folder = Path(temporary) / "project"
            revision = write_project(folder, data, None)
            reopened, reopened_revision = read_project(folder)

        self.assertEqual(reopened, data)
        self.assertEqual(reopened_revision, revision)


if __name__ == "__main__":
    unittest.main()
