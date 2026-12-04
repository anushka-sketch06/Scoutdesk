import requests
import pytest

from services import olostep_client as client


class FakeResponse:
    def __init__(self, status_code=200, payload=None):
        self.status_code = status_code
        self.payload = payload

    def json(self):
        if isinstance(self.payload, Exception):
            raise self.payload
        return self.payload


def test_search_web_uses_documented_endpoint_and_normalizes_links(monkeypatch):
    monkeypatch.setenv("OLOSTEP_API_KEY", "test-key-not-a-real-secret")
    calls = []

    def fake_post(url, **kwargs):
        calls.append((url, kwargs))
        return FakeResponse(payload={"id": "search_1", "result": {"links": [
            {"url": "https://company.example/news", "title": "News", "description": "Update"},
            {"url": "javascript:alert(1)", "title": "Bad URL", "description": "Ignore"},
            {"url": "http://127.0.0.1/private", "title": "Local", "description": "Ignore"},
        ]}})

    monkeypatch.setattr(client.requests, "post", fake_post)
    result = client.search_web("Example company updates", limit=8)

    assert result == [{"url": "https://company.example/news", "title": "News", "description": "Update"}]
    url, kwargs = calls[0]
    assert url == "https://api.olostep.com/v1/searches"
    assert kwargs["json"] == {"query": "Example company updates", "limit": 8}
    assert kwargs["headers"]["Authorization"] == "Bearer test-key-not-a-real-secret"
    assert kwargs["timeout"] == client.REQUEST_TIMEOUT


def test_scrape_markdown_uses_documented_request_and_response(monkeypatch):
    monkeypatch.setenv("OLOSTEP_API_KEY", "test-key")
    calls = []
    monkeypatch.setattr(client.requests, "post", lambda url, **kwargs: (
        calls.append((url, kwargs)) or FakeResponse(payload={
            "id": "scrape_1",
            "result": {"markdown_content": "# Example\n\nCompany announcement."},
        })
    ))

    result = client.scrape_markdown("https://company.example/news")

    assert result == "# Example\n\nCompany announcement."
    url, kwargs = calls[0]
    assert url == "https://api.olostep.com/v1/scrapes"
    assert kwargs["json"] == {
        "url_to_scrape": "https://company.example/news",
        "formats": ["markdown"],
    }


def test_missing_key_fails_without_request(monkeypatch):
    monkeypatch.delenv("OLOSTEP_API_KEY", raising=False)
    monkeypatch.setattr(client.requests, "post", lambda *_args, **_kwargs: pytest.fail("No request expected"))

    with pytest.raises(client.OlostepClientError) as error:
        client.search_web("Example company")

    assert error.value.code == "missing_api_key"
    assert "OLOSTEP_API_KEY" in str(error.value)


@pytest.mark.parametrize("status,code", [(401, "authentication_error"), (402, "credits_unavailable"), (429, "rate_limited"), (503, "provider_error")])
def test_provider_errors_are_safe_and_status_aware(monkeypatch, status, code):
    monkeypatch.setenv("OLOSTEP_API_KEY", "sensitive-test-key")
    monkeypatch.setattr(client.requests, "post", lambda *_args, **_kwargs: FakeResponse(status_code=status))

    with pytest.raises(client.OlostepClientError) as error:
        client.search_web("Example company")

    assert error.value.code == code
    assert error.value.status_code == status
    assert "sensitive-test-key" not in str(error.value)


def test_timeout_is_handled_without_exposing_exception(monkeypatch):
    monkeypatch.setenv("OLOSTEP_API_KEY", "sensitive-test-key")

    def timeout(*_args, **_kwargs):
        raise requests.Timeout("request contained sensitive-test-key")

    monkeypatch.setattr(client.requests, "post", timeout)
    with pytest.raises(client.OlostepClientError) as error:
        client.search_web("Example company")
    assert error.value.code == "timeout"
    assert "sensitive-test-key" not in str(error.value)


def test_invalid_response_and_empty_scrape_are_rejected(monkeypatch):
    monkeypatch.setenv("OLOSTEP_API_KEY", "test-key")
    monkeypatch.setattr(client.requests, "post", lambda *_args, **_kwargs: FakeResponse(payload={"result": {}}))
    with pytest.raises(client.OlostepClientError) as error:
        client.search_web("Example company")
    assert error.value.code == "invalid_search_response"

    with pytest.raises(client.OlostepClientError) as error:
        client.scrape_markdown("https://company.example/news")
    assert error.value.code == "empty_scrape"


def test_input_validation_and_markdown_size_limit(monkeypatch):
    with pytest.raises(ValueError):
        client.search_web(" ")
    with pytest.raises(ValueError):
        client.search_web("Example", limit=26)
    with pytest.raises(ValueError):
        client.scrape_markdown("http://localhost/admin")

    monkeypatch.setenv("OLOSTEP_API_KEY", "test-key")
    large_markdown = "x" * (client.MAX_MARKDOWN_CHARS + 100)
    monkeypatch.setattr(client.requests, "post", lambda *_args, **_kwargs: FakeResponse(payload={
        "result": {"markdown_content": large_markdown}
    }))
    assert len(client.scrape_markdown("https://company.example/")) == client.MAX_MARKDOWN_CHARS
