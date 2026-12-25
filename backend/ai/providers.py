"""Models that can answer with JSON, behind one small interface.

AI_PROVIDER in .env decides which one is used:
    auto        Ollama if it is running, otherwise no AI (the default)
    ollama      Ollama only
    anthropic   the Anthropic API. This costs money and sends your profile and the advert to Anthropic
    off         no AI
An API key on its own never switches the browser to a paid service.
"""

from __future__ import annotations

import json
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlsplit

from jobhunt_core import ai as anthropic
from jobhunt_core.config import env, env_int
from jobhunt_core.net import RequestFailed

MOST_WORDS = 900  # tokens in one answer. Without a limit, a small model can go on until its memory is full
CHOICES = ("auto", "ollama", "anthropic", "off")
SUGGESTED_MODEL = "llama3.1:8b"  # 4.6 GB. Smaller ones repeated the question back when tried on real adverts

one_at_a_time = threading.Lock()  # a local model uses the whole computer


class AIUnavailable(Exception):
    """There is no model to ask. The message says what to do about it."""


class AIFailed(Exception):
    """A model was asked and did not give a usable answer."""


@dataclass
class Status:
    provider: str
    model: str
    local: bool
    ready: bool
    detail: str


class Provider(Protocol):
    def status(self) -> Status: ...

    def ask_json(self, system: str, prompt: str, schema: dict) -> dict: ...


class Ollama:
    def __init__(self):
        self.url = env("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.wanted = env("OLLAMA_MODEL")
        self.local = urlsplit(self.url).hostname in {"127.0.0.1", "localhost", "::1"}

    def _request(self, path: str, payload: dict | None, timeout: float) -> dict:
        body = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(self.url + path, data=body, headers={"Content-Type": "application/json"})
        # A model on this computer must not be looked for through a company proxy.
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}) if self.local else urllib.request.ProxyHandler())
        with opener.open(request, timeout=timeout) as response:
            return json.loads(response.read())

    def status(self) -> Status:
        def report(model: str, ready: bool, detail: str) -> Status:
            return Status("Ollama", model, self.local, ready, detail)

        try:
            found = self._request("/api/tags", None, 1).get("models", [])
            # The largest one first, because it writes best.
            models = [item["name"] for item in sorted(found, key=lambda item: -item.get("size", 0))]
        except (OSError, ValueError, KeyError, TypeError):
            return report(self.wanted, False, f"Ollama is not running at {self.url}. Install it from ollama.com, then run: ollama pull {SUGGESTED_MODEL}")
        chat = [name for name in models if "embed" not in name]
        if self.wanted:
            found = next((name for name in chat if name in {self.wanted, f"{self.wanted}:latest"}), "")
            return report(found or self.wanted, bool(found), "Ready" if found else f"This model is not downloaded. Run: ollama pull {self.wanted}")
        if not chat:
            return report("", False, f"Ollama is running but has no model. Run: ollama pull {SUGGESTED_MODEL}")
        return report(chat[0], True, "Ready")

    def ask_json(self, system: str, prompt: str, schema: dict) -> dict:
        payload = {"model": self.status().model, "stream": False, "format": schema,
                   "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                   "options": {"temperature": 0, "num_ctx": env_int("OLLAMA_CONTEXT", 8192), "num_predict": MOST_WORDS}}
        reply = self._chat(payload)
        if reply.get("done_reason") == "length":  # it ran on without finishing, which a little variety usually cures
            payload["options"] |= {"temperature": 0.4, "repeat_penalty": 1.15}
            reply = self._chat(payload)
        if reply.get("done_reason") == "length":
            raise AIFailed("The model did not finish its answer. Try again, or use a larger model.")
        return parse_json((reply.get("message") or {}).get("content", ""))

    def _chat(self, payload: dict) -> dict:
        try:
            return self._request("/api/chat", payload, env_int("OLLAMA_TIMEOUT", 300))
        except urllib.error.HTTPError as error:
            raise AIFailed(f"Ollama answered with an error ({error.code}). The model may need more memory than this computer has.") from None
        except TimeoutError:
            raise AIFailed("The model took too long. Try a smaller one, or raise OLLAMA_TIMEOUT in .env.") from None
        except (OSError, ValueError) as error:
            raise AIFailed(f"Ollama did not answer: {getattr(error, 'reason', None) or error}") from None


class Anthropic:
    """The client the command line already uses."""

    def status(self) -> Status:
        ready = anthropic.available()
        return Status("Anthropic", env("ANTHROPIC_MODEL", anthropic.DEFAULT_MODEL), False, ready,
                      "Ready. Each review is a paid request." if ready else "ANTHROPIC_API_KEY is missing from .env")

    def ask_json(self, system: str, prompt: str, schema: dict) -> dict:
        try:
            return parse_json(anthropic.ask(system, prompt, 6000, {"type": "json_schema", "schema": without_limits(schema)}))
        except (RequestFailed, anthropic.CannotUseAI) as error:
            raise AIFailed(f"Anthropic: {error}") from None


class NoAI:
    def __init__(self, detail: str = "AI is switched off with AI_PROVIDER=off in .env"):
        self.detail = detail

    def status(self) -> Status:
        return Status("None", "", True, False, self.detail)

    def ask_json(self, system: str, prompt: str, schema: dict) -> dict:
        raise AIUnavailable(self.detail)


def current() -> Provider:
    choice = env("AI_PROVIDER", "auto").lower()
    if choice not in CHOICES:
        return NoAI(f"AI_PROVIDER in .env must be one of: {', '.join(CHOICES)}")
    return {"anthropic": Anthropic, "off": NoAI}.get(choice, Ollama)()


def without_limits(schema):
    """The same format without length limits, which Anthropic does not accept and does not need."""
    if isinstance(schema, dict):
        return {name: without_limits(value) for name, value in schema.items() if name not in {"maxLength", "maxItems"}}
    return [without_limits(value) for value in schema] if isinstance(schema, list) else schema


def parse_json(text: str) -> dict:
    match = re.search(r"\{.*\}", text, re.S)
    try:
        answer = json.loads(match[0]) if match else None
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise AIFailed("The model did not answer in the expected format. Trying again may help, or use a larger model.")
    return answer
