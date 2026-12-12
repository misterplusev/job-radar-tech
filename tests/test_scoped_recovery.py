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

    def test_amazon_requires_both_complete_queries_and_known_ownership(self):
        one, two = ("amazon","robotics"), ("amazon","autonomy")
        group = {one,two}
        prior = {"old":dict(is_active=True,origin=one),"other":dict(is_active=True,origin=two)}
        self.assertEqual(closure_candidates(prior, {"other"}, group, group, group), {"old"})
        self.assertFalse(closure_candidates(prior, set(), group, {one}, group))
        self.assertFalse(closure_candidates(prior, set(), {one}, group, group))
        prior["unknown"] = dict(is_active=True, origin=None)
        self.assertFalse(closure_candidates(prior, set(), group, group, group))
