"""Offline tests for Orion Context Broker HTTP client v0.3."""
import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch
import httpx
import orion_context_client as context

ENV = {"ORION_CONTEXT_TOKEN": "fake-token", "ORION_CONTEXT_URL": context.DEFAULT_URL,
       "ORION_CONTEXT_TIMEOUT_SECONDS": "20"}

def sample():
    return {"success": True, "project_id": "orion_prime", "read_only": True,
            "canon": {"source": "cloudflare_rag", "matches": [{"id": "canon-1"}], "read_only": True},
            "memory": {"source": "qdrant", "read_only": True, "matches": [
                {"payload": {"project_id": "orion_prime", "text": "safe"}},
                {"payload": {"project_id": "veyra", "text": "exclude"}}]},
            "session": {"context": "temporary", "persistent": False}}

class ContextClientTests(unittest.TestCase):
    def run_request(self, response=None, error=None):
        http = AsyncMock()
        if error:
            http.post.side_effect = error
        else:
            http.post.return_value = response
        with patch.dict(os.environ, ENV):
            result = asyncio.run(context.get_context("Hola", client=http))
        return result, http

    def test_success_and_isolation(self):
        resp = httpx.Response(200, json=sample(), request=httpx.Request("POST", context.DEFAULT_URL))
        result, http = self.run_request(resp)
        self.assertEqual(len(result["memory"]["matches"]), 1)
        self.assertEqual(result["canon"]["matches"][0]["id"], "canon-1")
        self.assertEqual(http.post.await_args.kwargs["json"]["canon_top_k"], 2)
        self.assertEqual(http.post.await_args.kwargs["headers"]["Authorization"], "Bearer fake-token")

    def test_wrong_project(self):
        data = sample(); data["project_id"] = "veyra"
        with self.assertRaises(context.OrionContextError):
            self.run_request(httpx.Response(200, json=data, request=httpx.Request("POST", context.DEFAULT_URL)))

    def test_invalid_provenance(self):
        data = sample(); data["canon"]["source"] = "unknown"
        with self.assertRaises(context.OrionContextError):
            context.validate_context(data)

    def test_missing_token(self):
        with patch.dict(os.environ, {**ENV, "ORION_CONTEXT_TOKEN": ""}):
            with self.assertRaises(ValueError):
                context.configuration()

    def test_reject_http_url(self):
        with patch.dict(os.environ, {**ENV, "ORION_CONTEXT_URL": "http://example.com/orion/context/get"}):
            with self.assertRaises(ValueError):
                context.configuration()

    def test_invalid_limits(self):
        with patch.dict(os.environ, ENV):
            for kwargs in ({"canon_top_k": 0}, {"memory_limit": 21}, {"last_message": "x" * 501}):
                with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                    asyncio.run(context.get_context("Hola", **kwargs))

    def test_http_401(self):
        response = httpx.Response(401, request=httpx.Request("POST", context.DEFAULT_URL))
        with self.assertRaisesRegex(context.OrionContextError, "401"):
            self.run_request(response)

    def test_timeout(self):
        with self.assertRaisesRegex(context.OrionContextError, "unavailable"):
            self.run_request(error=httpx.ReadTimeout("timeout"))

    def test_malformed_json(self):
        response = httpx.Response(200, content=b"not-json", request=httpx.Request("POST", context.DEFAULT_URL))
        with self.assertRaisesRegex(context.OrionContextError, "Invalid context response"):
            self.run_request(response)

if __name__ == "__main__":
    unittest.main()
