import unittest

from shape_cache import Cache, fingerprint


class CacheTests(unittest.TestCase):
    def test_defaults_and_miss(self):
        cache = Cache()
        self.assertEqual(cache.limit, 32)
        self.assertEqual(cache.max_bytes, 33_554_432)
        self.assertIsNone(cache.get("missing"))
        self.assertEqual(len(cache), 0)

    def test_lru_evicts_least_recently_used_entry(self):
        cache = Cache(limit=2, max_bytes=100)
        cache.put("a", 1, 10)
        cache.put("b", 2, 10)
        self.assertEqual(cache.get("a"), 1)
        cache.put("c", 3, 10)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(len(cache), 2)
        self.assertEqual(cache.get("a"), 1)
        self.assertEqual(cache.get("c"), 3)

    def test_byte_limit_evicts_until_fit(self):
        cache = Cache(limit=10, max_bytes=10)
        cache.put("a", 1, 5)
        cache.put("b", 2, 4)
        cache.put("c", 3, 4)
        self.assertIsNone(cache.get("a"))
        self.assertEqual(cache.get("b"), 2)
        self.assertEqual(cache.get("c"), 3)

    def test_replace_recounts_and_oversized_value_is_not_cached(self):
        cache = Cache(limit=2, max_bytes=10)
        cache.put("a", 1, 8)
        cache.put("b", 2, 2)
        cache.put("b", 3, 1)
        cache.put("c", 4, 10)
        self.assertIsNone(cache.get("b"))
        self.assertEqual(cache.get("c"), 4)
        cache.put("huge", 5, 11)
        self.assertEqual(len(cache), 1)
        with self.assertRaises(ValueError):
            cache.put("bad", 0, -1)

    def test_clear_and_zero_limits(self):
        cache = Cache(limit=2, max_bytes=10)
        cache.put("a", 1, 10)
        cache.clear()
        self.assertIsNone(cache.get("a"))
        self.assertEqual(len(cache), 0)
        Cache(limit=0).put("a", 1, 0)
        Cache(max_bytes=0).put("a", 1, 1)
        with self.assertRaises(ValueError):
            Cache(limit=-1)

    def test_fingerprint_is_deterministic_json_sha256(self):
        first = {"了": 1, "b": [2, 3]}
        second = {"b": [2, 3], "了": 1}
        digest = fingerprint(first)
        self.assertEqual(digest, "0799bc600dedc3299ea4a5feb07ebbb9886df20878fb0e1cf773548b1d65cea3")
        self.assertEqual(digest, fingerprint(second))
        self.assertNotEqual(digest, fingerprint({"了": 2, "b": [2, 3]}))


if __name__ == "__main__":
    unittest.main()
