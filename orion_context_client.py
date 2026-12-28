"""Read-only Orion Context Broker HTTP client for Telegram Bridge v0.3."""
import os
from urllib.parse import urlparse
import httpx

PROJECT_ID = "orion_prime"
DEFAULT_URL = "https://orion-mcp.imperialcircleofmagi.com/orion/context/get"

class OrionContextError(RuntimeError):
    """Context unavailable or response untrusted; no secrets in messages."""

def configuration():
    url = os.getenv("ORION_CONTEXT_URL", DEFAULT_URL).strip()
    token = os.getenv("ORION_CONTEXT_TOKEN", "").strip()
    try:
        timeout = float(os.getenv("ORION_CONTEXT_TIMEOUT_SECONDS", "20"))
    except ValueError as exc:
        raise ValueError("Invalid context timeout") from exc
    parsed = urlparse(url)
    if (parsed.scheme != "https" or not parsed.hostname or
            parsed.path != "/orion/context/get" or parsed.query or parsed.fragment or
            parsed.username or parsed.password):
        raise ValueError("Context URL must be HTTPS and end in /orion/context/get")
    if not token:
        raise ValueError("ORION_CONTEXT_TOKEN is required")
    if not 1 <= timeout <= 60:
        raise ValueError("Context timeout must be between 1 and 60 seconds")
    return url, token, timeout

def validate_context(data):
    if not isinstance(data, dict) or data.get("success") is not True:
        raise OrionContextError("Context response unsuccessful")
    if data.get("project_id") != PROJECT_ID or data.get("read_only") is not True:
        raise OrionContextError("Context project or read-only validation failed")
    canon, memory, session = data.get("canon"), data.get("memory"), data.get("session")
    if not all(isinstance(x, dict) for x in (canon, memory, session)):
        raise OrionContextError("Context sections missing")
    if (canon.get("source") != "cloudflare_rag" or canon.get("read_only") is not True or
        memory.get("source") != "qdrant" or memory.get("read_only") is not True or
        session.get("persistent") is not False):
        raise OrionContextError("Context provenance validation failed")
    if not isinstance(canon.get("matches"), list) or not isinstance(memory.get("matches"), list):
        raise OrionContextError("Invalid context matches")
    safe_memory = []
    for item in memory["matches"]:
        if not isinstance(item, dict) or not isinstance(item.get("payload"), dict):
            continue
        if item["payload"].get("project_id") == PROJECT_ID:
            safe_memory.append(item)
    return {"project_id": PROJECT_ID,
            "canon": {"source": "cloudflare_rag", "matches": canon["matches"], "read_only": True},
            "memory": {"source": "qdrant", "matches": safe_memory, "read_only": True},
            "session": {"context": session.get("context", ""), "persistent": False},
            "read_only": True}

async def get_context(query, *, session_context="", last_message="", canon_top_k=2, memory_limit=2, client=None):
    """Request structured context; never writes to canon or memory."""
    url, token, timeout = configuration()
    if not isinstance(query, str) or not 0 < len(query.strip()) <= 2000:
        raise ValueError("Query must be 1-2000 characters")
    if not isinstance(session_context, str) or len(session_context) > 4000:
        raise ValueError("Invalid session context")
    if not isinstance(last_message, str) or len(last_message) > 500:
        raise ValueError("Invalid last message")
    if type(canon_top_k) is not int or not 1 <= canon_top_k <= 5:
        raise ValueError("Invalid canon_top_k")
    if type(memory_limit) is not int or not 1 <= memory_limit <= 20:
        raise ValueError("Invalid memory_limit")
    payload = {"query": query.strip(), "session_context": session_context,
               "last_message": last_message, "canon_top_k": canon_top_k,
               "memory_limit": memory_limit}
    async def request(http):
        try:
            response = await http.post(url, headers={"Authorization": f"Bearer {token}",
                                                      "Content-Type": "application/json"},
                                       json=payload, timeout=timeout)
            response.raise_for_status()
            return validate_context(response.json())
        except httpx.HTTPStatusError as exc:
            raise OrionContextError(f"Context service HTTP {exc.response.status_code}") from exc
        except (httpx.RequestError, httpx.TimeoutException) as exc:
            raise OrionContextError("Context service unavailable") from exc
        except (ValueError, TypeError) as exc:
            raise OrionContextError("Invalid context response") from exc
    if client is not None:
        return await request(client)
    async with httpx.AsyncClient(trust_env=False) as http:
        return await request(http)
