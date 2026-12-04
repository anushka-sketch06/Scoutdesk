"""Small, bounded HTTP client for Olostep's documented web endpoints."""

import ipaddress
import logging
import os
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import requests
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "https://api.olostep.com/v1"
REQUEST_TIMEOUT = (5, 25)  # connect timeout, response timeout in seconds
MAX_SEARCH_RESULTS = 25
MAX_MARKDOWN_CHARS = 3_000

# Load the project's root .env regardless of the shell's current directory.
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")

logger = logging.getLogger(__name__)


class OlostepClientError(Exception):
    """Safe provider error; it never contains credentials or response bodies."""

    def __init__(self, message: str, *, code: str = "olostep_error", status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


def _api_key() -> str:
    key = os.getenv("OLOSTEP_API_KEY")
    if not key:
        raise OlostepClientError(
            "OLOSTEP_API_KEY is not set. Add it to the project's root .env file.",
            code="missing_api_key",
        )
    return key


def _post_json(endpoint: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Make one authenticated request and return a validated JSON object."""
    headers = {
        "Authorization": f"Bearer {_api_key()}",
        "Content-Type": "application/json",
    }
    try:
        response = requests.post(
            f"{BASE_URL}{endpoint}",
            headers=headers,
            json=payload,
            timeout=REQUEST_TIMEOUT,
        )
    except requests.Timeout:
        logger.warning("Olostep request timed out (endpoint=%s)", endpoint)
        raise OlostepClientError(
            "Olostep took too long to respond.", code="timeout"
        ) from None
    except requests.RequestException:
        # Transport exception text can include request metadata; do not log it.
        logger.warning("Olostep network request failed (endpoint=%s)", endpoint)
        raise OlostepClientError(
            "Could not reach Olostep. Check your internet connection and try again.",
            code="network_error",
        ) from None

    status = response.status_code
    if status == 429:
        logger.warning("Olostep rate limit reached (endpoint=%s)", endpoint)
        raise OlostepClientError(
            "Olostep rate limit reached. Please wait before trying again.",
            code="rate_limited",
            status_code=status,
        )
    if status == 402:
        logger.warning("Olostep credits unavailable (endpoint=%s)", endpoint)
        raise OlostepClientError(
            "Olostep reports insufficient credits.", code="credits_unavailable", status_code=status
        )
    if status in (401, 403):
        logger.warning("Olostep rejected credentials or access (endpoint=%s, status=%s)", endpoint, status)
        raise OlostepClientError(
            "Olostep rejected the API key or denied access. Check OLOSTEP_API_KEY and endpoint permissions.",
            code="authentication_error",
            status_code=status,
        )
    if not 200 <= status < 300:
        logger.warning("Olostep request failed (endpoint=%s, status=%s)", endpoint, status)
        raise OlostepClientError(
            "Olostep could not complete the request.", code="provider_error", status_code=status
        )

    try:
        data = response.json()
    except (requests.JSONDecodeError, ValueError):
        logger.warning("Olostep returned invalid JSON (endpoint=%s)", endpoint)
        raise OlostepClientError(
            "Olostep returned an unreadable response.", code="invalid_json", status_code=status
        ) from None
    if not isinstance(data, dict):
        raise OlostepClientError(
            "Olostep returned an unexpected response structure.", code="invalid_response", status_code=status
        )
    return data


def is_public_http_url(value: Any) -> bool:
    """Accept ordinary public HTTP(S) links from search results only."""
    if not isinstance(value, str) or len(value) > 2_000:
        return False
    try:
        parsed = urlsplit(value)
        host = parsed.hostname
        if parsed.scheme not in ("http", "https") or not host or parsed.username or parsed.password:
            return False
        normalized_host = host.rstrip(".").lower()
        if normalized_host in {"localhost", "localhost.localdomain"} or normalized_host.endswith(".local"):
            return False
        try:
            ip = ipaddress.ip_address(normalized_host)
        except ValueError:
            return True
        return ip.is_global
    except ValueError:
        return False


def search_web(query: str, *, limit: int = 8) -> list[dict[str, str]]:
    """Search public web pages; Olostep documents query and limit on this endpoint."""
    if not isinstance(query, str) or not query.strip():
        raise ValueError("query must be a non-empty string")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= MAX_SEARCH_RESULTS:
        raise ValueError(f"limit must be an integer from 1 to {MAX_SEARCH_RESULTS}")

    payload = _post_json("/searches", {"query": query.strip()[:1_000], "limit": limit})
    result = payload.get("result")
    links = result.get("links") if isinstance(result, dict) else None
    if not isinstance(links, list):
        raise OlostepClientError(
            "Olostep search returned no usable links field.", code="invalid_search_response"
        )

    normalized: list[dict[str, str]] = []
    for link in links[:limit]:
        if not isinstance(link, dict) or not is_public_http_url(link.get("url")):
            continue
        title = link.get("title") if isinstance(link.get("title"), str) else ""
        description = link.get("description") if isinstance(link.get("description"), str) else ""
        normalized.append({
            "url": link["url"],
            "title": title.strip()[:300],
            "description": description.strip()[:600],
        })
    return normalized


def scrape_markdown(url: str) -> str:
    """Scrape one public URL in Markdown using Olostep's documented Scrape API."""
    if not is_public_http_url(url):
        raise ValueError("url must be a public HTTP or HTTPS URL")
    payload = _post_json(
        "/scrapes",
        {"url_to_scrape": url, "formats": ["markdown"]},
    )
    result = payload.get("result")
    markdown = result.get("markdown_content") if isinstance(result, dict) else None
    if not isinstance(markdown, str) or not markdown.strip():
        raise OlostepClientError(
            "Olostep did not return Markdown content for this page.", code="empty_scrape"
        )
    return markdown.strip()[:MAX_MARKDOWN_CHARS]
