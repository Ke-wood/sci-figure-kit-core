import json
import unittest
from unittest.mock import patch
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory

from projects import Conflict, atomic, read_project, write_project


BASE_DATA = {
    "rows": [["A", "1"], ["A", "2"]],
    "error": "SD",
    "points": True,
    "draft": "草稿",
}


class ProjectTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def sample(self, draft="草稿"):
        data = deepcopy(BASE_DATA)
        data["draft"] = draft
        return data

    @patch("projects.sys")
    @patch("projects.QSaveFile")
    def test_retry_commit_checks_original(self, factory, platform):
        platform.platform = "win32"
        path = self.root / "target"
        path.write_bytes(b"old")
        out = factory.return_value
        out.write.return_value = 3
        out.commit.side_effect = [False, True]
        atomic(path,b"new",b"old")
        self.assertEqual(out.commit.call_count,2)
        out.commit.side_effect = [False, True]
        with patch("projects.time.sleep",side_effect=lambda _:path.write_bytes(b"ext")):
            with self.assertRaises(Conflict):
                atomic(path,b"new",b"old")
        self.assertEqual(out.commit.call_count,3)
        self.assertEqual(path.read_bytes(),b"ext")
        out.commit.side_effect = [False]*4
        with self.assertRaises(OSError):
            atomic(path,b"new",b"ext")
        self.assertEqual(out.commit.call_count,7)

    def test_create_then_reopen(self):
        folder = self.root / "nested" / "project"
        data = self.sample()

        revision = write_project(folder, data, None)

        reopened_data, reopened_revision = read_project(folder)
        self.assertIsInstance(revision, str)
        self.assertTrue(revision)
        self.assertEqual(reopened_revision, revision)
        self.assertEqual(reopened_data, data)

    def test_same_name_in_different_folders_is_independent(self):
        left = self.root / "left" / "project"
        right = self.root / "right" / "project"
        left_data = self.sample("左稿")
        right_data = self.sample("右稿")

        left_revision = write_project(left, left_data, None)
        right_revision = write_project(right, right_data, None)

        self.assertEqual(read_project(left), (left_data, left_revision))
        self.assertEqual(read_project(right), (right_data, right_revision))

    def test_stale_revision_and_duplicate_create_leave_project_unchanged(self):
        folder = self.root / "project"
        first_revision = write_project(folder, self.sample("初稿"), None)
        current_data = self.sample("已保存")
        current_revision = write_project(folder, current_data, first_revision)
        rejected_data = self.sample("冲突稿")

        with self.assertRaises(Conflict):
            write_project(folder, rejected_data, first_revision)
        self.assertEqual(
            read_project(folder),
            (current_data, current_revision),
        )

        with self.assertRaises(Conflict):
            write_project(folder, rejected_data, None)
        self.assertEqual(
            read_project(folder),
            (current_data, current_revision),
        )

    def test_second_save_keeps_previous_version_in_history(self):
        folder = self.root / "project"
        previous_data = self.sample("旧稿")
        current_data = self.sample("新稿")
        previous_revision = write_project(folder, previous_data, None)

        write_project(folder, current_data, previous_revision)

        history_files = list((folder / "history").glob("*.json"))
        self.assertEqual(len(history_files), 1)
        snapshot = json.loads(history_files[0].read_text(encoding="utf-8"))
        stored = snapshot.get("data") if isinstance(snapshot, dict) and "data" in snapshot else snapshot
        self.assertEqual(stored, previous_data)

    def test_invalid_error_raises_value_error(self):
        invalid = self.sample()
        invalid["error"] = "invalid"

        with self.assertRaises(ValueError):
            write_project(self.root / "invalid", invalid, None)


if __name__ == "__main__":
    unittest.main()
