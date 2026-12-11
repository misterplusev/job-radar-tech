import unittest
from jobradar.publish import closure_candidates


class ScopeTests(unittest.TestCase):
    def test_only_missing_from_verified_provider(self):
        source = ("ashby", "one")
        existing = {key: dict(is_active=key != "closed", origin=source) for key in ("a", "b", "closed")}
        self.assertEqual(closure_candidates(existing, {"b"}, {source}, {source}), {"a"})
        self.assertFalse(closure_candidates(existing, {}, {source}, set()))
        self.assertFalse(closure_candidates(existing, {}, {source, ("ashby", "two")}, {source}))

    def test_unknown_and_shared_ownership_remain_open(self):
        source = ("greenhouse", "a")
        for prior in [None, ("greenhouse", "b"), ("greenhouse", None)]:
            existing = {"a": dict(is_active=True, origin=prior)}
            self.assertFalse(closure_candidates(existing, set(), {source}, {source}))
