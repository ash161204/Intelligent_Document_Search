"""Calls to the external AI provider (Groq by default; any OpenAI-compatible API works).

Only used for guided help, and only when a key is configured. Search never needs it.
"""

from __future__ import annotations

import base64
import logging
import re
import threading
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app import config
from app.errors import AiBusy, AiUnavailable

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

_client = None
_lock = threading.Lock()


class Usage:
    """Rough count of calls and tokens since reset(), for the benchmark (which runs one question at a time)."""

    calls = tokens = 0

    def reset(self) -> None:
        self.calls = self.tokens = 0


usage = Usage()


def _get_client():
    global _client
    with _lock:
        if _client is None:
            from openai import OpenAI

            _client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=config.LLM_TIMEOUT, max_retries=1)
            if config.TRACING:
                from langsmith.wrappers import wrap_openai

                _client = wrap_openai(_client)
    return _client


def _call(model: str, messages: list[dict], wait: bool = True, **options) -> str:
    """wait: when the per-minute quota is used up, wait for it once (15 to 20 seconds on the free plan)."""
    import openai

    if model.startswith("openai/gpt-oss"):
        options["reasoning_effort"] = "low"
    elif model.startswith("qwen/"):
        options["reasoning_effort"] = "none"
    try:
        client = _get_client() if wait else _get_client().with_options(max_retries=0)
        response = client.chat.completions.create(model=model, messages=messages, temperature=0, **options)
    except openai.RateLimitError as e:
        raise AiBusy() from e
    except openai.OpenAIError as e:
        logger.warning("AI call to %s failed: %s", model, e)
        raise AiUnavailable() from e
    usage.calls += 1
    usage.tokens += response.usage.total_tokens if response.usage else 0
    text = response.choices[0].message.content or ""
    return re.sub(r"(?s)<think>.*?</think>", "", text).strip()


def ask(model: str, system: str, user: str, shape: type[T]) -> T:
    """An answer in the given shape. If one model is busy, down or out of quota, the next one steps in at once."""
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    schema = {"type": "json_schema", "json_schema": {"name": shape.__name__, "strict": True, "schema": shape.model_json_schema()}}
    # Each model has its own free quota, so the vision model is a useful last resort for text as well.
    models = list(dict.fromkeys([model, config.LLM_MODEL, config.LLM_FAST_MODEL, config.LLM_VISION_MODEL]))
    for name in models:
        last = name == models[-1]
        try:
            text = _call(name, messages, wait=last, response_format=schema, max_tokens=1500)
            break
        except (AiBusy, AiUnavailable):
            if last:
                raise
    try:
        return shape.model_validate_json(text)
    except ValidationError as e:
        logger.warning("AI answer had the wrong shape: %s", e)
        raise AiUnavailable() from e


def look(images: list[bytes], prompt: str, wait: bool = True) -> str:
    """Ask the vision model about page pictures (JPEG)."""
    content: list[dict] = [{"type": "text", "text": prompt}]
    content += [{"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(i).decode()}} for i in images]
    return _call(config.LLM_VISION_MODEL, [{"role": "user", "content": content}], wait=wait, max_tokens=500)
