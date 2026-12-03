
import os
import json
import logging
import urllib.request
import urllib.error
from pathlib import Path

from fastapi import HTTPException
from dotenv import load_dotenv

# Load .env from the project root
BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env", override=True)

log = logging.getLogger(__name__)


def ai_available():
    return bool(os.getenv("GROQ_API_KEY", "").strip())

def trim_messages(messages, max_chars=10000):
    messages = [dict(m) for m in messages]

    if not messages:
        return messages

    # Preserve system instructions and latest question
    system = [
        m for m in messages if m["role"] == "system"
    ]

    conversation = [
        m for m in messages if m["role"] != "system"
    ]

    result = []
    remaining = max_chars

    # Reserve space for the latest question
    latest = None

    if conversation:
        latest = conversation.pop()
        latest["content"] = latest["content"][-3000:]
        remaining -= len(latest["content"])

    # Limit system and repository context
    for msg in system:
        limit = min(5000, remaining)
        if limit <= 0:
            break

        msg["content"] = msg["content"][:limit]
        remaining -= len(msg["content"])
        result.append(msg)

    # Keep recent conversation history
    history = []

    for msg in reversed(conversation):
        size = len(msg["content"])

        if size > remaining:
            break

        history.insert(0, msg)
        remaining -= size

    result.extend(history)

    if latest:
        result.append(latest)

    return result



def complete(messages):
    key = os.getenv("GROQ_API_KEY", "").strip()

    if not key:
        raise HTTPException(
            503,
            "GROQ_API_KEY is missing from .env"
        )

    url = "https://api.groq.com/openai/v1/chat/completions"

    models = os.getenv(
        "GROQ_MODELS",
        os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")
        + ",openai/gpt-oss-120b"
    )

    models = list(dict.fromkeys(
        m.strip() for m in models.split(",") if m.strip()
    ))

    last_error = "Unknown error"

    for model in models:
        try:
            payload = {
                "model": model,
                "messages": trim_messages(messages),
                "temperature": 0.6,
                "max_completion_tokens": 1024,
                "stream": False
            }

            if model.startswith("openai/gpt-oss"):
                payload["reasoning_effort"] = "low"
                payload["include_reasoning"] = False

            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                    "User-Agent": "RepoPilot/2.1"
                },
                method="POST"
            )

            with urllib.request.urlopen(
                req, timeout=60
            ) as response:
                data = json.load(response)

            result = data["choices"][0]["message"]["content"]

            if result and result.strip():
                return result.strip()

            last_error = f"{model} returned an empty response"

        except urllib.error.HTTPError as exc:
            error_body = exc.read().decode(
                "utf-8", errors="replace"
            )

            last_error = f"HTTP {exc.code}"

            log.error(
                "Groq error: %s | %s",
                exc.code,
                error_body
            )

            if exc.code == 401:
                raise HTTPException(
                    502,
                    "Invalid Groq API key. Generate a new key."
                )

            if exc.code == 403:
                last_error = "Groq denied access"

            elif exc.code == 429:
                last_error = "Groq rate limit exceeded"

        except urllib.error.URLError as exc:
            last_error = f"Network error: {exc.reason}"
            log.error(last_error)

        except Exception as exc:
            last_error = type(exc).__name__
            log.exception("Groq request failed")

    raise HTTPException(
        502,
        f"Groq AI request failed: {last_error}. "
        "Check the backend terminal for details."
    )


def call_groq(prompt):
    return complete([
        {"role": "user", "content": prompt}
    ])
