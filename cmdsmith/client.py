"""Zero-dependency Responses and Chat Completions HTTP client."""

from __future__ import annotations

import json
import os
import platform
import random
import time
from dataclasses import dataclass
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from . import __version__
from .config import Settings


class ProviderError(Exception):
    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.hint = hint


@dataclass(frozen=True)
class Result:
    text: str
    model: str
    elapsed_ms: int


INSTRUCTIONS = {
    "shell": (
        "Return exactly one executable shell command. Do not use Markdown fences, "
        "explanations, labels, or surrounding quotes. Prefer a safe, portable command. "
        "Never invent paths or destructive flags."
    ),
    "ask": (
        "Answer directly and practically. Prefer concise terminal-oriented guidance. "
        "Use Markdown only when it materially improves readability."
    ),
    "explain": (
        "Explain the shell command clearly and concisely. Call out destructive behavior, "
        "privilege requirements, quoting hazards, and portability concerns first."
    ),
}


def _endpoint(base_url: str, api_style: str, resource: str | None = None) -> str:
    if resource:
        suffix = resource
    else:
        suffix = "responses" if api_style == "responses" else "chat/completions"
    if base_url.endswith(f"/{suffix}"):
        return base_url
    return f"{base_url}/{suffix}"


def _error_message(error: HTTPError) -> str:
    body = error.read().decode("utf-8", errors="replace")
    try:
        document = json.loads(body)
        detail = document.get("error", {}).get("message")
        if detail:
            return str(detail)
    except (json.JSONDecodeError, AttributeError):
        pass
    return body.strip()[:400] or error.reason


class ProviderClient:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def _headers(self) -> dict[str, str]:
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": f"cmdsmith/{__version__}",
        }
        if self.settings.api_key:
            headers["Authorization"] = f"Bearer {self.settings.api_key}"
        elif "api.openai.com" in self.settings.base_url:
            raise ProviderError(
                f"{self.settings.api_key_env or 'API key'} is not set",
                hint="Export the key or run `cmdsmith config init`.",
            )
        return headers

    def _payload(self, prompt: str, mode: str, *, stream: bool) -> dict[str, Any]:
        instructions = INSTRUCTIONS[mode]
        if mode == "shell":
            shell = os.path.basename(os.getenv("SHELL", "/bin/sh"))
            instructions += (
                f" Target {shell} on {platform.system()} {platform.release()}."
            )
        if self.settings.api_style == "responses":
            payload: dict[str, Any] = {
                "model": self.settings.model,
                "instructions": instructions,
                "input": prompt,
                "store": False,
                "stream": stream,
                "max_output_tokens": self.settings.max_output_tokens,
            }
            if self.settings.reasoning_effort not in {"", "auto", "default", "off"}:
                payload["reasoning"] = {"effort": self.settings.reasoning_effort}
            if self.settings.verbosity not in {"", "auto", "default", "off"}:
                payload["text"] = {"verbosity": self.settings.verbosity}
            return payload
        return {
            "model": self.settings.model,
            "messages": [
                {"role": "system", "content": instructions},
                {"role": "user", "content": prompt},
            ],
            "stream": stream,
            "temperature": 0,
        }

    def _open(self, request: Request):
        attempts = self.settings.retries + 1
        for attempt in range(attempts):
            try:
                return urlopen(request, timeout=self.settings.timeout)
            except HTTPError as error:
                retryable = error.code in {408, 409, 429} or error.code >= 500
                if not retryable or attempt + 1 == attempts:
                    hint = "Check `cmdsmith doctor` and your selected model/profile."
                    raise ProviderError(
                        f"Provider returned HTTP {error.code}: {_error_message(error)}",
                        hint=hint,
                    ) from error
            except URLError as error:
                if attempt + 1 == attempts:
                    raise ProviderError(
                        f"Could not reach {self.settings.endpoint_label}: {error.reason}",
                        hint="Check the network and profile base_url.",
                    ) from error
            time.sleep(0.2 * (2**attempt) + random.random() * 0.05)
        raise AssertionError("retry loop exhausted")

    def complete(self, prompt: str, mode: str = "shell") -> Result:
        started = time.monotonic()
        body = json.dumps(self._payload(prompt, mode, stream=False)).encode("utf-8")
        request = Request(
            _endpoint(self.settings.base_url, self.settings.api_style),
            data=body,
            headers=self._headers(),
            method="POST",
        )
        with self._open(request) as response:
            try:
                document = json.load(response)
            except json.JSONDecodeError as error:
                raise ProviderError("Provider returned malformed JSON") from error
        text = self._extract(document)
        if not text.strip():
            raise ProviderError("Provider returned no text")
        return Result(
            text.strip(), self.settings.model, int((time.monotonic() - started) * 1000)
        )

    def stream(self, prompt: str, mode: str = "ask") -> Iterator[str]:
        body = json.dumps(self._payload(prompt, mode, stream=True)).encode("utf-8")
        request = Request(
            _endpoint(self.settings.base_url, self.settings.api_style),
            data=body,
            headers={**self._headers(), "Accept": "text/event-stream"},
            method="POST",
        )
        with self._open(request) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if not data or data == "[DONE]":
                    continue
                try:
                    event = json.loads(data)
                except json.JSONDecodeError:
                    continue
                if event.get("type") == "error":
                    raise ProviderError(
                        str(event.get("message", "Provider stream failed"))
                    )
                if self.settings.api_style == "responses":
                    if event.get("type") == "response.output_text.delta":
                        yield str(event.get("delta", ""))
                else:
                    choices = event.get("choices", [])
                    if choices:
                        text = choices[0].get("delta", {}).get("content")
                        if text:
                            yield str(text)

    def models(self) -> list[str]:
        request = Request(
            _endpoint(self.settings.base_url, self.settings.api_style, "models"),
            headers=self._headers(),
            method="GET",
        )
        with self._open(request) as response:
            try:
                document = json.load(response)
            except json.JSONDecodeError as error:
                raise ProviderError("Provider returned malformed model data") from error
        models = [str(item["id"]) for item in document.get("data", []) if "id" in item]
        return sorted(models)

    def _extract(self, document: dict[str, Any]) -> str:
        if self.settings.api_style == "chat":
            try:
                return str(document["choices"][0]["message"]["content"])
            except (KeyError, IndexError, TypeError) as error:
                raise ProviderError(
                    "Provider response did not contain a chat message"
                ) from error
        if document.get("output_text"):
            return str(document["output_text"])
        parts: list[str] = []
        for item in document.get("output", []):
            if item.get("type") != "message":
                continue
            for content in item.get("content", []):
                if content.get("type") == "output_text":
                    parts.append(str(content.get("text", "")))
        return "".join(parts)
