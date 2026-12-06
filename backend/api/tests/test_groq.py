"""Groq chat provider. Network is mocked; checks request shape, schema conversion, errors and key safety."""
import io
import json
from unittest.mock import patch
from urllib.error import HTTPError

from django.test import SimpleTestCase, override_settings

from api.rag import client
from api.rag.schemas import Answer, ContentAnswer

KEY = "gsk_test_secret_key_123"


class FakeOpener:
    def __init__(self, body=None, error=None):
        self.body, self.error, self.request = body, error, None

    def open(self, req, timeout=None):
        self.request = req
        if self.error:
            raise self.error
        return io.BytesIO(json.dumps(self.body).encode())


def reply(content, finish="stop"):
    return {"choices": [{"message": {"content": content}, "finish_reason": finish}]}


@override_settings(AI_CHAT_PROVIDER="groq", GROQ_API_KEY=KEY, GROQ_CHAT_MODEL="openai/gpt-oss-120b")
class GroqTests(SimpleTestCase):
    def call(self, opener, schema=None):
        with patch("api.rag.client.build_opener", return_value=opener):
            return client.chat([{"role": "user", "content": "hi"}], schema or ContentAnswer.model_json_schema())

    def test_request_uses_fixed_host_key_and_strict_schema(self):
        opener = FakeOpener(reply('{"ok": true}'))
        self.assertEqual(self.call(opener), '{"ok": true}')
        req = opener.request
        self.assertEqual(req.full_url, "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(req.get_header("Authorization"), f"Bearer {KEY}")
        self.assertNotIn("urllib", req.get_header("User-agent"))  # Groq blocks the default Python agent
        body = json.loads(req.data)
        fmt = body["response_format"]
        self.assertEqual((fmt["type"], fmt["json_schema"]["strict"]), ("json_schema", True))
        self.assertEqual(body["reasoning_effort"], "low")

        def walk(node):
            if isinstance(node, dict):
                if "properties" in node:
                    self.assertFalse(node["additionalProperties"])
                    self.assertEqual(sorted(node["required"]), sorted(node["properties"]))
                self.assertFalse({"minLength", "maxLength", "pattern", "minItems", "maxItems"} & set(node))
                for v in node.values():
                    walk(v)
            elif isinstance(node, list):
                for v in node:
                    walk(v)
        walk(fmt["json_schema"]["schema"])
        self.assertEqual(client.chat_model_name(), "groq:openai/gpt-oss-120b")

    def test_errors_are_clear_and_never_leak_the_key(self):
        cases = {401: "API key", 429: "rate limit", 404: "unavailable", 400: "required format", 500: "unavailable"}
        for code, words in cases.items():
            with self.subTest(code):
                err = HTTPError(client.GROQ_URL, code, "x", {}, io.BytesIO(KEY.encode()))
                with self.assertRaises(client.AIError) as ctx:
                    self.call(FakeOpener(error=err), Answer.model_json_schema())
                self.assertIn(words, str(ctx.exception))
                self.assertNotIn(KEY, str(ctx.exception))

    def test_truncated_and_empty_answers_fail(self):
        with self.assertRaises(client.AIError):
            self.call(FakeOpener(reply("{", finish="length")))
        with self.assertRaises(client.AIError):
            self.call(FakeOpener({"choices": []}))

    @override_settings(GROQ_API_KEY="")
    def test_missing_key_explains_setup(self):
        with self.assertRaises(client.AIError) as ctx:
            self.call(FakeOpener(reply("{}")))
        self.assertIn("GROQ_API_KEY", str(ctx.exception))

    @override_settings(AI_CHAT_PROVIDER="ollama")
    def test_default_provider_stays_local(self):
        self.assertEqual(client.chat_model_name(), "qwen3:4b")
        with patch("api.rag.client.request", return_value={"done": True, "message": {"content": "{}"}}) as local:
            self.assertEqual(client.chat([], {}), "{}")
        self.assertEqual(local.call_args[0][0], "/api/chat")

    def test_strict_schema_keeps_fields_named_like_keywords(self):
        # Regression: "title" is both a JSON-schema keyword (dropped) and an Idea field (must stay required).
        schema = client.strict_schema(Answer.model_json_schema())
        idea = schema["$defs"]["Idea"]
        self.assertIn("title", idea["properties"])
        self.assertIn("title", idea["required"])
        self.assertNotIn("title", schema)  # the model-level label is still dropped
        post = client.strict_schema(ContentAnswer.model_json_schema())["$defs"]["Post"]
        self.assertEqual(set(post["required"]), set(post["properties"]))
        self.assertIn("hooks", post["required"])
