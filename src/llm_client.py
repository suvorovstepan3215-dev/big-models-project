"""Configurable model client for the DeepSeek Harness environment.

The project runs in DeepSeek Harness, whose default agent model is DeepSeek
4.1 Flash (Harness model id ``deepseek-flash``).  Two clients are provided:

* :class:`OpenAICompatibleClient` - the portable OpenAI chat-completions
  adapter configured by ``LLM_BASE_URL`` / ``LLM_MODEL`` / ``LLM_API_KEY``;
* :class:`DeepSeekMessagesClient` - the DeepSeek Messages API adapter used by
  the Harness account provider (``https://api.deepseek.com/anthropic``,
  ``anthropic-version`` plus the account token header).  The token is read
  from the environment only; it is never written to the repository, prompts
  or logs.

Both return the same :class:`LLMResult` shape and parse exactly one JSON
object from the assistant text.  No endpoint, model or key is hard-coded.
"""
from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Protocol


class LLMClientError(RuntimeError):
    pass


@dataclass
class LLMResult:
    data: dict[str, Any]
    raw_content: str
    model: str
    usage: dict[str, Any]


class LLMClient(Protocol):
    """Minimal protocol implemented by a Harness/API-specific adapter."""

    def complete_json(self, system: str, user: str) -> LLMResult:
        ...


def parse_json_object(text: str) -> dict[str, Any]:
    candidate = text.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, flags=re.IGNORECASE | re.DOTALL)
    if fenced:
        candidate = fenced.group(1).strip()
    if not candidate.startswith("{"):
        start = candidate.find("{")
        if start < 0:
            raise LLMClientError("LLM response did not contain a JSON object")
        candidate = candidate[start:]
    try:
        value, _end = json.JSONDecoder().raw_decode(candidate)
    except json.JSONDecodeError as exc:
        raise LLMClientError(f"LLM returned invalid JSON: {exc.msg}") from exc
    if not isinstance(value, dict):
        raise LLMClientError("LLM response must be a JSON object")
    return value


def _post_json(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: int) -> dict[str, Any]:
    """POST JSON with bounded retries for transport and rate/server errors.

    Error text never includes request headers, so tokens cannot leak into logs.
    HTTP 429 is retried with a longer exponential backoff because the Harness
    account enforces a concurrency/rate limit.
    """
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    last_error: Exception | None = None
    for attempt in range(1, 6):
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read(600).decode("utf-8", "replace")
            if exc.code == 429:
                last_error = LLMClientError(f"model request was rate limited (HTTP 429): {detail}")
                if attempt == 5:
                    raise last_error from exc
                time.sleep(min(5.0 * 2 ** (attempt - 1), 40.0))
                continue
            retryable = 500 <= exc.code < 600
            last_error = LLMClientError(f"model request failed with HTTP {exc.code}: {detail}")
            if not retryable or attempt == 5:
                raise last_error from exc
            time.sleep(min(2.0 * attempt, 10.0))
        except urllib.error.URLError as exc:
            last_error = LLMClientError(f"could not reach the configured model endpoint: {exc.reason}")
            if attempt == 5:
                raise last_error from exc
            time.sleep(min(2.0 * attempt, 10.0))
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise LLMClientError("model endpoint returned a non-JSON response") from exc
        except TimeoutError as exc:  # socket timeouts surface as OSError/TimeoutError
            last_error = LLMClientError("model request timed out")
            if attempt == 5:
                raise last_error from exc
            time.sleep(min(2.0 * attempt, 10.0))
    raise last_error or LLMClientError("model request failed")


class OpenAICompatibleClient:
    """OpenAI-compatible chat-completions adapter (portable default)."""

    def __init__(self, base_url: str, model: str, api_key: str = "", timeout: int = 180):
        if not base_url.strip():
            raise LLMClientError("LLM_BASE_URL is not set in the Harness environment")
        if not model.strip():
            raise LLMClientError("LLM_MODEL is not set to the model identifier exposed by the Harness")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> "OpenAICompatibleClient":
        return cls(
            base_url=os.environ.get("LLM_BASE_URL", ""),
            model=os.environ.get("LLM_MODEL", ""),
            api_key=os.environ.get("LLM_API_KEY", ""),
            timeout=_timeout_from_env(),
        )

    @property
    def endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def complete_json(self, system: str, user: str) -> LLMResult:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0,
            "stream": False,
        }
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        body = _post_json(self.endpoint, headers, payload, self.timeout)

        try:
            content = body["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMClientError("Harness response has no choices[0].message.content") from exc
        if isinstance(content, list):
            content = "".join(
                item.get("text", "") for item in content if isinstance(item, dict)
            )
        if not isinstance(content, str):
            raise LLMClientError("Harness message content must be text")
        data = parse_json_object(content)
        usage = body.get("usage", {}) if isinstance(body, dict) else {}
        returned_model = body.get("model", self.model) if isinstance(body, dict) else self.model
        return LLMResult(data=data, raw_content=content, model=str(returned_model), usage=usage)


class DeepSeekMessagesClient:
    """DeepSeek Messages API adapter used by the DeepSeek Harness account provider.

    The Harness routes its default ``deepseek-flash`` (DeepSeek 4.1 Flash)
    model through the Messages API at ``https://api.deepseek.com/anthropic``
    and authenticates with the signed-in account token sent in the
    ``x-dsh-auth-token`` header.  ``LLM_API_KEY`` supplies that token from the
    environment; nothing is persisted by this module.
    """

    DEFAULT_BASE_URL = "https://api.deepseek.com/anthropic"
    DEFAULT_MODEL = "deepseek-flash"

    def __init__(self, base_url: str = "", model: str = "", auth_token: str = "",
                 timeout: int = 300, max_tokens: int = 6000):
        if not auth_token.strip():
            raise LLMClientError("LLM_API_KEY (DeepSeek account token) is not set in the environment")
        self.base_url = (base_url or self.DEFAULT_BASE_URL).rstrip("/")
        self.model = model or self.DEFAULT_MODEL
        self.auth_token = auth_token
        self.timeout = timeout
        self.max_tokens = max_tokens

    @classmethod
    def from_env(cls) -> "DeepSeekMessagesClient":
        try:
            max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "6000"))
        except ValueError as exc:
            raise LLMClientError("LLM_MAX_TOKENS must be an integer") from exc
        return cls(
            base_url=os.environ.get("LLM_BASE_URL", ""),
            model=os.environ.get("LLM_MODEL", ""),
            auth_token=os.environ.get("LLM_API_KEY", ""),
            timeout=_timeout_from_env(),
            max_tokens=max_tokens,
        )

    @property
    def endpoint(self) -> str:
        if self.base_url.endswith("/v1"):
            return f"{self.base_url}/messages"
        if self.base_url.endswith("/v1/messages"):
            return self.base_url
        return f"{self.base_url}/v1/messages"

    def complete_json(self, system: str, user: str) -> LLMResult:
        payload = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": 0,
            "system": system,
            "messages": [
                {"role": "user", "content": [{"type": "text", "text": user}]},
            ],
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "anthropic-version": "2023-06-01",
            "x-dsh-auth-token": self.auth_token,
            "x-deepseek-harness-user-id": os.environ.get("LLM_USER_ID", "sciaudit-project"),
        }
        content = ""
        body: dict[str, Any] = {}
        # A reasoning response can end after the thinking block when the output
        # budget is exhausted (no text blocks).  Retry once with a doubled
        # output budget; this is a technical retry, not a second reasoning pass.
        for attempt in range(2):
            body = _post_json(self.endpoint, headers, payload, self.timeout)
            blocks = body.get("content", []) if isinstance(body, dict) else []
            texts = [
                block.get("text", "")
                for block in blocks
                if isinstance(block, dict) and block.get("type") == "text" and isinstance(block.get("text"), str)
            ]
            content = "\n".join(text for text in texts if text.strip())
            if content.strip():
                break
            if attempt == 0:
                payload["max_tokens"] = min(self.max_tokens * 2, 32000)
                time.sleep(1.0)
        if not content.strip():
            raise LLMClientError(
                "DeepSeek Messages response contained no text blocks "
                f"(stop_reason={body.get('stop_reason')!r})"
            )
        data = parse_json_object(content)
        usage = body.get("usage", {}) if isinstance(body, dict) else {}
        returned_model = body.get("model", self.model) if isinstance(body, dict) else self.model
        return LLMResult(data=data, raw_content=content, model=str(returned_model), usage=usage)


def _timeout_from_env() -> int:
    try:
        return int(os.environ.get("LLM_TIMEOUT_SECONDS", "300"))
    except ValueError as exc:
        raise LLMClientError("LLM_TIMEOUT_SECONDS must be an integer") from exc


def client_from_env() -> LLMClient:
    """Build the configured client.

    ``LLM_BACKEND=openai`` (default) selects the OpenAI-compatible adapter;
    ``LLM_BACKEND=deepseek`` selects the DeepSeek Messages adapter used by
    the Harness account provider.
    """
    backend = os.environ.get("LLM_BACKEND", "openai").strip().casefold()
    if backend in {"deepseek", "deepseek-messages", "messages"}:
        return DeepSeekMessagesClient.from_env()
    if backend in {"openai", "openai-compatible", ""}:
        return OpenAICompatibleClient.from_env()
    raise LLMClientError(
        f"Unknown LLM_BACKEND {backend!r}; choose 'openai' or 'deepseek'"
    )


def complete_json_checked(
    client: LLMClient,
    system: str,
    user: str,
    validate: Callable[[dict[str, Any]], list[str]],
    max_retries: int = 1,
) -> tuple[LLMResult, list[dict[str, Any]]]:
    """Run one completion and, if the JSON does not satisfy the contract, ask
    the same model once more for a format repair.

    This is a technical format retry, not a second evidence pass: the article,
    retrieval context and stage stay the same.  Every attempt is returned so the
    audit log records raw text and validation errors.
    """
    attempts: list[dict[str, Any]] = []
    current_user = user
    for attempt in range(max_retries + 1):
        result = client.complete_json(system, current_user)
        errors = validate(result.data)
        if not errors:
            return result, attempts
        attempts.append({
            "attempt": attempt + 1,
            "errors": errors,
            "raw_content": result.raw_content,
            "usage": result.usage,
        })
        current_user = (
            user
            + "\n\nFORMAT REPAIR: your previous response did not satisfy the required JSON contract: "
            + "; ".join(errors)
            + ". Return one corrected JSON object only, with exactly the allowed fields and values."
        )
    raise LLMClientError(
        "model response failed schema validation after format repair retries: "
        + "; ".join(attempts[-1]["errors"])
    )

