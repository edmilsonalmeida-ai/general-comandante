"""Offline synthetic tests against the unmodified GENERAL local ancestor gate."""
import unittest

from experimentos.general26.rastro01 import containment26 as m


class Containment(unittest.TestCase):
    def test_two_worlds_same_aggregate_different_dependency(self):
        for redundant in (False, True):
            base = m._world(redundant)
            self.assertEqual(len(base), 6)
            self.assertEqual([sum(bool(g.flags & mask) for g in base)
                              for mask in (31, 16, 3, 8, 4)], [6, 5, 5, 1, 0])
            excess = [g.flags for g in base if g.who != m._SELF
                      and g.bits & ~m.store.acl.ANCESTOR_READ]
            self.assertEqual(excess, [3, 16, 25])
            self.assertEqual(m._allow_union(base), m._READ | m._CREATE)
            after = m._split_explicit(base)
            self.assertEqual(m._allow_union(after), m._READ | (m._CREATE if redundant else 0))
            self.assertEqual(after[2:], base[1:])
            self.assertEqual(m._allow_union(after) & ~m._allow_union(base), 0)

    def test_deny_overlay_cannot_clear_structural_veto(self):
        base = m._world(False)
        self.assertTrue(m._veto(base))
        self.assertTrue(m._veto(base, add_denies=True))
        self.assertTrue(m._veto((base[0],), add_denies=True))
        self.assertTrue(m._veto((base[1],), add_denies=True))

    def test_split_clears_only_explicit_root_veto(self):
        split = m._split_explicit(m._world(False))
        self.assertFalse(m._veto(split[:2]))
        self.assertTrue(m._veto(split[2:3]))
        self.assertTrue(m._veto(split))
        with self.assertRaises(ValueError):
            m._split_explicit(split[2:])

    def test_same_future_inheritance_does_not_clear_legacy_path(self):
        for redundant in (False, True):
            before = m._world(redundant)
            after = m._split_explicit(before)
            for _ in range(4):
                new_file = m._child(after, directory=False)
                self.assertEqual(new_file, m._child(before, directory=False))
                self.assertTrue(m._veto(new_file))
                before = m._child(before, directory=True)
                after = m._child(after, directory=True)
                self.assertEqual(after, before)
                self.assertTrue(m._veto(after))
                self.assertFalse(any(g.who == m._LEAF for g in after))

    def test_inherit_only_is_not_effective_on_folder_but_reaches_file(self):
        grants = m._world(False)[-1:]
        folder = m._child(grants, directory=True)
        self.assertFalse(m._veto(grants))
        self.assertFalse(m._veto(folder))
        self.assertTrue(m._veto(m._child(folder, directory=False)))
        with self.assertRaises(ValueError):
            m._child((grants[0]._replace(flags=7),), directory=True)

    def test_fixed_scope_never_grants_authority(self):
        result = m.study()
        self.assertEqual(result["status"], "SYNTHETIC_COUNTEREXAMPLES_ONLY")
        for key in ("host_observed", "effective_access_verified", "repair_authorized",
                    "custody_match", "pilot_ready"):
            self.assertIs(result[key], False)
        for key in ("writes", "provider_calls"):
            self.assertEqual(result[key], 0)
        for key in ("original_veto", "deny_overlay_veto", "split_veto",
                    "inherited_leaf_alone_veto", "new_folder_projection_equal",
                    "new_file_projection_equal", "cache_folder_veto", "legacy_file_veto",
                    "group_dependent_loses_create", "redundant_grant_preserves_create"):
            self.assertIs(result[key], True)
        with self.assertRaises(TypeError):
            m.study({})


if __name__ == "__main__":
    unittest.main()
