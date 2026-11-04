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
        self.assertEqual(sha, "b5d4045c3f466fa91fe2cc6abe79232a1a57cdf104f7a26e716e0a1e2789df78")

    def test_missing_returns_none(self):
        self.assertIsNone(cache.load_cache("PMC999"))

if __name__ == "__main__":
    unittest.main(verbosity=2)
