from unittest.mock import MagicMock

import pytest
from google.genai import errors

from services import llm_client


def _install_fake_client(monkeypatch, fake_client):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-placeholder")
    monkeypatch.setattr(llm_client.genai, "Client", lambda **kwargs: fake_client)


def test_generate_text_returns_gemini_response(monkeypatch):
    fake_response = MagicMock(text="Hello from Gemini")
    fake_client = MagicMock()
    fake_client.models.generate_content.return_value = fake_response
    fake_client.__enter__.return_value = fake_client
    _install_fake_client(monkeypatch, fake_client)

    result = llm_client.generate_text("Say hello")

    assert result == "Hello from Gemini"
    fake_client.models.generate_content.assert_called_once_with(
        model="gemini-3.1-flash-lite",
        contents="Say hello",
    )


def test_generate_text_requires_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(llm_client.GeminiClientError, match="GEMINI_API_KEY is not set"):
        llm_client.generate_text("Say hello")


def test_quota_error_is_safe_and_actionable(monkeypatch):
    fake_client = MagicMock()
    fake_client.__enter__.return_value = fake_client
    fake_client.models.generate_content.side_effect = errors.APIError(
        code=429,
        response_json={"error": {"message": "Resource exhausted"}},
    )
    _install_fake_client(monkeypatch, fake_client)

    with pytest.raises(llm_client.GeminiClientError, match="quota or rate limit"):
        llm_client.generate_text("Say hello")


def test_network_error_does_not_expose_raw_exception(monkeypatch):
    fake_client = MagicMock()
    fake_client.__enter__.return_value = fake_client
    fake_client.models.generate_content.side_effect = RuntimeError(
        "network error with sensitive-request-details"
    )
    _install_fake_client(monkeypatch, fake_client)

    with pytest.raises(llm_client.GeminiClientError) as error:
        llm_client.generate_text("Say hello")

    assert "Could not reach Gemini" in str(error.value)
    assert "sensitive-request-details" not in str(error.value)
