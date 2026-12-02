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

# Qwen 3.5 4B on the owner's CPU previously spent its whole output budget on a
# verbose, truncated order. This narrow schema makes the short smoke order's
# required structure explicit, while the live validator remains authoritative.
COMPACT_ORDER_SCHEMA = {
    "type": "object",
    "properties": {
        "schema": {"type": "integer", "enum": [1]},
        "character": {"type": "string"},
        "mode": {"type": "string", "enum": ["replace"]},
        "reflection": {"type": "string", "minLength": 1, "maxLength": 100},
        "think_again": {"type": "object", "properties": {
            "after_minutes": {"type": "integer", "enum": [5, 10, 15]}},
            "required": ["after_minutes"], "additionalProperties": False},
        "rules": {"type": "object", "properties": {
            "safety": {"type": "object", "properties": {
                "retreat_hp": {"type": "number", "enum": [30, 35, 40, 50, 60]},
                "after_safety": {"type": "string", "enum": ["hold_and_ask", "resume_when_hp"]},
                "resume_hp": {"type": "number", "enum": [60, 70, 80, 90, 100]}},
                "required": ["retreat_hp", "after_safety", "resume_hp"], "additionalProperties": False},
            "heal_items": {"type": "array", "maxItems": 0, "items": {"type": "object"}},
            "rest": {"type": "object", "properties": {
                "below_hp": {"type": "number", "enum": [30, 40, 50]},
                "until_hp": {"type": "number", "enum": [60, 70, 80, 90, 100]}},
                "required": ["below_hp", "until_hp"], "additionalProperties": False},
            "when_attacked": {"type": "string", "enum": ["fight_back", "retreat"]},
            "invites": {"type": "object", "properties": {
                "accept_from": {"type": "array", "maxItems": 0, "items": {"type": "string"}},
                "others": {"type": "string", "enum": ["decline", "ask"]}},
                "required": ["accept_from", "others"], "additionalProperties": False},
            "loot": {"type": "string", "enum": ["all", "own_kills", "none"]},
            "combat": {"type": "object", "properties": {
                "skills": {"type": "array", "maxItems": 0, "items": {"type": "integer"}},
                "support": {"type": "null"}},
                "required": ["skills", "support"], "additionalProperties": False},
            "on_death": {"type": "string", "enum": ["revive_town"]},
            "gold_reserve": {"type": "number", "minimum": 0}},
            "required": ["safety", "heal_items", "rest", "when_attacked", "invites", "loot",
                         "combat", "on_death", "gold_reserve"], "additionalProperties": False},
        "queue": {"type": "array", "minItems": 1, "maxItems": 1, "items": {
            "type": "object", "properties": {
                "do": {"type": "string", "enum": ["travel", "hunt", "rest", "return_town",
                    "use_item", "party", "say", "idle", "follow"]},
                "args": {"type": "object", "properties": {
                    "area": {"type": "string"},
                    "targets": {"type": "array", "items": {"type": "string"}},
                    "pick": {"type": "string", "enum": ["nearest", "lowest_hp", "assist_party"]},
                    "leash": {"type": "integer", "enum": [300, 500, 800, 1000, 1500]},
                    "loot": {"type": "string", "enum": ["all", "own_kills", "none"]},
                    "to": {"type": "string"},
                    "via": {"type": "string", "enum": ["walk", "ticket", "ticket_else_walk"]},
                    "sit": {"type": "boolean"},
                    "item_id": {"type": "integer"},
                    "count": {"type": "integer", "enum": [1, 2, 3, 5]},
                    "op": {"type": "string", "enum": ["invite", "accept", "leave"]},
                    "who": {"type": "string"},
                    "text": {"type": "string", "maxLength": 80},
                    "channel": {"type": "string", "enum": ["local"]},
                    "emote": {"type": "integer", "enum": [18, 19, 20, 21, 22]},
                    "distance": {"type": "integer", "enum": [200, 300, 500, 800]},
                    "assist": {"type": "boolean"}},
                    "additionalProperties": False},
                "why": {"type": "string", "minLength": 1, "maxLength": 120},
                "until": {"type": "object", "properties": {
                    "minutes": {"type": "integer", "enum": [5, 10, 15]}},
                    "additionalProperties": False},
                "expect": {"type": "object", "minProperties": 1, "properties": {
                    "kills_min": {"type": "integer", "enum": [1, 2, 3, 5]},
                    "kills_max": {"type": "integer", "enum": [2, 3, 5, 10]},
                    "hp_min_pct": {"type": "number", "enum": [25, 30, 40, 50, 60, 70, 80, 90]},
                    "xp_per_min_min": {"type": "number", "enum": [0, 10, 50, 100, 250, 500]},
                    "gold_min": {"type": "number", "enum": [0, 50, 100, 500, 1000]},
                    "arrive_s_max": {"type": "number", "enum": [30, 60, 90, 120, 180, 300]},
                    "deaths_max": {"type": "integer", "enum": [0, 1]},
                    "rest_share_max": {"type": "number", "enum": [0, 0.1, 0.2, 0.3, 0.5, 1]}},
                    "additionalProperties": False}},
            "required": ["do", "args", "why", "until", "expect"], "additionalProperties": False}},
    },
    "required": ["schema", "character", "mode", "reflection", "think_again", "rules", "queue"],
    "additionalProperties": False,
}


# A reply in conversation (MindService quick think). Small on purpose: fast on any model.
CHAT_SCHEMA = {
    "type": "object",
    "properties": {
        "reflection": {"type": "string", "minLength": 1, "maxLength": 200},
        "queue": {"type": "array", "minItems": 0, "maxItems": 3, "items": {
            "type": "object", "properties": {
                "do": {"type": "string", "enum": ["say", "follow", "party"]},
                "args": {"type": "object", "properties": {
                    "text": {"type": "string", "maxLength": 80},
                    "who": {"type": "string"},
                    "op": {"type": "string", "enum": ["invite", "accept", "leave"]},
                    "distance": {"type": "integer", "minimum": 150, "maximum": 1500},
                    "assist": {"type": "boolean"}}},
                "until": {"type": "object", "properties": {
                    "minutes": {"type": "integer", "minimum": 1, "maximum": 60}}}},
            "required": ["do", "args"]}},
        "rules": {"type": "object"},
        "memory": {"type": "array", "maxItems": 2, "items": {"type": "string", "maxLength": 200}},
    },
    "required": ["reflection", "queue"],
}


def _post(url: str, payload: dict, headers: dict, timeout: float) -> tuple[dict, float]:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, body, {"Content-Type": "application/json", **headers}, method="POST")
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # The status code is safe for diagnostics and helps distinguish a bad
        # request from an unreachable local provider; do not log response bodies.
        raise RuntimeError(f"model request failed (HTTP {exc.code})") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        # Do not copy provider response bodies or headers to events; they may contain
        # request details. The class is enough for diagnosis without leaking credentials.
        raise RuntimeError(f"model request failed ({type(exc).__name__})") from None
    return result, time.monotonic() - started


class OllamaModel:
    def __init__(self, url: str = "http://127.0.0.1:11434", model: str = "qwen2.5:7b-instruct",
                 num_ctx: int = 12288):
        self.url = url.rstrip("/")
        self.model = model
        self.num_ctx = max(2048, int(num_ctx))
        self.name = f"ollama:{model}"

    def complete(self, system: str, prompt: str, schema: dict | None = None,
                 max_tokens: int = 1600, temperature: float = 0.6,
                 timeout: float = 90) -> ModelReply:
        payload = {"model": self.model, "stream": False, "think": False,
                   "messages": [{"role": "system", "content": system},
                                {"role": "user", "content": prompt}],
                   "options": {"temperature": temperature, "num_predict": max_tokens,
                               "num_ctx": self.num_ctx}}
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
        return OllamaModel(str(settings.get("url", "http://127.0.0.1:11434")), model,
                           int(settings.get("num_ctx", 12288)))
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
