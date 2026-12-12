import json
import unittest
from pathlib import Path
from jobradar.providers import build_providers


class Inventory(unittest.TestCase):
    def test_each_scheduled_target_instantiates_once(self):
        targets=json.loads((Path(__file__).resolve().parents[1]/"config/targets.json").read_text())
        providers=build_providers(targets)
        self.assertEqual(len(providers), 16)
        self.assertEqual(len(providers),len({(p.source,p.provider_slug) for p in providers}))

    def test_invalid_groups_and_identities_fail_loudly(self):
        for config in ({"unknown":["x"]},{"greenhouse":["x","x"]},{"ashby":[""]}):
            with self.assertRaises(ValueError):
                build_providers(config)
        self.assertEqual(build_providers({"_manual":["not scheduled"]}), [])
