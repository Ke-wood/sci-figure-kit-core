import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from messages import Store


class MessageStoreTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "messages.sqlite3"

    @staticmethod
    def visible(rows):
        return [
            {
                "question": row["question"],
                "answer": row["answer"],
                "provider": row["provider"],
            }
            for row in rows
        ]

    def test_append_commits_and_survives_reopen(self):
        store = Store(self.path)
        store.append("project-a", "object-a", "provider-a", "question", "answer")

        reopened = Store(self.path)
        rows = reopened.read("project-a", "object-a")

        self.assertIsInstance(rows, list)
        self.assertEqual(len(rows), 1)
        self.assertIsInstance(rows[0], dict)
        self.assertEqual(
            self.visible(rows),
            [{"question": "question", "answer": "answer", "provider": "provider-a"}],
        )

    def test_project_scope_and_provider_are_isolated(self):
        store = Store(self.path)
        store.append("project-a", "object-a", "provider-a", "q1", "a1")
        store.append("project-a", "object-a", "provider-b", "q2", "a2")
        store.append("project-a", "object-b", "provider-a", "q3", "a3")
        store.append("project-b", "object-a", "provider-a", "q4", "a4")

        self.assertEqual(
            self.visible(store.read("project-a", "object-a")),
            [
                {"question": "q1", "answer": "a1", "provider": "provider-a"},
                {"question": "q2", "answer": "a2", "provider": "provider-b"},
            ],
        )
        self.assertEqual(
            self.visible(store.read("project-a", "object-a", "provider-a")),
            [{"question": "q1", "answer": "a1", "provider": "provider-a"}],
        )
        self.assertEqual(
            self.visible(store.read("project-a", "object-b")),
            [{"question": "q3", "answer": "a3", "provider": "provider-a"}],
        )
        self.assertEqual(
            self.visible(store.read("project-b", "object-a")),
            [{"question": "q4", "answer": "a4", "provider": "provider-a"}],
        )

    def test_interleaved_writes_read_in_time_order_with_latest_limit(self):
        store = Store(self.path)
        entries = [
            ("project-a", "object-a", "provider-b", "q1", "a1"),
            ("project-a", "other", "provider-a", "outside-1", "outside-1"),
            ("project-b", "object-a", "provider-a", "outside-2", "outside-2"),
            ("project-a", "object-a", "provider-a", "q2", "a2"),
            ("project-a", "object-a", "provider-b", "q3", "a3"),
            ("project-a", "other", "provider-a", "outside-3", "outside-3"),
            ("project-a", "object-a", "provider-a", "q4", "a4"),
            ("project-b", "object-a", "provider-b", "outside-4", "outside-4"),
            ("project-a", "object-a", "provider-b", "q5", "a5"),
        ]
        for entry in entries:
            store.append(*entry)

        self.assertEqual(
            self.visible(store.read("project-a", "object-a")),
            [
                {"question": "q1", "answer": "a1", "provider": "provider-b"},
                {"question": "q2", "answer": "a2", "provider": "provider-a"},
                {"question": "q3", "answer": "a3", "provider": "provider-b"},
                {"question": "q4", "answer": "a4", "provider": "provider-a"},
                {"question": "q5", "answer": "a5", "provider": "provider-b"},
            ],
        )
        self.assertEqual(
            self.visible(store.read("project-a", "object-a", limit=3)),
            [
                {"question": "q3", "answer": "a3", "provider": "provider-b"},
                {"question": "q4", "answer": "a4", "provider": "provider-a"},
                {"question": "q5", "answer": "a5", "provider": "provider-b"},
            ],
        )
        self.assertEqual(
            self.visible(
                store.read("project-a", "object-a", "provider-a", limit=2)
            ),
            [
                {"question": "q2", "answer": "a2", "provider": "provider-a"},
                {"question": "q4", "answer": "a4", "provider": "provider-a"},
            ],
        )

    def test_clear_removes_only_selected_project_and_scope_for_all_providers(self):
        store = Store(self.path)
        store.append("project-a", "object-a", "provider-a", "q1", "a1")
        store.append("project-a", "object-a", "provider-b", "q2", "a2")
        store.append("project-a", "object-b", "provider-a", "keep-scope", "keep")
        store.append("project-b", "object-a", "provider-a", "keep-project", "keep")

        store.clear("project-a", "object-a")

        reopened = Store(self.path)
        self.assertEqual(reopened.read("project-a", "object-a"), [])
        self.assertEqual(reopened.read("project-a", "object-a", "provider-a"), [])
        self.assertEqual(reopened.read("project-a", "object-a", "provider-b"), [])
        self.assertEqual(
            self.visible(reopened.read("project-a", "object-b")),
            [
                {
                    "question": "keep-scope",
                    "answer": "keep",
                    "provider": "provider-a",
                }
            ],
        )
        self.assertEqual(
            self.visible(reopened.read("project-b", "object-a")),
            [
                {
                    "question": "keep-project",
                    "answer": "keep",
                    "provider": "provider-a",
                }
            ],
        )


if __name__ == "__main__":
    unittest.main()
