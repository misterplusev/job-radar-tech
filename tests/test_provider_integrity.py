from unittest import TestCase
from unittest.mock import Mock, patch

import requests

from jobradar.providers import build_providers, base
from jobradar.observations import PartialBoard


class ProviderIntegrity(TestCase):
    def test_duplicate_id_or_url_never_certifies_inventory(self):
        for source, title, link in [("greenhouse","title","absolute_url"), ("lever","text","hostedUrl")]:
            provider = build_providers({source: ["x"]})[0]
            row = {title:"Engineer", link:"https://example.org/job/1", "id":1}
            for other in (dict(row, id=2), {**row, link:"https://example.org/job/2"}):
                body = [row, other]
                if source == "greenhouse":
                    body = {"jobs":body, "meta":{"total":2}}
                with patch("jobradar.providers."+source+".http_get") as get:
                    get.return_value.json.return_value = body
                    with self.assertRaises(PartialBoard) as result:
                        provider.fetch("test")
                    self.assertEqual(len(result.exception.jobs), 1)
                    self.assertEqual(result.exception.rejected, 1)

    def test_bad_registry_shape_is_rejected(self):
        for slugs in ("example", ["X","x"], ["x "]):
            with self.assertRaises(ValueError):
                build_providers({"greenhouse": slugs})

    def test_refusal_and_long_cooldown_end_the_attempt(self):
        for status, headers in [(403, {}), (429, {"Retry-After":"90"})]:
            reply = requests.Response()
            reply.status_code, reply.headers = status, headers
            with patch.object(base.requests, "get", return_value=reply) as call, patch.object(base.time, "sleep") as wait:
                with self.assertRaises(requests.HTTPError):
                    base.http_get("https://example.org")
                call.assert_called_once()
                wait.assert_not_called()

    def test_short_cooldown_respected_and_headers_kept(self):
        reply = requests.Response()
        reply.status_code, reply.headers = 503, {"Retry-After":"5"}
        with patch.object(base.requests, "get", side_effect=[reply,Mock()]) as call, patch.object(base.time, "sleep") as wait:
            base.http_get("https://example.org",headers={"Accept":"application/json"})
            wait.assert_called_once_with(5)
            self.assertEqual(call.call_args_list[1].kwargs["headers"]["Accept"], "application/json")
