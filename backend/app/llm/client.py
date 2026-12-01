import os
from openai import AsyncOpenAI

_client = None

# OpenRouter by default; LLM_BASE_URL / LLM_API_KEY / LLM_MODEL override for
# any other OpenAI-compatible provider (e.g. Groq).
DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-oss-20b"


def _api_key() -> str:
    key = os.getenv("LLM_API_KEY") or os.getenv("OPEN_ROUTER_KEY")
    if not key:
        raise RuntimeError("no LLM key set")   # caller falls back to template text
    return key


async def complete(system: str, user: str, max_tokens: int = 1500) -> str:
    global _client
    _client = _client or AsyncOpenAI(
        base_url=os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
        api_key=_api_key(), timeout=15)
    r = await _client.chat.completions.create(
        model=os.getenv("LLM_MODEL") or DEFAULT_MODEL, max_tokens=max_tokens,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}])
    return r.choices[0].message.content or ""
