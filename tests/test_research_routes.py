from app import create_app
from agent.research_agent import AmbiguousCompanyError, ResearchAgentError
from routes import research_routes


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    DATABASE_PATH = ":memory:"


def client():
    return create_app(TestConfig).test_client()


def test_research_route_returns_agent_result(monkeypatch):
    expected = {"status": "complete", "company": {"name": "Example"}, "report": {}}
    monkeypatch.setattr(research_routes, "run_research", lambda company, objective: expected)

    response = client().post(
        "/api/research",
        json={"company": "example.org", "research_objective": "Check growth"},
    )

    assert response.status_code == 200
    assert response.get_json() == expected


def test_research_route_rejects_invalid_json_body():
    response = client().post("/api/research", data="not-json", content_type="application/json")

    assert response.status_code == 400
    assert response.get_json()["error"]["code"] == "invalid_json"


def test_research_route_returns_ambiguous_candidates(monkeypatch):
    error = AmbiguousCompanyError(
        "ambiguous_company",
        "Choose a specific company.",
        http_status=409,
        details={"company_candidates": [{"name": "One"}, {"name": "Two"}]},
    )
    monkeypatch.setattr(research_routes, "run_research", lambda *_args: (_ for _ in ()).throw(error))

    response = client().post("/api/research", json={"company": "Example"})

    assert response.status_code == 409
    assert len(response.get_json()["error"]["company_candidates"]) == 2


def test_research_route_maps_rate_limit(monkeypatch):
    error = ResearchAgentError(
        "crustdata_rate_limited",
        "Rate limit reached.",
        http_status=429,
        details={"retry_after_seconds": 20},
    )
    monkeypatch.setattr(research_routes, "run_research", lambda *_args: (_ for _ in ()).throw(error))

    response = client().post("/api/research", json={"company": "Example"})

    assert response.status_code == 429
    assert response.get_json()["error"]["retry_after_seconds"] == 20


def test_research_route_hides_internal_exceptions(monkeypatch):
    monkeypatch.setattr(
        research_routes,
        "run_research",
        lambda *_args: (_ for _ in ()).throw(RuntimeError("secret internal details")),
    )

    response = client().post("/api/research", json={"company": "Example"})

    assert response.status_code == 500
    assert "secret internal details" not in response.get_data(as_text=True)
