import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import QLockFile

from style_library import FILENAME, StyleLibrary


STYLE = {
    "view": "box",
    "theme": "color",
    "title": "",
    "font": 110,
    "stroke": 100,
    "marker": 90,
    "grid": True,
}

ALLOWED_FINE = {
    "colors": {"A": "#112233"},
    "symbols": {
        "": {
            "shape": "circle",
            "fill": "#112233",
            "edge": "none",
            "width": 2,
            "alpha": 90,
        }
    },
    "width": 120,
    "cap": 3,
    "line": "dashed",
    "ink": "#445566",
    "opacity": 25,
    "publication": {"dpi":600},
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


class StyleLibraryTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def assertChineseValueError(self, callback, *args):
        with self.assertRaises(ValueError) as caught:
            callback(*args)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")
        return caught.exception

    def assertChineseOSError(self, callback, *args):
        with self.assertRaises(OSError) as caught:
            callback(*args)
        self.assertRegex(str(caught.exception), r"[\u4e00-\u9fff]")
        return caught.exception

    def test_missing_file_is_empty_and_saves_across_instances(self):
        folder = self.root / "nested" / "styles"
        library = StyleLibrary(folder)

        self.assertEqual(library.path, folder / FILENAME)
        self.assertEqual(library.list_all(), {})

        library.save("中文样式", deepcopy(STYLE))
        other = StyleLibrary(folder)
        other.save("second", dict(STYLE, font=120))

        stored = library.list_all()
        self.assertEqual(set(stored), {"中文样式", "second"})
        self.assertEqual(stored["中文样式"], STYLE)
        self.assertEqual(stored["second"]["font"], 120)
        self.assertEqual(
            json.loads(library.path.read_text(encoding="utf-8")),
            stored,
        )

    def test_list_all_returns_independent_copy(self):
        library = StyleLibrary(self.root)
        library.save("paper", deepcopy(STYLE))

        result = library.list_all()
        result["paper"]["title"] = "被修改"
        result["extra"] = {}

        self.assertEqual(library.list_all(), {"paper": STYLE})

    def test_accepts_all_declared_fine_fields(self):
        library = StyleLibrary(self.root)
        style = dict(STYLE, fine=deepcopy(ALLOWED_FINE))

        library.save("all-fine", style)

        self.assertEqual(library.list_all()["all-fine"], style)

    def test_rejects_invalid_names_and_styles_without_creating_file(self):
        library = StyleLibrary(self.root / "styles")
        invalid_styles = [
            None,
            [],
            dict(STYLE, title="不应保存"),
            dict(STYLE, font=40),
            dict(STYLE, extra=True),
            dict(STYLE, fine=None),
            dict(STYLE, fine={"axes": {}}),
            dict(STYLE, fine={"moves": {}}),
            dict(STYLE, fine={"posthoc": True}),
            dict(STYLE, fine={"rise": 1}),
            dict(STYLE, fine={"spacing": 1}),
            dict(STYLE, fine={"offset": 1}),
            dict(STYLE, fine={"unknown": 1}),
            dict(STYLE, fine={"publication": object()}),
            dict(STYLE, fine={"publication": True}),
        ]
        for style in invalid_styles:
            with self.subTest(style=style):
                self.assertChineseValueError(library.save, "样式", style)
        for name in (None, "", "   ", "换行\n名称", 3):
            with self.subTest(name=name):
                self.assertChineseValueError(library.save, name, deepcopy(STYLE))
        self.assertFalse(library.path.exists())

    def test_duplicate_save_is_rejected_without_overwrite(self):
        library = StyleLibrary(self.root)
        library.save("paper", deepcopy(STYLE))
        before = library.path.read_bytes()

        self.assertChineseValueError(
            library.save,
            "paper",
            dict(STYLE, font=120),
        )

        self.assertEqual(library.path.read_bytes(), before)
        self.assertEqual(library.list_all(), {"paper": STYLE})

    def test_rename_preserves_data_and_never_overwrites(self):
        library = StyleLibrary(self.root)
        first = dict(STYLE, theme="muted")
        second = dict(STYLE, theme="mono")
        library.save("first", first)
        library.save("second", second)

        self.assertChineseValueError(library.rename, "missing", "new")
        self.assertChineseValueError(library.rename, "first", "second")
        self.assertEqual(library.list_all(), {"first": first, "second": second})

        library.rename("first", "renamed")
        self.assertEqual(
            library.list_all(),
            {"renamed": first, "second": second},
        )

        self.assertChineseValueError(library.rename, "renamed", "renamed")
        self.assertEqual(
            library.list_all(),
            {"renamed": first, "second": second},
        )

    def test_remove_rejects_missing_and_persists_deletion(self):
        library = StyleLibrary(self.root)
        self.assertChineseValueError(library.remove, "missing")
        library.save("one", deepcopy(STYLE))
        library.save("two", dict(STYLE, font=120))

        library.remove("one")

        self.assertEqual(library.list_all(), {"two": dict(STYLE, font=120)})
        self.assertChineseValueError(library.remove, "one")

    def test_corrupt_files_are_rejected_and_kept_unchanged(self):
        valid_duplicate = (
            '{"A":' + json.dumps(STYLE)
            + ',"A":' + json.dumps(dict(STYLE, font=120)) + "}"
        )
        cases = {
            "malformed": b'{"A":',
            "invalid-utf8": b"\xff\xfe",
            "wrong-root": b"[]",
            "duplicate-names": valid_duplicate.encode("utf-8"),
            "nonempty-title": json.dumps(
                {"A": dict(STYLE, title="标题")},
                ensure_ascii=False,
            ).encode("utf-8"),
            "forbidden-fine": json.dumps(
                {"A": dict(STYLE, fine={"axes": {}})},
                ensure_ascii=False,
            ).encode("utf-8"),
        }
        for label, payload in cases.items():
            with self.subTest(label=label):
                folder = self.root / label
                folder.mkdir()
                target = folder / FILENAME
                target.write_bytes(payload)
                library = StyleLibrary(folder)

                self.assertChineseValueError(library.list_all)
                self.assertChineseValueError(library.save, "B", deepcopy(STYLE))
                self.assertChineseValueError(library.rename, "A", "B")
                self.assertChineseValueError(library.remove, "A")
                self.assertEqual(target.read_bytes(), payload)

    def test_existing_lock_blocks_mutations_and_preserves_file(self):
        library = StyleLibrary(self.root)
        library.save("paper", deepcopy(STYLE))
        before = library.path.read_bytes()
        blocker = QLockFile(str(library.lock_path))
        self.assertTrue(blocker.tryLock(0))
        self.addCleanup(blocker.unlock)

        self.assertChineseOSError(library.save, "other", dict(STYLE, font=120))
        self.assertChineseOSError(library.rename, "paper", "renamed")
        self.assertChineseOSError(library.remove, "paper")

        self.assertEqual(library.path.read_bytes(), before)
        blocker.unlock()
        library.save("other", dict(STYLE, font=120))
        self.assertEqual(set(library.list_all()), {"paper", "other"})

    def test_atomic_commit_failure_preserves_existing_file(self):
        library = StyleLibrary(self.root)
        library.save("paper", deepcopy(STYLE))
        before = library.path.read_bytes()

        with patch("style_library.QSaveFile", FailingSaveFile):
            self.assertChineseOSError(
                library.save,
                "other",
                dict(STYLE, font=120),
            )

        self.assertEqual(library.path.read_bytes(), before)
        self.assertEqual(library.list_all(), {"paper": STYLE})

    def test_invalid_library_directory_uses_chinese_oserror(self):
        target = self.root / "not-a-directory"
        target.write_text("content", encoding="utf-8")
        library = StyleLibrary(target)

        self.assertChineseOSError(library.list_all)
        self.assertChineseOSError(library.save, "paper", deepcopy(STYLE))


if __name__ == "__main__":
    unittest.main()
