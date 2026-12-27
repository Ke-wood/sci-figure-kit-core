import json
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from receipts import FILES, pack, restore


REQUEST = {
    "rows": [["1", "2"]],
    "plan": {"method": "test"},
    "source_name": "A",
}
SOURCE = "source-1"


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "source"
        self.root.mkdir()
        self.request = deepcopy(REQUEST)
        self.files = {}

        for name in FILES:
            relative = Path(name)
            self.assertFalse(relative.is_absolute())
            self.assertNotIn("..", relative.parts)
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            if name == "request.json":
                data = json.dumps(self.request, ensure_ascii=False).encode("utf-8")
            else:
                data = f"{name}: 普通文本\r\nsecond line\n".encode("utf-8")
            target.write_bytes(data)
            self.files[relative] = data

        self.assertIn(Path("request.json"), self.files)
        self.record = pack(self.root, SOURCE)

    def assert_byte_exact(self, dest):
        restored = {
            path.relative_to(dest): path.read_bytes()
            for path in dest.rglob("*")
            if path.is_file()
        }
        self.assertEqual(restored, self.files)

    def test_restores_all_files_byte_for_byte(self):
        dest = self.base / "restored"
        dest.mkdir()

        restore(self.record, deepcopy(self.request), SOURCE, dest)

        self.assert_byte_exact(dest)

    def test_rejects_source_change(self):
        dest = self.base / "source-change"
        dest.mkdir()

        with self.assertRaises(ValueError):
            restore(self.record, deepcopy(self.request), "source-2", dest)

    def test_rejects_rows_change(self):
        dest = self.base / "rows-change"
        dest.mkdir()
        changed = deepcopy(self.request)
        changed["rows"] = [["1", "3"]]

        with self.assertRaises(ValueError):
            restore(self.record, changed, SOURCE, dest)

    def test_rejects_plan_change(self):
        dest = self.base / "plan-change"
        dest.mkdir()
        changed = deepcopy(self.request)
        changed["plan"]["method"] = "other"

        with self.assertRaises(ValueError):
            restore(self.record, changed, SOURCE, dest)

    def test_rejects_modified_record_sha256(self):
        dest = self.base / "tampered"
        dest.mkdir()
        tampered = deepcopy(self.record)
        digest = tampered["sha256"]
        tampered["sha256"] = ("0" if digest[0] != "0" else "1") + digest[1:]

        with self.assertRaises(ValueError):
            restore(tampered, deepcopy(self.request), SOURCE, dest)

    def test_allows_source_name_rename(self):
        dest = self.base / "renamed"
        dest.mkdir()
        renamed = deepcopy(self.request)
        renamed["source_name"] = "B"

        restore(self.record, renamed, SOURCE, dest)

        self.assert_byte_exact(dest)

    def test_restore_writes_only_inside_destination(self):
        dest = self.base / "safe" / "restored"
        dest.mkdir(parents=True)
        before = {
            path.relative_to(self.base)
            for path in self.base.rglob("*")
            if path.is_file()
        }

        restore(self.record, deepcopy(self.request), SOURCE, dest)

        after = {
            path.relative_to(self.base)
            for path in self.base.rglob("*")
            if path.is_file()
        }
        expected = {Path("safe") / "restored" / Path(name) for name in FILES}
        self.assertEqual(after - before, expected)
        self.assert_byte_exact(dest)


if __name__ == "__main__":
    unittest.main()
