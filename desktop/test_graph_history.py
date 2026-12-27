from copy import deepcopy
import unittest
from unittest.mock import patch


from graph_history import GraphHistory


class GraphHistoryTests(unittest.TestCase):
    def test_instances_are_independent_and_properties_are_bool(self):
        first = GraphHistory()
        second = GraphHistory()
        self.assertIs(type(first.can_undo), bool)
        self.assertIs(type(first.can_redo), bool)

        first.record({"style": "dot"}, {"style": "bar"})

        self.assertTrue(first.can_undo)
        self.assertFalse(first.can_redo)
        self.assertFalse(second.can_undo)
        self.assertFalse(second.can_redo)

    def test_only_tracked_fields_are_deep_copied_and_preserved(self):
        history = GraphHistory()
        before = {
            "id": "graph-1",
            "name": "Original",
            "style": {"view": "dot"},
            "points": True,
            "appearance": {"title": "A", "values": [1]},
            "source": "analysis-1",
        }
        after = deepcopy(before)
        after["name"] = "Renamed"
        after["style"]["view"] = "bar"
        after["points"] = False
        after["appearance"]["values"].append(2)
        after["source"] = "analysis-2"
        history.record(before, after)

        before["style"]["view"] = "changed"
        before["appearance"]["values"].append(99)
        after["appearance"]["values"].append(3)

        current = {
            "id": "graph-1",
            "name": "Current",
            "style": {"view": "bar"},
            "points": False,
            "appearance": {"title": "A", "values": [1, 2]},
            "source": "analysis-2",
            "extra": {"kept": True},
        }
        snapshot = deepcopy(current)
        undone = history.undo(current)

        self.assertIsNot(undone, current)
        self.assertEqual(current, snapshot)
        self.assertEqual(undone["style"], {"view": "dot"})
        self.assertIs(undone["points"], True)
        self.assertEqual(undone["appearance"], {"title": "A", "values": [1]})
        self.assertEqual(undone["name"], "Current")
        self.assertEqual(undone["source"], "analysis-2")
        self.assertEqual(undone["extra"], {"kept": True})

        undone["appearance"]["values"].append(100)
        redone = history.redo(undone)
        self.assertEqual(redone["style"], {"view": "bar"})
        self.assertIs(redone["points"], False)
        self.assertEqual(redone["appearance"], {"title": "A", "values": [1, 2]})
        self.assertEqual(redone["name"], "Current")
        self.assertEqual(redone["extra"], {"kept": True})

        unrelated = GraphHistory()
        unrelated.record(
            {"name": "one", "style": "dot", "points": True},
            {"name": "two", "style": "dot", "points": True},
        )
        self.assertFalse(unrelated.can_undo)

    def test_optional_appearance_is_restored_or_removed(self):
        history = GraphHistory()
        history.record({"style": "dot", "points": True},
                       {"style": "dot", "points": True, "appearance": {"theme": "mono"}})

        current = {"id": "g", "style": "dot", "points": True,
                   "appearance": {"theme": "mono"}}
        undone = history.undo(current)
        self.assertEqual(undone, {"id": "g", "style": "dot", "points": True})
        self.assertNotIn("appearance", undone)

        redone = history.redo(undone)
        self.assertEqual(redone["appearance"], {"theme": "mono"})
        self.assertEqual(redone["id"], "g")

    def test_empty_stacks_return_the_original_dictionary(self):
        history = GraphHistory()
        current = {"style": "dot", "points": True, "name": "same"}
        self.assertIs(history.undo(current), current)
        self.assertIs(history.redo(current), current)

    def test_history_keeps_only_the_latest_fifty_steps(self):
        history = GraphHistory()
        current = {"style": 0}
        for value in range(1, 52):
            after = {"style": value}
            history.record(current, after)
            current = after

        count = 0
        while history.can_undo:
            current = history.undo(current)
            count += 1
        self.assertEqual(count, 50)
        self.assertEqual(current["style"], 1)

        while history.can_redo:
            current = history.redo(current)
        self.assertEqual(current["style"], 51)

    def test_same_merge_key_merges_consecutively_within_half_a_second(self):
        history = GraphHistory()
        now = [10.0]
        with patch("graph_history.time.monotonic", side_effect=lambda: now[0]):
            history.record({"style": 0}, {"style": 1}, merge="style")
            now[0] = 10.2
            history.record({"style": 1}, {"style": 2}, merge="style")
            now[0] = 10.7
            history.record({"style": 2}, {"style": 3}, merge="style")
            now[0] = 11.21
            history.record({"style": 3}, {"style": 4}, merge="style")

        current = {"style": 4}
        current = history.undo(current)
        self.assertEqual(current["style"], 3)
        current = history.undo(current)
        self.assertEqual(current["style"], 0)
        self.assertFalse(history.can_undo)
        self.assertEqual(history.redo(current)["style"], 3)
        self.assertEqual(history.redo({"style": 3})["style"], 4)

    def test_merge_key_change_or_empty_key_starts_a_new_step(self):
        history = GraphHistory()
        now = [0.0]
        with patch("graph_history.time.monotonic", side_effect=lambda: now[0]):
            history.record({"style": 0}, {"style": 1}, merge="title")
            now[0] = 0.1
            history.record({"style": 1}, {"style": 2}, merge="points")
            now[0] = 0.2
            history.record({"style": 2}, {"style": 3}, merge="points")
            now[0] = 0.3
            history.record({"style": 3}, {"style": 4}, merge="")
            now[0] = 0.4
            history.record({"style": 4}, {"style": 5}, merge="")

        current = {"style": 5}
        for expected in (4, 3, 1, 0):
            current = history.undo(current)
            self.assertEqual(current["style"], expected)
        self.assertFalse(history.can_undo)

    def test_merge_to_original_state_leaves_no_noop_step(self):
        history = GraphHistory()
        with patch("graph_history.time.monotonic", side_effect=[0.0, 0.2]):
            history.record({"style": 0}, {"style": 1}, merge="style")
            history.record({"style": 1}, {"style": 0}, merge="style")
        self.assertFalse(history.can_undo)
        self.assertFalse(history.can_redo)

    def test_branching_clears_redo_but_ignored_changes_do_not(self):
        history = GraphHistory()
        history.record({"style": 0}, {"style": 1})
        history.record({"style": 1}, {"style": 2})
        undone = history.undo({"style": 2})
        self.assertEqual(undone["style"], 1)
        self.assertTrue(history.can_redo)

        history.record({"style": 1, "name": "a"}, {"style": 1, "name": "b"})
        self.assertTrue(history.can_redo)

        history.record({"style": 1}, {"style": 3})
        self.assertFalse(history.can_redo)
        current = {"style": 3}
        self.assertIs(history.redo(current), current)
        self.assertEqual(history.undo(current)["style"], 1)
        self.assertEqual(history.undo({"style": 1})["style"], 0)


if __name__ == "__main__":
    unittest.main()
