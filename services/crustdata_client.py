"""Small, safe client for Crustdata's documented company endpoints."""

import logging
import os
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from typing import Any

import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://api.crustdata.com"
API_VERSION = "2025-11-01"
REQUEST_TIMEOUT = (5, 30)  # connect timeout, response timeout in seconds

# Load the root .env independent of the terminal's current directory.
# By default, python-dotenv leaves already-set environment variables in place.
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)


class CrustdataClientError(Exception):
    """A safe, user-facing error raised by the Crustdata client."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retry_after = retry_after


def _api_key() -> str:
    api_key = os.getenv("CRUSTDATA_API_KEY")
    if not api_key:
        raise CrustdataClientError(
            "CRUSTDATA_API_KEY is not set. Add it to the project's root .env file."
        )
    return api_key


def _retry_after_seconds(value: str | None) -> float | None:
    """Read Retry-After as seconds or an HTTP date, when supplied."""
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
            if retry_at.tzinfo is None:
                retry_at = retry_at.replace(tzinfo=timezone.utc)
            return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


def _post_json(endpoint: str, payload: dict[str, Any]) -> Any:
    """Send one authenticated request and return the decoded JSON response."""
    headers = {
        "Authorization": f"Bearer {_api_key()}",
        "x-api-version": API_VERSION,
        "Content-Type": "application/json",
    }
    url = f"{BASE_URL}{endpoint}"

    try:
        response = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.Timeout:
        logger.warning("Crustdata request timed out (endpoint=%s)", endpoint)
        raise CrustdataClientError(
            "Crustdata did not respond in time. Please try again."
        ) from None
    except requests.RequestException:
        # Do not log exception text: transport details can contain request data.
        logger.warning("Crustdata network request failed (endpoint=%s)", endpoint)
        raise CrustdataClientError(
            "Could not reach Crustdata. Check your internet connection and try again."
        ) from None

    status = response.status_code
    if status == 429:
        retry_after = _retry_after_seconds(response.headers.get("Retry-After"))
        logger.warning(
            "Crustdata rate limit reached (endpoint=%s, retry_after=%s)",
            endpoint,
            retry_after,
        )
        message = "Crustdata rate limit reached. Please wait before trying again."
        if retry_after is not None:
            message = (
                f"Crustdata rate limit reached. Retry after approximately "
                f"{retry_after:g} seconds."
            )
        raise CrustdataClientError(
            message,
            status_code=status,
            retry_after=retry_after,
        )

    if status in (401, 403):
        logger.warning("Crustdata rejected credentials or access (endpoint=%s, status=%s)", endpoint, status)
        raise CrustdataClientError(
            "Crustdata rejected the API key or denied access. Check the key and endpoint permissions.",
            status_code=status,
        )
    if status == 402:
        logger.warning("Crustdata credits unavailable (endpoint=%s)", endpoint)
        raise CrustdataClientError(
            "Crustdata reports insufficient credits. Check your account balance.",
            status_code=status,
        )
    if status == 400:
        logger.warning("Crustdata rejected the request (endpoint=%s, status=400)", endpoint)
        raise CrustdataClientError(
            "Crustdata rejected the request. Check the documented inputs and enabled fields.",
            status_code=status,
        )
    if status == 404:
        logger.info("Crustdata returned not found (endpoint=%s)", endpoint)
        raise CrustdataClientError(
            "Crustdata did not find the requested record.",
            status_code=status,
        )
    if status >= 500:
        logger.warning("Crustdata service error (endpoint=%s, status=%s)", endpoint, status)
        raise CrustdataClientError(
            "Crustdata is temporarily unavailable. Please try again later.",
            status_code=status,
        )
    if not 200 <= status < 300:
        logger.warning("Crustdata request failed (endpoint=%s, status=%s)", endpoint, status)
        raise CrustdataClientError(
            "Crustdata could not complete the request.",
            status_code=status,
        )

    try:
        return response.json()
    except (requests.JSONDecodeError, ValueError):
        logger.warning("Crustdata returned invalid JSON (endpoint=%s)", endpoint)
        raise CrustdataClientError(
            "Crustdata returned an unreadable response. Please try again."
        ) from None


def search_companies(query: str, *, limit: int = 5) -> dict[str, Any]:
    """Search companies using Crustdata's documented ranked search format.

    The returned object contains `companies`, `next_cursor`, and `total_count`
    as documented by Crustdata. This uses the hybrid search mode.
    """
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer from 1 to 100")

    payload = {
        "search": {"query": query.strip(), "mode": "hybrid"},
        "fields": [
            "crustdata_company_id",
            "basic_info.name",
            "basic_info.primary_domain",
            "basic_info.description",
        ],
        "limit": limit,
    }
    result = _post_json("/company/search", payload)
    if not isinstance(result, dict) or not isinstance(result.get("companies"), list):
        logger.warning("Crustdata search response had an unexpected shape")
        raise CrustdataClientError(
            "Crustdata returned an unexpected company search response."
        )
    return result


def identify_company(
    *,
    name: str | None = None,
    domain: str | None = None,
    exact_match: bool = False,
) -> list[dict[str, Any]]:
    """Identify a company by exactly one documented name or domain input.

    Crustdata returns a top-level array with one result row per identifier;
    each row contains `matched_on`, `match_type`, and `matches`.
    """
    supplied_name = name.strip() if isinstance(name, str) else ""
    supplied_domain = domain.strip() if isinstance(domain, str) else ""
    if bool(supplied_name) == bool(supplied_domain):
        raise ValueError("provide exactly one non-empty name or domain")

    if supplied_domain:
        payload: dict[str, Any] = {"domains": [supplied_domain]}
    else:
        payload = {"names": [supplied_name]}
    if exact_match:
        payload["exact_match"] = True

    result = _post_json("/company/identify", payload)
    if not isinstance(result, list):
        logger.warning("Crustdata identify response had an unexpected shape")
        raise CrustdataClientError(
            "Crustdata returned an unexpected company identification response."
        )
    return result


def enrich_company(
    crustdata_company_id: int,
    *,
    fields: tuple[str, ...] = (
        "basic_info",
        "headcount",
        "funding",
        "locations",
        "taxonomy",
        "hiring",
        "news",
    ),
) -> list[dict[str, Any]]:
    """Enrich a Crustdata company ID with documented profile sections.

    Crustdata returns a top-level array with `matched_on`, `match_type`, and
    `matches`; the detailed company record is in `matches[].company_data`.
    """
    if isinstance(crustdata_company_id, bool) or not isinstance(crustdata_company_id, int):
        raise ValueError("crustdata_company_id must be an integer")
    if crustdata_company_id <= 0:
        raise ValueError("crustdata_company_id must be a positive integer")
    if not fields or any(not isinstance(field, str) or not field.strip() for field in fields):
        raise ValueError("fields must contain one or more non-empty field group names")

    payload = {
        "crustdata_company_ids": [crustdata_company_id],
        "fields": list(fields),
    }
    result = _post_json("/company/enrich", payload)
    if not isinstance(result, list):
        logger.warning("Crustdata enrich response had an unexpected shape")
        raise CrustdataClientError(
            "Crustdata returned an unexpected company enrichment response."
        )
    return result
