"""The only module that talks to Ollama. Uses the standard library, so nothing to install."""
from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import config


class OllamaError(RuntimeError):
    """A problem talking to Ollama, with a message that says what to do."""


def _post(path: str, payload: dict) -> dict:
    request = urllib.request.Request(
        config.OLLAMA_URL + path,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=config.REQUEST_TIMEOUT_SECONDS) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:        # must come before URLError, which it extends
        hint = f" Try: ollama pull {payload.get('model')}" if error.code == 404 else ""
        raise OllamaError(f"Ollama answered HTTP {error.code} for {path}.{hint}") from error
    except urllib.error.URLError as error:
        raise OllamaError(
            f"Cannot reach Ollama at {config.OLLAMA_URL}. Open the Ollama app, or run: ollama serve"
        ) from error


def chat_with_tools(messages: list[dict], tools: list[dict], model: str | None = None) -> dict:
    """One model turn. Returns the assistant message: {'content': ..., 'tool_calls': [...]?}."""
    payload = {
        "model": model or config.AGENT_MODEL,
        "messages": messages,
        "tools": tools,
        "stream": False,
        "options": {"temperature": 0, "num_predict": config.MAX_ANSWER_TOKENS},
    }
    return _post("/api/chat", payload)["message"]
