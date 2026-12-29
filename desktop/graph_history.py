"""Undo and redo history for editable graph fields."""
from copy import deepcopy
import time


FIELDS = ("style", "points", "appearance", "extensions")
LIMIT = 50
MERGE_SECONDS = 0.5


def _snapshot(graph):
    return {key: deepcopy(graph[key]) for key in FIELDS if key in graph}


class _Step:
    __slots__ = ("before", "after", "merge", "at")

    def __init__(self, before, after, merge, at):
        self.before = before
        self.after = after
        self.merge = merge
        self.at = at


class GraphHistory:
    def __init__(self):
        self._undo = []
        self._redo = []

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    def record(self, before, after, merge=None):
        old = _snapshot(before)
        new = _snapshot(after)
        if old == new:
            return
        now = time.monotonic()
        if (self._undo and not self._redo and merge
                and self._undo[-1].merge == merge
                and 0 <= now - self._undo[-1].at <= MERGE_SECONDS):
            step = self._undo[-1]
            step.after = new
            step.at = now
            if step.before == step.after:
                self._undo.pop()
            return
        self._undo.append(_Step(old, new, merge, now))
        if len(self._undo) > LIMIT:
            del self._undo[0]
        self._redo.clear()

    def undo(self, current):
        if not self._undo:
            return current
        step = self._undo.pop()
        self._redo.append(step)
        return self._apply(current, step.before)

    def redo(self, current):
        if not self._redo:
            return current
        step = self._redo.pop()
        self._undo.append(step)
        return self._apply(current, step.after)

    @staticmethod
    def _apply(current, saved):
        result = dict(current)
        changed = False
        for key in FIELDS:
            if key in saved:
                if key not in result or result[key] != saved[key]:
                    result[key] = deepcopy(saved[key])
                    changed = True
            elif key in result:
                del result[key]
                changed = True
        return result if changed else current
