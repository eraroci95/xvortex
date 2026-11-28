"""Anthropic Messages API client (stdlib only). Parsing and error mapping are pure and tested without network.

Nothing here logs the API key, the system prompt or any message text.
"""
import json
import urllib.error
import urllib.request
from dataclasses import dataclass

URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
MAX_RESPONSE_BYTES = 1_000_000


class AssistantError(Exception):
    """kind: not_configured | auth | rate_limit | overloaded | bad_request | refused | unavailable"""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


@dataclass(frozen=True)
class Reply:
    text: str
    input_tokens: int
    output_tokens: int
    truncated: bool


def build_request(model: str, system: str, messages: list[dict], max_tokens: int) -> dict:
    return {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages}


def map_http_error(status: int, payload: object) -> AssistantError:
    detail = ""
    if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
        detail = str(payload["error"].get("message", ""))[:200]
    if status in (401, 403):
        return AssistantError("auth", "The AI provider rejected the API key. Check ANTHROPIC_API_KEY.")
    if status == 429:
        return AssistantError("rate_limit", "The AI provider's rate limit was reached. Try again in a minute.")
    if status in (500, 502, 503, 529):
        return AssistantError("overloaded", "The AI provider is busy right now. Try again shortly.")
    if status == 404:
        return AssistantError("bad_request", "The AI provider does not know the configured model. Check ASSISTANT_MODEL.")
    if status in (400, 413, 422):
        return AssistantError("bad_request", f"The AI provider could not process this request. {detail}".strip())
    return AssistantError("unavailable", f"The AI provider returned an unexpected error ({status}).")


def parse_response(payload: object) -> Reply:
    if not isinstance(payload, dict) or payload.get("type") == "error":
        raise AssistantError("unavailable", "Unexpected response from the AI provider.")
    blocks = payload.get("content")
    text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text") if isinstance(blocks, list) else ""
    stop = payload.get("stop_reason")
    if stop == "refusal":
        raise AssistantError("refused", "The assistant declined to answer that. Try rephrasing the question.")
    if not text.strip():
        raise AssistantError("unavailable", "The AI provider returned an empty answer.")
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    return Reply(
        text=text.strip(), input_tokens=int(usage.get("input_tokens", 0) or 0),
        output_tokens=int(usage.get("output_tokens", 0) or 0), truncated=stop == "max_tokens",
    )


def send(api_key: str, body: dict, timeout: float = 45.0) -> Reply:
    req = urllib.request.Request(
        URL, data=json.dumps(body).encode(), method="POST",
        headers={"x-api-key": api_key, "anthropic-version": API_VERSION, "content-type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URL)
            payload = json.loads(resp.read(MAX_RESPONSE_BYTES))
    except urllib.error.HTTPError as exc:
        try:
            err_payload = json.loads(exc.read(MAX_RESPONSE_BYTES))
        except (ValueError, OSError):
            err_payload = None
        raise map_http_error(exc.code, err_payload)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        raise AssistantError("unavailable", "Could not reach the AI provider.")
    return parse_response(payload)
