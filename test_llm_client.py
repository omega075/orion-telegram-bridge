"""Offline tests for llm_client.py. Run: python -m unittest -v test_llm_client.py"""
import asyncio
import os
import unittest
from unittest.mock import AsyncMock, patch
import httpx
import llm_client as llm

ENV = {"LLM_API_KEY": "test-secret", "LLM_BASE_URL": "https://freellmapi.wardensentryshield.com/v1", "LLM_MODEL": "auto:orion-prime", "LLM_TIMEOUT_SECONDS": "90"}

class ClientTests(unittest.TestCase):
    def run_reply(self, response=None, error=None):
        http = AsyncMock()
        if error:
            http.post.side_effect = error
        else:
            http.post.return_value = response
        with patch.dict(os.environ, ENV):
            return asyncio.run(llm.generate_reply([{"role": "user", "content": "Hola"}], client=http)), http

    def test_success_and_request(self):
        response = httpx.Response(200, json={"choices": [{"message": {"content": " Hola Arcane "}}]}, request=httpx.Request("POST", "https://example.org"))
        text, http = self.run_reply(response)
        self.assertEqual(text, "Hola Arcane")
        args, kwargs = http.post.await_args
        self.assertEqual(args[0], ENV["LLM_BASE_URL"] + "/chat/completions")
        self.assertEqual(kwargs["json"]["model"], "auto:orion-prime")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-secret")

    def test_missing_key(self):
        with patch.dict(os.environ, {**ENV, "LLM_API_KEY": ""}):
            with self.assertRaises(ValueError):
                asyncio.run(llm.generate_reply([{"role": "user", "content": "Hola"}]))

    def test_reject_http_and_other_model(self):
        for overrides in ({"LLM_BASE_URL": "http://example.org/v1"}, {"LLM_MODEL": "local-qwen"}):
            with self.subTest(overrides=overrides), patch.dict(os.environ, {**ENV, **overrides}):
                with self.assertRaises(ValueError):
                    llm.configuration()

    def test_timeout(self):
        with self.assertRaisesRegex(llm.LLMError, "timed out"):
            self.run_reply(error=httpx.ReadTimeout("timeout"))

    def test_unauthorized(self):
        req = httpx.Request("POST", "https://example.org")
        resp = httpx.Response(401, request=req)
        with self.assertRaisesRegex(llm.LLMError, "401"):
            self.run_reply(resp)

    def test_invalid_response(self):
        resp = httpx.Response(200, json={"choices": []}, request=httpx.Request("POST", "https://example.org"))
        with self.assertRaisesRegex(llm.LLMError, "Invalid inference response"):
            self.run_reply(resp)

    def test_invalid_messages(self):
        with patch.dict(os.environ, ENV):
            for messages in ([], [{"role": "tool", "content": "x"}], [{"role": "user", "content": ""}]):
                with self.subTest(messages=messages), self.assertRaises(ValueError):
                    asyncio.run(llm.generate_reply(messages))

if __name__ == "__main__":
    unittest.main()
