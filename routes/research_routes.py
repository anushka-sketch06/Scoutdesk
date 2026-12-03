"""HTTP endpoints for ScoutDesk research requests."""

from flask import Blueprint, jsonify, request

from agent.research_agent import ResearchAgentError, run_research

research_bp = Blueprint("research", __name__)


@research_bp.post("/api/research")
def research():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error={"code": "invalid_json", "message": "Send a JSON request body."}), 400

    company = payload.get("company")
    objective = payload.get("research_objective")
    try:
        result = run_research(company, objective)
        return jsonify(result), 200
    except ResearchAgentError as error:
        body = {
            "error": {
                "code": error.code,
                "message": str(error),
                **error.details,
            }
        }
        return jsonify(body), error.http_status
    except Exception:
        # Avoid leaking internal exceptions, model prompts, or request metadata.
        return jsonify(
            error={
                "code": "internal_error",
                "message": "ScoutDesk could not complete this research request. Please try again.",
            }
        ), 500
