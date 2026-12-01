"""Provider-neutral model calls for each character's private decision context.

The provider may be local or remote. A model only returns text; MindService parses and
validates every order before it reaches the executor. Credentials are read from a local
file and are never included in logs or exception messages.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


@dataclass(frozen=True)
class ModelReply:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    error: str | None = None


class MindModel(Protocol):
    name: str

    def complete(self, system: str, prompt: str, schema: dict | None = None,
                 max_tokens: int = 1600, temperature: float = 0.6,
                 timeout: float = 90) -> ModelReply: ...


ORDER_SCHEMA = {
    "type": "object",
    "properties": {
        "schema": {"type": "integer"},
        "character": {"type": "string"},
        "by": {"type": "string"},
        "mode": {"type": "string", "enum": ["replace", "append", "resume"]},
        "reflection": {"type": "string"},
        "think_again": {"type": "object"},
        "rules": {"type": "object"},
        "queue": {"type": "array"},
        "expect": {"type": "object"},
        "goals": {"type": "object"},
        "lessons_applied": {"type": "array", "items": {"type": "string"}},
        "memory": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["schema", "character", "mode", "reflection", "think_again", "rules", "queue"],
    "additionalProperties": True,
}


def _post(url: str, payload: dict, headers: dict, timeout: float) -> tuple[dict, float]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", **headers}, method="POST")
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        # Do not copy provider response bodies or headers to events; they may contain
        # request details. The class is enough for diagnosis without leaking credentials.
        raise RuntimeError(f"model request failed ({type(exc).__name__})") from None
    return result, time.monotonic() - started


class OllamaModel:
    def __init__(self, url: str = "http://127.0.0.1:11434", model: str = "qwen2.5:7b-instruct"):
        self.url = url.rstrip("/")
        self.model = model
        self.name = f"ollama:{model}"

    def complete(self, system: str, prompt: str, schema: dict | None = None,
                 max_tokens: int = 1600, temperature: float = 0.6,
                 timeout: float = 90) -> ModelReply:
        payload = {"model": self.model, "stream": False,
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": prompt}],
                   "options": {"temperature": temperature, "num_predict": max_tokens}}
        if schema:
            payload["format"] = schema
        try:
            data, seconds = _post(f"{self.url}/api/chat", payload, {}, timeout)
            text = str(data.get("message", {}).get("content", ""))
            return ModelReply(text, int(data.get("prompt_eval_count", 0) or 0),
                              int(data.get("eval_count", 0) or 0), seconds)
        except RuntimeError as exc:
            return ModelReply("", seconds=0, error=str(exc))


class OpenAIModel:
    def __init__(self, model: str, api_key_file: str, url: str = "https://api.openai.com/v1/chat/completions"):
        self.model = model
        self.api_key_file = api_key_file
        self.url = url
        self.name = f"openai:{model}"

    def _key(self) -> str:
        from pathlib import Path
        key = Path(self.api_key_file).read_text(encoding="utf-8").strip()
        if not key:
            raise ValueError("API key file is empty")
        return key

    def complete(self, system: str, prompt: str, schema: dict | None = None,
                 max_tokens: int = 1600, temperature: float = 0.6,
                 timeout: float = 90) -> ModelReply:
        try:
            payload = {"model": self.model, "messages": [{"role": "system", "content": system},
                        {"role": "user", "content": prompt}], "max_tokens": max_tokens,
                       "temperature": temperature, "response_format": {"type": "json_object"}}
            data, seconds = _post(self.url, payload, {"Authorization": f"Bearer {self._key()}"}, timeout)
            usage = data.get("usage") or {}
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            return ModelReply(str(content or ""), int(usage.get("prompt_tokens", 0) or 0),
                              int(usage.get("completion_tokens", 0) or 0), seconds)
        except (RuntimeError, OSError, ValueError) as exc:
            return ModelReply("", error=(str(exc) if isinstance(exc, RuntimeError)
                                          else f"model configuration failed ({type(exc).__name__})"))


class AnthropicModel(OpenAIModel):
    def __init__(self, model: str, api_key_file: str,
                 url: str = "https://api.anthropic.com/v1/messages"):
        super().__init__(model, api_key_file, url)
        self.name = f"anthropic:{model}"

    def complete(self, system: str, prompt: str, schema: dict | None = None,
                 max_tokens: int = 1600, temperature: float = 0.6,
                 timeout: float = 90) -> ModelReply:
        try:
            payload = {"model": self.model, "system": system,
                       "messages": [{"role": "user", "content": prompt}],
                       "max_tokens": max_tokens, "temperature": temperature}
            data, seconds = _post(self.url, payload,
                                  {"x-api-key": self._key(), "anthropic-version": "2023-06-01"}, timeout)
            usage = data.get("usage") or {}
            text = "\n".join(str(part.get("text", "")) for part in data.get("content", [])
                              if part.get("type") == "text")
            return ModelReply(text, int(usage.get("input_tokens", 0) or 0),
                              int(usage.get("output_tokens", 0) or 0), seconds)
        except (RuntimeError, OSError, ValueError) as exc:
            return ModelReply("", error=(str(exc) if isinstance(exc, RuntimeError)
                                          else f"model configuration failed ({type(exc).__name__})"))


class FakeModel:
    """Deterministic model for tests; a callable may inspect the prompt and reply."""

    def __init__(self, replies, name: str = "fake:test"):
        self.name = name
        self.replies = list(replies) if isinstance(replies, (list, tuple)) else replies
        self.calls: list[dict] = []

    def complete(self, system: str, prompt: str, schema: dict | None = None,
                 max_tokens: int = 1600, temperature: float = 0.6,
                 timeout: float = 90) -> ModelReply:
        self.calls.append({"system": system, "prompt": prompt, "schema": schema,
                           "max_tokens": max_tokens, "temperature": temperature})
        try:
            value = self.replies(prompt) if callable(self.replies) else self.replies.pop(0)
        except IndexError:
            return ModelReply("", error="fake model has no reply")
        if isinstance(value, Exception):
            return ModelReply("", error=f"model request failed ({type(value).__name__})")
        if isinstance(value, ModelReply):
            return value
        return ModelReply(str(value), input_tokens=1, output_tokens=1)


def create_model(settings: dict, base_dir: str | None = None) -> MindModel:
    """Build the configured provider without printing or returning credential values."""
    provider = str(settings.get("provider", "ollama")).casefold()
    model = str(settings.get("model", "qwen2.5:7b-instruct"))
    if provider == "ollama":
        return OllamaModel(str(settings.get("url", "http://127.0.0.1:11434")), model)
    key_file = str(settings.get("api_key_file", "")).strip()
    if not key_file:
        raise ValueError("[mind] api_key_file must point to a local credential file")
    if base_dir and not Path(key_file).is_absolute():
        key_file = str(Path(base_dir) / key_file)
    if provider == "openai":
        return OpenAIModel(model, key_file, str(settings.get(
            "url", "https://api.openai.com/v1/chat/completions")))
    if provider == "anthropic":
        return AnthropicModel(model, key_file, str(settings.get(
            "url", "https://api.anthropic.com/v1/messages")))
    raise ValueError(f"unsupported [mind] provider {provider!r}")

