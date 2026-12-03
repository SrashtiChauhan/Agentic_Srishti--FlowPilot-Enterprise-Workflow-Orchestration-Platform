
import json
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


OLLAMA_BASE_URL = "http://localhost:11434"


def generate_response(
    model_name: str,
    system_prompt: str,
    user_input: str,
    temperature: float = 0.2,
    response_format: dict[str, Any] | None = None,
) -> str:
    """Generate a response from a locally running Ollama model."""

    payload: dict[str, Any] = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input},
        ],
        "stream": False,
        "options": {
            "temperature": temperature,
        },
    }

    if response_format is not None:
        payload["format"] = response_format

    request = Request(
        f"{OLLAMA_BASE_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))

        message = result.get("message", {})
        content = message.get("content", "")

        if not content.strip():
            raise RuntimeError("Ollama returned an empty response.")

        return content.strip()

    except HTTPError as exc:
        error_details = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Ollama returned HTTP {exc.code}: {error_details}"
        ) from exc

    except URLError as exc:
        raise RuntimeError(
            "Could not connect to Ollama. Check that Ollama is running."
        ) from exc


def chat_with_ollama(
    model_name: str,
    messages: list[dict[str, Any]],
    temperature: float = 0.2,
    tools: list[dict[str, Any]] | None = None,
    response_format: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Send a chat request to Ollama and return the complete assistant message."""

    payload: dict[str, Any] = {
        "model": model_name,
        "messages": messages,
        "stream": False,
        "think": False,
        "options": {
            "temperature": temperature,
            "num_predict": 512,
        },
    }

    if tools:
        payload["tools"] = tools

    if response_format is not None:
        payload["format"] = response_format

    request = Request(
        f"{OLLAMA_BASE_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urlopen(request, timeout=300) as response:
            result = json.loads(response.read().decode("utf-8"))

        message = result.get("message")

        if not isinstance(message, dict):
            raise RuntimeError(
                "Ollama returned an invalid message response."
            )

        return message

    except HTTPError as exc:
        error_details = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Ollama returned HTTP {exc.code}: {error_details}"
        ) from exc

    except URLError as exc:
        raise RuntimeError(
            "Could not connect to Ollama. Check that Ollama is running."
        ) from exc
