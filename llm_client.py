"""FreeLLMAPI client for Orion Prime Telegram Bridge v0.2."""
import os
from urllib.parse import urlparse
import httpx

DEFAULT_BASE_URL = "https://freellmapi.wardensentryshield.com/v1"
DEFAULT_MODEL = "auto:orion-prime"

class LLMError(Exception):
    """Safe, non-secret error from the inference service."""

def configuration():
    base = os.getenv("LLM_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    key = os.getenv("LLM_API_KEY", "").strip()
    model = os.getenv("LLM_MODEL", DEFAULT_MODEL).strip()
    try:
        timeout = float(os.getenv("LLM_TIMEOUT_SECONDS", "90"))
    except ValueError as exc:
        raise ValueError("Invalid LLM_TIMEOUT_SECONDS") from exc
    parsed = urlparse(base)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment or parsed.path != "/v1":
        raise ValueError("LLM_BASE_URL must be an HTTPS /v1 endpoint")
    if not key:
        raise ValueError("LLM_API_KEY is required")
    if model != DEFAULT_MODEL:
        raise ValueError("Only auto:orion-prime is allowed in this version")
    if not 1 <= timeout <= 180:
        raise ValueError("LLM_TIMEOUT_SECONDS must be between 1 and 180")
    return base, key, model, timeout

async def generate_reply(messages, *, client=None):
    """Generate one response. No implicit retries, fallback, or local inference."""
    base, key, model, timeout = configuration()
    if not isinstance(messages, list) or not messages or len(messages) > 30:
        raise ValueError("messages must contain 1 to 30 entries")
    clean = []
    for item in messages:
        if not isinstance(item, dict) or item.get("role") not in ("system", "user", "assistant") or not isinstance(item.get("content"), str) or not item["content"].strip() or len(item["content"]) > 20000:
            raise ValueError("Invalid message")
        clean.append({"role": item["role"], "content": item["content"]})
    payload = {"model": model, "messages": clean, "max_tokens": 2048, "stream": False}
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    async def request(http):
        try:
            response = await http.post(f"{base}/chat/completions", headers=headers, json=payload, timeout=timeout)
            response.raise_for_status()
            data = response.json()
            text = data["choices"][0]["message"]["content"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError("Empty completion")
            return text.strip()
        except (httpx.TimeoutException, httpx.RequestError) as exc:
            raise LLMError("Inference service unavailable or timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise LLMError(f"Inference service returned HTTP {exc.response.status_code}") from exc
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("Invalid inference response") from exc
    if client is not None:
        return await request(client)
    async with httpx.AsyncClient(trust_env=False) as http:
        return await request(http)
