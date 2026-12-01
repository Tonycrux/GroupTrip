import json
import os
import re
from openai import AsyncOpenAI

_client = None

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-oss-20b"


def _api_key() -> str:
    key = os.getenv("LLM_API_KEY") or os.getenv("OPEN_ROUTER_KEY")
    if not key:
        raise RuntimeError("no LLM key set")
    return key


async def complete(system: str, user: str, max_tokens: int = 1500,
                   schema: dict | None = None, timeout: float = 15) -> str:
    global _client
    base_url = os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL
    _client = _client or AsyncOpenAI(base_url=base_url, api_key=_api_key())
    extra: dict = {}
    if schema:
        extra["response_format"] = {"type": "json_schema",
                                    "json_schema": {"name": "reply", "schema": schema}}
        if "openrouter.ai" in base_url:
            extra["extra_body"] = {"provider": {"require_parameters": True}}
    r = await _client.chat.completions.create(
        model=os.getenv("LLM_MODEL") or DEFAULT_MODEL, max_tokens=max_tokens,
        timeout=timeout, **extra,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}])
    return r.choices[0].message.content or ""


def first_json(raw: str) -> str:
    text = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    start = text.find("{")
    if start < 0:
        return text
    try:
        obj, _ = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return text
    return json.dumps(obj)
