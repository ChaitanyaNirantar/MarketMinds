import io
import json
from unittest.mock import patch
from urllib.error import HTTPError

from django.test import SimpleTestCase, override_settings

from api.rag import client


class FakeOpener:
    def __init__(self, response=None, error=None):
        self.response, self.error, self.requests = response, error, []

    def open(self, request, timeout=None):
        self.requests.append(request)
        if self.error:
            raise self.error
        result = self.response
        if result is None:
            count = len(json.loads(request.data)["text"])
            result = {"success": True, "result": {"data": [[3, 4]] * count}}
        return io.BytesIO(json.dumps(result).encode())


@override_settings(EMBED_PROVIDER="cloudflare", CLOUDFLARE_ACCOUNT_ID="a" * 32,
                   CLOUDFLARE_API_TOKEN="test-token-never-log", CLOUDFLARE_EMBED_MODEL="@cf/baai/bge-base-en-v1.5")
class EmbedProviderTests(SimpleTestCase):
    def call(self, opener, texts=None):
        with patch("api.rag.client.build_opener", return_value=opener):
            return client.embed(texts or ["business brief"])

    def test_fixed_host_authorization_batch_limit_and_normalization(self):
        opener = FakeOpener()
        self.assertEqual(self.call(opener, ["brief"] * 101), [[0.6, 0.8]] * 101)
        self.assertEqual([len(json.loads(req.data)["text"]) for req in opener.requests], [100, 1])
        req = opener.requests[0]
        self.assertEqual(req.full_url, "https://api.cloudflare.com/client/v4/accounts/" + "a" * 32 + "/ai/run/@cf/baai/bge-base-en-v1.5")
        self.assertEqual(req.get_header("Authorization"), "Bearer test-token-never-log")

    def test_bad_responses_do_not_escape_as_vectors(self):
        for result in [{}, [], {"success": False}, {"success": True, "result": {"data": []}},
                       {"success": True, "result": {"data": [[0, 0]]}},
                       {"success": True, "result": {"data": [[float("inf"), 1]]}}]:
            with self.subTest(result=result), self.assertRaises(client.AIError):
                self.call(FakeOpener(response=result))

    def test_provider_errors_hide_response_body_and_token(self):
        err = HTTPError("https://api.cloudflare.com", 401, "unauthorized", {}, io.BytesIO(b"test-token-never-log"))
        with self.assertRaises(client.AIError) as caught:
            self.call(FakeOpener(error=err))
        self.assertNotIn("test-token", str(caught.exception))

    @override_settings(CLOUDFLARE_ACCOUNT_ID="../../evil")
    def test_invalid_account_rejected_without_network(self):
        opener = FakeOpener()
        with self.assertRaises(client.AIError):
            self.call(opener)
        self.assertEqual(opener.requests, [])

    @override_settings(EMBED_PROVIDER="ollama")
    def test_local_provider_stays_local(self):
        with patch("api.rag.client.request", return_value={"embeddings": [[3, 4]]}) as request:
            self.assertEqual(client.embed(["brief"]), [[0.6, 0.8]])
        self.assertEqual(request.call_args.args[0], "/api/embed")
