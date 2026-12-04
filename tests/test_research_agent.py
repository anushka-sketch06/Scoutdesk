import json

import pytest

from agent import research_agent as agent
from services.crustdata_client import CrustdataClientError
from services.llm_client import GeminiClientError
from services.olostep_client import OlostepClientError


def plan_json(*, market=False):
    return json.dumps({
        "research_questions": ["What does the company do?", "What evidence signals its position?"],
        "focus_areas": ["company overview", "products and services"],
        "request_market_context": market,
    })


def analysis_json(*, web_refs=None):
    payload = {
        "overview": {
            "summary": "The returned profile describes Example Co as a developer platform.",
            "evidence_ids": ["E2", "E4"],
        },
        "products_and_services": [
            {"statement": "The profile describes a developer platform.", "evidence_ids": ["E4"]}
        ],
        "industry_and_market_positioning": [],
        "strengths": [
            {"analysis": "Reported headcount can help frame company scale.", "evidence_ids": ["E5"]}
        ],
        "opportunities": [
            {
                "hypothesis": "A partner could explore a focused integration.",
                "rationale": "The profile describes a developer platform.",
                "validation_needed": ["Interview potential users"],
                "evidence_ids": ["E4"],
            }
        ],
        "risks": [],
        "recommendations": [],
        "web_research": [],
    }
    if web_refs is not None:
        payload["web_research"] = [{
            "summary": "The source describes the company's announced product update.",
            "evidence_ids": web_refs,
        }]
    return json.dumps(payload)


def install_successful_services(monkeypatch, *, market=False):
    prompt_calls = []

    def fake_gemini(prompt):
        prompt_calls.append(prompt)
        return plan_json(market=market) if len(prompt_calls) == 1 else analysis_json()

    monkeypatch.setattr(agent, "generate_text", fake_gemini)
    monkeypatch.setattr(agent, "identify_company", lambda **kwargs: [{
        "matched_on": kwargs.get("domain") or kwargs.get("name"),
        "match_type": "domain" if kwargs.get("domain") else "name",
        "matches": [{
            "confidence_score": 1.0,
            "company_data": {
                "crustdata_company_id": 71,
                "basic_info": {"name": "Example Co", "primary_domain": "example.org"},
            },
        }],
    }])
    monkeypatch.setattr(agent, "enrich_company", lambda company_id: [{
        "matched_on": str(company_id),
        "match_type": "crustdata_company_id",
        "matches": [{
            "confidence_score": 1.0,
            "company_data": {
                "crustdata_company_id": company_id,
                "basic_info": {
                    "name": "Example Co",
                    "primary_domain": "example.org",
                    "description": "A developer platform.",
                },
                "headcount": {"total": 24},
                "funding": {"total_investment_usd": 1000000},
                "locations": {"country": "India"},
                "taxonomy": {"professional_network_industry": "Software"},
                "hiring": {"openings_count": 2},
                "news": [],
                "unrequested_private_field": "DO_NOT_FORWARD_TO_GEMINI",
            },
        }],
    }])
    monkeypatch.setattr(agent, "search_companies", lambda query, limit=5: {
        "companies": [{"crustdata_company_id": 72, "basic_info": {"name": "Related Co"}}],
        "next_cursor": None,
        "total_count": None,
    })
    # Existing tests remain fully mocked and never call Olostep or spend credits.
    monkeypatch.setattr(agent, "search_web", lambda query, limit=8: [])
    monkeypatch.setattr(agent, "scrape_markdown", lambda url: pytest.fail("No scrape expected"))
    return prompt_calls


def test_rejects_empty_company_without_calling_gemini(monkeypatch):
    gemini = lambda prompt: pytest.fail("Gemini should not be called for invalid input")
    monkeypatch.setattr(agent, "generate_text", gemini)

    with pytest.raises(agent.ResearchAgentError) as error:
        agent.run_research("   ")

    assert error.value.code == "invalid_input"
    assert error.value.http_status == 400


def test_success_identifies_enriches_and_returns_grounded_report(monkeypatch):
    prompt_calls = install_successful_services(monkeypatch)

    result = agent.run_research("https://example.org", "Assess the company profile")

    assert result["status"] == "complete"
    assert result["company"]["name"] == "Example Co"
    assert result["company"]["primary_domain"] == "example.org"
    assert len(prompt_calls) == 2
    assert result["report"]["important_facts"]
    assert result["report"]["important_facts"][0]["source"] == "Crustdata company enrichment"
    assert result["report"]["opportunities"][0]["hypothesis"].startswith("A partner")
    assert result["report"]["interpretation_note"]
    assert "DO_NOT_FORWARD_TO_GEMINI" not in prompt_calls[-1]


def test_ambiguous_match_stops_before_enrichment(monkeypatch):
    install_successful_services(monkeypatch)
    monkeypatch.setattr(agent, "identify_company", lambda **kwargs: [{
        "matches": [
            {"confidence_score": 0.9, "company_data": {"crustdata_company_id": 1, "basic_info": {"name": "Example One", "primary_domain": "one.example"}}},
            {"confidence_score": 0.8, "company_data": {"crustdata_company_id": 2, "basic_info": {"name": "Example Two", "primary_domain": "two.example"}}},
        ]
    }])
    enrich = lambda *_args: pytest.fail("Ambiguous matches must not be enriched")
    monkeypatch.setattr(agent, "enrich_company", enrich)

    with pytest.raises(agent.AmbiguousCompanyError) as error:
        agent.run_research("Example")

    assert error.value.http_status == 409
    assert len(error.value.details["company_candidates"]) == 2


def test_enrichment_failure_is_returned_as_safe_agent_error(monkeypatch):
    install_successful_services(monkeypatch)

    def fail_enrichment(_company_id):
        raise CrustdataClientError("Crustdata service is down", status_code=503)

    monkeypatch.setattr(agent, "enrich_company", fail_enrichment)
    with pytest.raises(agent.ResearchAgentError) as error:
        agent.run_research("Example")

    assert error.value.code == "crustdata_unavailable"
    assert "service is down" not in str(error.value)


def test_missing_gemini_key_is_actionable(monkeypatch):
    monkeypatch.setattr(agent, "generate_text", lambda _prompt: (_ for _ in ()).throw(
        GeminiClientError("GEMINI_API_KEY is not set. Add it to the project's root .env file.")
    ))

    with pytest.raises(agent.ResearchAgentError) as error:
        agent.run_research("Example")

    assert error.value.http_status == 503
    assert "GEMINI_API_KEY is not set" in str(error.value)


def test_missing_crustdata_key_is_actionable(monkeypatch):
    install_successful_services(monkeypatch)
    monkeypatch.setattr(agent, "identify_company", lambda **_kwargs: (_ for _ in ()).throw(
        CrustdataClientError("CRUSTDATA_API_KEY is not set. Add it to .env.")
    ))

    with pytest.raises(agent.ResearchAgentError) as error:
        agent.run_research("Example")

    assert error.value.http_status == 503
    assert error.value.code == "crustdata_configuration"
    assert "not set" not in str(error.value)


def test_crustdata_rate_limit_is_mapped_with_retry_time(monkeypatch):
    install_successful_services(monkeypatch)
    monkeypatch.setattr(agent, "identify_company", lambda **kwargs: (_ for _ in ()).throw(
        CrustdataClientError("Crustdata rate limit reached.", status_code=429, retry_after=30)
    ))

    with pytest.raises(agent.ResearchAgentError) as error:
        agent.run_research("Example")

    assert error.value.http_status == 429
    assert error.value.details == {"retry_after_seconds": 30}


def test_optional_market_search_is_bounded_and_labeled_as_context(monkeypatch):
    prompt_calls = install_successful_services(monkeypatch, market=True)
    search_calls = []
    monkeypatch.setattr(agent, "search_companies", lambda query, limit=5: (
        search_calls.append((query, limit)) or {
            "companies": [{"crustdata_company_id": 72, "basic_info": {"name": "Related Co"}}],
            "next_cursor": None,
            "total_count": None,
        }
    ))

    result = agent.run_research("example.org", "Compare market competitors")

    assert len(prompt_calls) == 2
    assert len(search_calls) == 1
    assert search_calls[0][1] == 3
    assert "not verified competitor status" in result["report"]["evidence"][-1]["source"]
    assert result["report"]["limitations"]


def test_report_has_predictable_sections_and_only_valid_evidence_refs(monkeypatch):
    install_successful_services(monkeypatch)
    result = agent.run_research("Example")
    report = result["report"]
    expected = {
        "overview", "products_and_services", "industry_and_market_positioning",
        "strengths", "opportunities", "risks", "recommendations",
        "important_facts", "evidence", "missing_information", "limitations",
        "web_research",
    }

    assert expected.issubset(report)
    evidence_ids = {entry["id"] for entry in report["evidence"]}
    for section in ("products_and_services", "industry_and_market_positioning", "strengths", "opportunities", "risks", "recommendations"):
        for item in report[section]:
            assert item["evidence_ids"]
            assert set(item["evidence_ids"]).issubset(evidence_ids)


def test_web_research_is_bounded_cited_and_separate_from_crustdata_facts(monkeypatch):
    prompts = install_successful_services(monkeypatch)
    search_calls = []
    scrape_calls = []
    links = [
        {"url": f"https://source{i}.example/article", "title": f"Source {i}", "description": "Company update"}
        for i in range(1, 5)
    ]
    monkeypatch.setattr(agent, "search_web", lambda query, limit=8: (search_calls.append((query, limit)) or links))
    monkeypatch.setattr(agent, "scrape_markdown", lambda url: (scrape_calls.append(url) or f"Article content from {url}"))
    calls = 0
    analysis_prompts = []

    def gemini(prompt):
        nonlocal calls
        calls += 1
        if calls == 1:
            return plan_json()
        analysis_prompts.append(prompt)
        return analysis_json(web_refs=["W1"])

    monkeypatch.setattr(agent, "generate_text", gemini)

    result = agent.run_research("example.org", "Assess recent company updates")
    report = result["report"]

    assert len(search_calls) == 1 and search_calls[0][1] == 8
    assert len(scrape_calls) == 3
    assert len(report["web_research"]) == 3
    assert report["web_research"][0]["evidence_id"] == "W1"
    assert report["web_research"][0]["evidence_summary"].startswith("The source describes")
    assert report["web_research"][0]["summary_evidence_ids"] == ["W1"]
    assert report["important_facts"]
    assert all(fact["evidence_id"].startswith("E") for fact in report["important_facts"])
    assert '"id": "W1"' in analysis_prompts[-1]
    all_ids = {item["id"] for item in report["evidence"]} | {
        source["evidence_id"] for source in report["web_research"]
    }
    for section in ("products_and_services", "industry_and_market_positioning", "strengths", "opportunities", "risks", "recommendations"):
        for item in report[section]:
            assert set(item["evidence_ids"]).issubset(all_ids)


def test_invalid_web_summary_reference_keeps_source_without_verified_summary(monkeypatch):
    install_successful_services(monkeypatch)
    monkeypatch.setattr(agent, "search_web", lambda *_args, **_kwargs: [
        {"url": "https://source.example/article", "title": "Company update", "description": "Update"}
    ])
    monkeypatch.setattr(agent, "scrape_markdown", lambda *_args: "Article content")
    calls = 0

    def gemini(_prompt):
        nonlocal calls
        calls += 1
        return plan_json() if calls == 1 else analysis_json(web_refs=["W404"])

    monkeypatch.setattr(agent, "generate_text", gemini)

    report = agent.run_research("Example")["report"]

    assert len(report["web_research"]) == 1
    source = report["web_research"][0]
    assert source["url"] == "https://source.example/article"
    assert source["title"] == "Company update"
    assert source["summary_evidence_ids"] == []
    assert source["evidence_summary"].startswith("No page summary was returned")
    assert any("did not return a summary with a valid source reference" in item for item in report["limitations"])


def test_olostep_search_failure_falls_back_to_crustdata_and_gemini(monkeypatch):
    prompts = install_successful_services(monkeypatch)
    monkeypatch.setattr(agent, "search_web", lambda *_args, **_kwargs: (_ for _ in ()).throw(
        OlostepClientError("Olostep unavailable", code="network_error")
    ))

    result = agent.run_research("Example")

    assert result["status"] == "complete"
    assert result["report"]["web_research"] == []
    assert any("Olostep web search was unavailable" in item for item in result["report"]["limitations"])
    assert len(prompts) == 2
    assert "Crustdata evidence" in prompts[-1]


def test_unexpected_olostep_error_is_sanitized_and_falls_back(monkeypatch):
    install_successful_services(monkeypatch)
    monkeypatch.setattr(agent, "search_web", lambda *_args, **_kwargs: (_ for _ in ()).throw(
        RuntimeError("sensitive provider metadata")
    ))

    result = agent.run_research("Example")

    assert result["status"] == "complete"
    assert result["report"]["web_research"] == []
    assert all("sensitive provider metadata" not in item for item in result["report"]["limitations"])


def test_olostep_scrape_failures_do_not_stop_report(monkeypatch):
    install_successful_services(monkeypatch)
    monkeypatch.setattr(agent, "search_web", lambda *_args, **_kwargs: [
        {"url": "https://source.example/article", "title": "Company update", "description": "Update"}
    ])
    monkeypatch.setattr(agent, "scrape_markdown", lambda *_args: (_ for _ in ()).throw(
        OlostepClientError("Olostep scrape unavailable", code="timeout")
    ))

    result = agent.run_research("Example")

    assert result["status"] == "complete"
    assert result["report"]["web_research"] == []
    assert any("selected Olostep page could not be extracted" in item for item in result["report"]["limitations"])


def test_unavailable_gemini_analysis_becomes_safe_error(monkeypatch):
    install_successful_services(monkeypatch)
    calls = 0

    def bad_analysis(_prompt):
        nonlocal calls
        calls += 1
        return plan_json() if calls == 1 else "not-json"

    monkeypatch.setattr(agent, "generate_text", bad_analysis)

    with pytest.raises(agent.ResearchAgentError, match="unreadable research analysis"):
        agent.run_research("Example")
