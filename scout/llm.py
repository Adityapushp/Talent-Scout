"""Model access: retries plus a fallback model. Swap providers through .env."""
import os
from functools import lru_cache

from langchain.chat_models import init_chat_model
from langchain_core.rate_limiters import InMemoryRateLimiter
from langchain_core.runnables import RunnableLambda


def _names() -> list[str]:
    primary = os.getenv("LLM_MODEL", "google_genai:gemini-3.5-flash-lite")
    fallback = os.getenv("LLM_FALLBACK_MODEL", "google_genai:gemini-3.1-flash-lite")
    return [n for n in (primary, fallback) if n]


@lru_cache
def _model(name: str):
    """One shared client and throttle per model, so parallel batches respect free-tier RPM."""
    limiter = InMemoryRateLimiter(requests_per_second=float(os.getenv("LLM_RPM", "8")) / 60)
    return init_chat_model(name, rate_limiter=limiter)


def _required(result):
    if result is None:
        raise ValueError("model returned no structured output")
    return result


def structured(schema):
    chains = [(_model(n).with_structured_output(schema)
               | RunnableLambda(_required)).with_retry(stop_after_attempt=3)
              for n in _names()]
    return chains[0].with_fallbacks(chains[1:]) if chains[1:] else chains[0]


def tool_model(tools):
    models = [_model(n).bind_tools(tools).with_retry(stop_after_attempt=3)
              for n in _names()]
    return models[0].with_fallbacks(models[1:]) if models[1:] else models[0]
