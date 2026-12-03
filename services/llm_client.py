"""Small Gemini client for ScoutDesk's early development phase."""

import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import errors

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MODEL_NAME = "gemini-3.1-flash-lite"

# Load the project's root .env regardless of the shell's current directory.
# Existing process environment variables take precedence over values in .env.
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")


class GeminiClientError(Exception):
    """A user-safe Gemini error that never includes credentials."""


def _safe_api_error(error: errors.APIError) -> GeminiClientError:
    """Translate common API errors without returning raw provider details."""
    status_code = getattr(error, "code", None)
    provider_message = getattr(error, "message", "") or ""
    normalized_message = str(provider_message).lower()

    if status_code == 429 or any(
        word in normalized_message
        for word in ("quota", "resource_exhausted", "rate limit")
    ):
        return GeminiClientError(
            "Gemini quota or rate limit reached. Check your Google AI Studio usage and try again later."
        )

    if status_code in (401, 403):
        return GeminiClientError(
            "Gemini rejected the API key or denied access. Check GEMINI_API_KEY and model access."
        )

    if status_code is not None and int(status_code) >= 500:
        return GeminiClientError(
            "Gemini is temporarily unavailable. Please try again later."
        )

    return GeminiClientError(
        "Gemini could not complete the request. Check the model and prompt, then try again."
    )


def generate_text(prompt: str) -> str:
    """Send a prompt to Gemini and return its text response.

    Raises GeminiClientError with a safe, actionable message on configuration,
    API, quota, or connection failures.
    """
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise GeminiClientError(
            "GEMINI_API_KEY is not set. Add it to the project's root .env file."
        )

    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string")

    try:
        with genai.Client(api_key=api_key) as client:
            response = client.models.generate_content(
                model=MODEL_NAME,
                contents=prompt,
            )
    except errors.APIError as error:
        raise _safe_api_error(error) from None
    except Exception:
        # SDK transport errors vary by version. Keep raw exception details out
        # of terminal output because they may contain request metadata.
        raise GeminiClientError(
            "Could not reach Gemini. Check your internet connection and try again."
        ) from None

    response_text = getattr(response, "text", None)
    if not response_text:
        raise GeminiClientError("Gemini returned no text for this prompt.")
    return response_text
