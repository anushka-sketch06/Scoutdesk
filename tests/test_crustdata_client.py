from unittest.mock import Mock

import pytest
import requests

from services import crustdata_client as crustdata


TEST_KEY = "test-key-never-used-for-a-real-request"


class FakeResponse:
    def __init__(self, body, *, status_code=200, headers=None):
        self.body = body
        self.status_code = status_code
        self.headers = headers or {}

    def json(self):
        return self.body


def install_mock_request(monkeypatch, response):
    monkeypatch.setenv("CRUSTDATA_API_KEY", TEST_KEY)
    post = Mock(return_value=response)
    monkeypatch.setattr(crustdata.requests, "post", post)
    return post


def test_search_companies_uses_documented_request_and_shape(monkeypatch):
    api_body = {
        "companies": [{"crustdata_company_id": 42}],
        "next_cursor": None,
        "total_count": 1,
    }
    post = install_mock_request(monkeypatch, FakeResponse(api_body))

    result = crustdata.search_companies("robotics companies", limit=3)

    assert result == api_body
    args, kwargs = post.call_args
    assert args[0] == "https://api.crustdata.com/company/search"
    assert kwargs["headers"]["Authorization"] == f"Bearer {TEST_KEY}"
    assert kwargs["headers"]["x-api-version"] == "2025-11-01"
    assert kwargs["timeout"] == (5, 30)
    assert kwargs["json"] == {
        "search": {"query": "robotics companies", "mode": "hybrid"},
        "fields": [
            "crustdata_company_id",
            "basic_info.name",
            "basic_info.primary_domain",
            "basic_info.description",
        ],
        "limit": 3,
    }


def test_identify_by_domain_returns_documented_array(monkeypatch):
    api_body = [
        {
            "matched_on": "example.org",
            "match_type": "domain",
            "matches": [{"confidence_score": 1.0, "company_data": {"crustdata_company_id": 42}}],
        }
    ]
    post = install_mock_request(monkeypatch, FakeResponse(api_body))

    result = crustdata.identify_company(domain="example.org", exact_match=True)

    assert result == api_body
    assert post.call_args.kwargs["json"] == {
        "domains": ["example.org"],
        "exact_match": True,
    }


def test_identify_requires_exactly_one_identifier():
    with pytest.raises(ValueError, match="exactly one"):
        crustdata.identify_company(name="Example", domain="example.org")
    with pytest.raises(ValueError, match="exactly one"):
        crustdata.identify_company()


def test_enrich_by_company_id_uses_documented_fields(monkeypatch):
    api_body = [
        {
            "matched_on": "42",
            "match_type": "crustdata_company_id",
            "matches": [{"confidence_score": 1.0, "company_data": {"basic_info": {"name": "Example"}}}],
        }
    ]
    post = install_mock_request(monkeypatch, FakeResponse(api_body))

    result = crustdata.enrich_company(42)

    assert result == api_body
    assert post.call_args.args[0] == "https://api.crustdata.com/company/enrich"
    assert post.call_args.kwargs["json"] == {
        "crustdata_company_ids": [42],
        "fields": ["basic_info", "headcount", "funding", "locations", "taxonomy", "hiring", "news"],
    }


def test_rate_limit_includes_retry_after_without_logging_key(monkeypatch, caplog):
    install_mock_request(
        monkeypatch,
        FakeResponse({}, status_code=429, headers={"Retry-After": "12"}),
    )

    with pytest.raises(crustdata.CrustdataClientError, match="12 seconds") as error:
        crustdata.search_companies("example company")

    assert error.value.status_code == 429
    assert error.value.retry_after == 12
    assert TEST_KEY not in caplog.text


def test_invalid_key_status_is_reported_safely(monkeypatch, caplog):
    install_mock_request(monkeypatch, FakeResponse({}, status_code=401))

    with pytest.raises(crustdata.CrustdataClientError, match="rejected the API key"):
        crustdata.search_companies("example company")

    assert TEST_KEY not in caplog.text


def test_network_failure_does_not_expose_exception_details(monkeypatch, caplog):
    monkeypatch.setenv("CRUSTDATA_API_KEY", TEST_KEY)
    post = Mock(side_effect=requests.ConnectionError("sensitive-request-details"))
    monkeypatch.setattr(crustdata.requests, "post", post)

    with pytest.raises(crustdata.CrustdataClientError, match="Could not reach Crustdata") as error:
        crustdata.search_companies("example company")

    assert "sensitive-request-details" not in str(error.value)
    assert "sensitive-request-details" not in caplog.text
    assert TEST_KEY not in caplog.text
