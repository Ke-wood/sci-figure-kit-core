"""In-memory LRU cache for reusable shape gallery thumbnails."""

from collections import OrderedDict
import hashlib
import json


DEFAULT_LIMIT = 32
DEFAULT_MAX_BYTES = 33_554_432


class Cache:
    def __init__(self, limit=DEFAULT_LIMIT, max_bytes=DEFAULT_MAX_BYTES):
        if limit < 0 or max_bytes < 0:
            raise ValueError("limit and max_bytes must be non-negative")
        self.limit = limit
        self.max_bytes = max_bytes
        self._items = OrderedDict()
        self._bytes = 0

    def get(self, key):
        entry = self._items.pop(key, None)
        if entry is None:
            return None
        self._items[key] = entry
        return entry[0]

    def put(self, key, value, size):
        if size < 0:
            raise ValueError("size must be non-negative")
        old = self._items.pop(key, None)
        if old is not None:
            self._bytes -= old[1]
        if self.limit == 0 or size > self.max_bytes:
            return
        self._items[key] = (value, size)
        self._bytes += size
        while len(self._items) > self.limit or self._bytes > self.max_bytes:
            _, (_, evicted_size) = self._items.popitem(last=False)
            self._bytes -= evicted_size

    def clear(self):
        self._items.clear()
        self._bytes = 0

    def __len__(self):
        return len(self._items)


def fingerprint(payload):
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
