from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import QLockFile

from shape_catalog import (
    FILENAME,
    FORMAT,
    LOCK_FILENAME,
    MAX_BYTES,
    ShapeCatalog,
    export_shape,
    filter_shapes,
    import_shape,
    metadata_for,
    search_shapes,
    set_category,
    set_favorite,
    toggle_favorite,
)
from shape_library import Shapes


SHAPE = {
    "layers": {"0": ["bar"]},
    "native": {"groups": {"0": {}}},
    "symbols": {},
}


class FailingSaveFile:
    def __init__(self, *_args):
        pass

    def setDirectWriteFallback(self, _enabled):
        pass

    def open(self, _mode):
        return True

    def write(self, payload):
        return len(payload)

    def commit(self):
        return False

    def cancelWriting(self):
        pass


class ShapeCatalogTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def assertChineseValueError(self, callback, *args, **kwargs):
        with self.assertRaises(ValueError) as caught:
            callback(*args, **kwargs)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")
        return caught.exception

    def assertChineseOSError(self, callback, *args, **kwargs):
        with self.assertRaises(OSError) as caught:
            callback(*args, **kwargs)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")
        return caught.exception

    def test_catalog_is_independent_of_shapes_and_persists(self):
        shapes_path = self.root / "native-shapes-v1.json"
        Shapes(self.root).save("Raincloud", deepcopy(SHAPE))
        shape_bytes = shapes_path.read_bytes()
        catalog = ShapeCatalog(self.root)

        self.assertEqual(catalog.path, self.root / FILENAME)
        self.assertEqual(catalog.lock_path, self.root / LOCK_FILENAME)
        self.assertEqual(catalog.list_all(), {})
        catalog.save(
            "Raincloud",
            {"category": "分布图", "favorite": True},
        )

        self.assertEqual(shapes_path.read_bytes(), shape_bytes)
        self.assertEqual(
            ShapeCatalog(self.root).list_all(),
            {
                "Raincloud": {
                    "category": "分布图",
                    "favorite": True,
                }
            },
        )
        self.assertEqual(
            json.loads(catalog.path.read_text(encoding="utf-8")),
            catalog.list_all(),
        )

    def test_catalog_reads_and_writes_independent_copies(self):
        catalog = ShapeCatalog(self.root)
        catalog.save("A", {"category": "流程", "favorite": False})

        listed = catalog.list_all()
        listed["A"]["favorite"] = True
        found = catalog.get("A")
        found["category"] = "被修改"
        self.assertEqual(
            catalog.list_all(),
            {"A": {"category": "流程", "favorite": False}},
        )
        self.assertIsNone(catalog.get("missing"))
        self.assertEqual(
            catalog.metadata("missing"),
            {"category": "", "favorite": False},
        )

    def test_catalog_update_favorite_rename_and_remove(self):
        catalog = ShapeCatalog(self.root)
        self.assertEqual(
            catalog.set_category("A", "  分布  "),
            {"category": "分布", "favorite": False},
        )
        self.assertEqual(
            catalog.set_favorite("A", True),
            {"category": "分布", "favorite": True},
        )
        self.assertEqual(
            catalog.toggle_favorite("A"),
            {"category": "分布", "favorite": False},
        )
        catalog.save("B", {"category": "流程", "favorite": True})

        self.assertChineseValueError(catalog.rename, "missing", "New")
        self.assertChineseValueError(catalog.rename, "A", "B")
        catalog.rename("A", "Renamed")
        self.assertEqual(
            set(catalog.list_all()),
            {"Renamed", "B"},
        )

        catalog.remove("Renamed")
        self.assertEqual(set(catalog.list_all()), {"B"})
        self.assertChineseValueError(catalog.remove, "Renamed")

    def test_catalog_rejects_invalid_input_before_creating_file(self):
        catalog = ShapeCatalog(self.root / "nested")
        valid = {"category": "分类", "favorite": True}
        for name in (None, "", "   ", "换行\n名称", 3):
            with self.subTest(name=name):
                self.assertChineseValueError(catalog.save, name, valid)
        invalid_records = [
            None,
            [],
            {},
            {"category": "分类"},
            {"category": "分类", "favorite": 1},
            {"category": 3, "favorite": False},
            {"category": "换行\n分类", "favorite": False},
            {"category": "x" * 81, "favorite": False},
            {"category": "分类", "favorite": False, "extra": True},
        ]
        for record in invalid_records:
            with self.subTest(record=record):
                self.assertChineseValueError(catalog.save, "A", record)
        self.assertFalse(catalog.path.exists())

    def test_catalog_rejects_corrupt_files_without_modifying_them(self):
        valid_record = {"category": "分类", "favorite": True}
        duplicate = (
            '{"A":{"category":"分类","favorite":true},'
            '"A":{"category":"其他","favorite":false}}'
        )
        cases = {
            "malformed": b'{"A":',
            "invalid-utf8": b"\xff\xfe",
            "wrong-root": b"[]",
            "duplicate": duplicate.encode("utf-8"),
            "missing-field": json.dumps(
                {"A": {"category": "分类"}}
            ).encode("utf-8"),
            "wrong-type": json.dumps(
                {"A": {"category": "分类", "favorite": 1}}
            ).encode("utf-8"),
            "unknown-field": json.dumps(
                {"A": dict(valid_record, code="print(1)")}
            ).encode("utf-8"),
        }
        for label, payload in cases.items():
            with self.subTest(label=label):
                folder = self.root / label
                folder.mkdir()
                target = folder / FILENAME
                target.write_bytes(payload)
                catalog = ShapeCatalog(folder)

                self.assertChineseValueError(catalog.list_all)
                self.assertChineseValueError(
                    catalog.save,
                    "B",
                    valid_record,
                )
                self.assertEqual(target.read_bytes(), payload)

    def test_catalog_lock_blocks_mutations_and_preserves_file(self):
        catalog = ShapeCatalog(self.root)
        catalog.save("A", {"category": "分类", "favorite": False})
        before = catalog.path.read_bytes()
        blocker = QLockFile(str(catalog.lock_path))
        self.assertTrue(blocker.tryLock(0))
        self.addCleanup(blocker.unlock)

        self.assertChineseOSError(
            catalog.save,
            "B",
            {"category": "", "favorite": True},
        )
        self.assertChineseOSError(catalog.toggle_favorite, "A")
        self.assertChineseOSError(catalog.rename, "A", "B")
        self.assertChineseOSError(catalog.remove, "A")
        self.assertEqual(catalog.path.read_bytes(), before)

        blocker.unlock()
        catalog.save("B", {"category": "", "favorite": True})
        self.assertEqual(set(catalog.list_all()), {"A", "B"})

    def test_catalog_atomic_commit_failure_preserves_existing_file(self):
        catalog = ShapeCatalog(self.root)
        catalog.save("A", {"category": "分类", "favorite": False})
        before = catalog.path.read_bytes()

        with patch("shape_catalog.QSaveFile", FailingSaveFile):
            self.assertChineseOSError(
                catalog.save,
                "B",
                {"category": "", "favorite": True},
            )

        self.assertEqual(catalog.path.read_bytes(), before)
        self.assertEqual(set(catalog.list_all()), {"A"})

    def test_invalid_catalog_directory_uses_chinese_oserror(self):
        target = self.root / "not-a-directory"
        target.write_text("content", encoding="utf-8")
        catalog = ShapeCatalog(target)

        self.assertChineseOSError(catalog.list_all)
        self.assertChineseOSError(
            catalog.save,
            "A",
            {"category": "", "favorite": False},
        )


class PureCatalogFunctionTests(unittest.TestCase):
    def setUp(self):
        self.metadata = {
            "Rain cloud": {"category": "分布", "favorite": True},
            "Flow chart": {"category": "Workflow", "favorite": False},
            "Plain": {"category": "", "favorite": False},
        }

    def test_category_and_favorite_updates_are_pure(self):
        original = deepcopy(self.metadata)

        categorized = set_category(self.metadata, "New", "  网络  ")
        favorited = set_favorite(categorized, "New", True)
        toggled = toggle_favorite(favorited, "New")

        self.assertEqual(self.metadata, original)
        self.assertNotIn("New", self.metadata)
        self.assertIn("New", categorized)
        self.assertEqual(
            categorized["New"],
            {"category": "网络", "favorite": False},
        )
        self.assertIsNot(categorized["Rain cloud"], self.metadata["Rain cloud"])
        self.assertTrue(favorited["New"]["favorite"])
        self.assertFalse(toggled["New"]["favorite"])
        self.assertEqual(
            metadata_for({}, "Missing"),
            {"category": "", "favorite": False},
        )
        with self.assertRaises(ValueError):
            metadata_for({"Broken": None}, "Broken")

    def test_filter_searches_name_and_category_and_combines_filters(self):
        names = list(self.metadata)

        self.assertEqual(
            filter_shapes(names, self.metadata, "rain"),
            ["Rain cloud"],
        )
        self.assertEqual(
            filter_shapes(names, self.metadata, "work flow"),
            ["Flow chart"],
        )
        self.assertEqual(
            filter_shapes(names, self.metadata, category="分布"),
            ["Rain cloud"],
        )
        self.assertEqual(
            filter_shapes(names, self.metadata, favorite=True),
            ["Rain cloud"],
        )
        self.assertEqual(
            filter_shapes(
                names,
                self.metadata,
                favorites_only=True,
            ),
            ["Rain cloud"],
        )
        self.assertEqual(
            filter_shapes(names, self.metadata, category=""),
            ["Plain"],
        )
        self.assertEqual(
            search_shapes(names, self.metadata, "flow", favorite=False),
            ["Flow chart"],
        )
        self.assertEqual(
            filter_shapes(names, self.metadata, "no match"),
            [],
        )

    def test_filter_rejects_invalid_inputs_without_mutation(self):
        original = deepcopy(self.metadata)
        with self.assertRaises(ValueError):
            filter_shapes("Rain cloud", self.metadata)
        with self.assertRaises(ValueError):
            filter_shapes(list(self.metadata), self.metadata, 3)
        with self.assertRaises(ValueError):
            filter_shapes(
                list(self.metadata),
                self.metadata,
                favorite=1,
            )
        with self.assertRaises(ValueError):
            filter_shapes(
                list(self.metadata),
                self.metadata,
                favorites_only=True,
                favorite=False,
            )
        self.assertEqual(self.metadata, original)


class ShapeTransferTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def assertChineseValueError(self, callback, *args, **kwargs):
        with self.assertRaises(ValueError) as caught:
            callback(*args, **kwargs)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")
        return caught.exception

    def assertChineseOSError(self, callback, *args, **kwargs):
        with self.assertRaises(OSError) as caught:
            callback(*args, **kwargs)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")
        return caught.exception

    def test_export_import_round_trip_is_independent(self):
        target = self.root / "nested" / "rain.json"
        document = export_shape(
            target,
            "Rain cloud",
            deepcopy(SHAPE),
            category="  分布  ",
            favorite=True,
        )

        self.assertEqual(document["format"], FORMAT)
        self.assertEqual(
            document["metadata"],
            {"category": "分布", "favorite": True},
        )
        imported = import_shape(target)
        self.assertEqual(
            imported,
            {
                "name": "Rain cloud",
                "metadata": {"category": "分布", "favorite": True},
                "shape": SHAPE,
            },
        )
        imported["shape"]["layers"]["0"].append("points")
        self.assertEqual(import_shape(target)["shape"], SHAPE)

    def test_invalid_shape_is_rejected_on_export_and_import(self):
        target = self.root / "shape.json"
        invalid = dict(SHAPE, rows=[])
        self.assertChineseValueError(
            export_shape,
            target,
            "A",
            invalid,
        )
        self.assertFalse(target.exists())

        payload = {
            "format": FORMAT,
            "name": "A",
            "metadata": {"category": "", "favorite": False},
            "shape": invalid,
        }
        target.write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )
        self.assertChineseValueError(import_shape, target)

    def test_import_rejects_nonfinite_numbers_and_duplicate_keys(self):
        nonfinite_cases = {
            "overflow": (
                '{"format":"figure-studio/shape/1","name":"A",'
                '"metadata":{"category":"","favorite":false},'
                '"shape":{"layers":{"0":["bar"]},'
                '"native":{"groups":{"0":{}}},"symbols":{"0":1e999}}}'
            ),
            "nan": (
                '{"format":"figure-studio/shape/1","name":"A",'
                '"metadata":{"category":"","favorite":false},'
                '"shape":{"layers":{"0":["bar"]},'
                '"native":{"groups":{"0":{}}},"symbols":{"0":NaN}}}'
            ),
            "infinity": (
                '{"format":"figure-studio/shape/1","name":"A",'
                '"metadata":{"category":"","favorite":false},'
                '"shape":{"layers":{"0":["bar"]},'
                '"native":{"groups":{"0":{}}},"symbols":{"0":Infinity}}}'
            ),
            "duplicate": (
                '{"format":"figure-studio/shape/1","name":"A",'
                '"name":"B","metadata":{"category":"","favorite":false},'
                '"shape":{"layers":{"0":["bar"]},'
                '"native":{"groups":{"0":{}}},"symbols":{}}}'
            ),
        }
        for label, text in nonfinite_cases.items():
            with self.subTest(label=label):
                target = self.root / f"{label}.json"
                target.write_text(text, encoding="utf-8")
                error = self.assertChineseValueError(import_shape, target)
                if label in ("overflow", "nan", "infinity"):
                    self.assertIn("非有限数", str(error))

        shape = deepcopy(SHAPE)
        shape["symbols"]["0"] = float("nan")
        error = self.assertChineseValueError(
            export_shape,
            self.root / "nan-export.json",
            "A",
            shape,
        )
        self.assertIn("非有限数", str(error))
        self.assertFalse((self.root / "nan-export.json").exists())

    def test_import_enforces_size_limit_before_parsing(self):
        target = self.root / "large.json"
        target.write_bytes(b"{" + b" " * MAX_BYTES + b"}")
        error = self.assertChineseValueError(import_shape, target)
        self.assertIn(str(MAX_BYTES), str(error))

        output = self.root / "large-export.json"
        error = self.assertChineseValueError(
            export_shape,
            output,
            "A" * MAX_BYTES,
            deepcopy(SHAPE),
        )
        self.assertIn(str(MAX_BYTES), str(error))
        self.assertFalse(output.exists())

    def test_import_rejects_wrong_format_or_extra_fields(self):
        base = {
            "format": FORMAT,
            "name": "A",
            "metadata": {"category": "", "favorite": False},
            "shape": deepcopy(SHAPE),
        }
        cases = {
            "wrong-format": dict(base, format="other/1"),
            "extra-field": dict(base, command="print(1)"),
            "missing-shape": {
                key: value for key, value in base.items() if key != "shape"
            },
            "wrong-metadata": dict(
                base,
                metadata={"category": "", "favorite": False, "x": 1},
            ),
        }
        for label, payload in cases.items():
            with self.subTest(label=label):
                target = self.root / f"{label}.json"
                target.write_text(
                    json.dumps(payload, ensure_ascii=False),
                    encoding="utf-8",
                )
                self.assertChineseValueError(import_shape, target)

    def test_import_never_executes_code_embedded_in_json_strings(self):
        marker = self.root / "executed.txt"
        code = (
            "__import__('pathlib').Path("
            + repr(str(marker))
            + ").write_text('bad', encoding='utf-8')"
        )
        payload = {
            "format": FORMAT,
            "name": code,
            "metadata": {"category": "", "favorite": False},
            "shape": deepcopy(SHAPE),
        }
        target = self.root / "code-string.json"
        target.write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )

        imported = import_shape(target)

        self.assertFalse(marker.exists())
        self.assertEqual(imported["name"], code)

    def test_export_rejects_non_json_objects_and_atomic_failure_keeps_old(self):
        shape = deepcopy(SHAPE)
        shape["symbols"]["0"] = object()
        target = self.root / "shape.json"
        self.assertChineseValueError(
            export_shape,
            target,
            "A",
            shape,
        )
        self.assertFalse(target.exists())

        export_shape(target, "A", deepcopy(SHAPE))
        before = target.read_bytes()
        with patch("shape_catalog.QSaveFile", FailingSaveFile):
            self.assertChineseOSError(
                export_shape,
                target,
                "B",
                deepcopy(SHAPE),
            )
        self.assertEqual(target.read_bytes(), before)
        self.assertEqual(import_shape(target)["name"], "A")


if __name__ == "__main__":
    unittest.main()
