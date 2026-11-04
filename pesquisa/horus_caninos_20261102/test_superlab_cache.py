"""Teste do cache local SUPERLAB (sem rede)."""
import tempfile
import unittest
from pathlib import Path
import superlab_cache as cache

class CacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cache.CACHE_DIR = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_store_and_load_roundtrip(self):
        pmcid = "PMC123"
        raw = b"<article>test</article>"
        sha = cache.store_cache(pmcid, raw)
        self.assertTrue(cache.is_cached(pmcid))
        loaded = cache.load_cache(pmcid)
        self.assertEqual(loaded, raw)
        self.assertEqual(sha, "500e82f587225dd98a78643f9d0da6091fc851010d06afacc15f0e3e532d8e45")

    def test_missing_returns_none(self):
        self.assertIsNone(cache.load_cache("PMC999"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
