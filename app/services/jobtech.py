"""
JobTech (Sweden) job search API — fetch and normalize job hits.

Docs / API: https://jobsearch.api.jobtechdev.se/
"""
from __future__ import annotations

import json
import os
from typing import Any

import requests
from dotenv import load_dotenv

load_dotenv()

DEFAULT_SEARCH_URL = "https://jobsearch.api.jobtechdev.se/search"
DEFAULT_TIMEOUT = 10.0


def _search_url() -> str:
    return os.getenv("JOBTECH_SEARCH_URL", DEFAULT_SEARCH_URL).strip() or DEFAULT_SEARCH_URL


def fetch_job_hits(
    keyword: str = "devops",
    limit: int = 50,
    offset: int = 0,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[list[dict[str, Any]], str | None]:
    """
    GET jobs from JobTech search API. Returns (raw_hits, error_message).

    On any failure, raw_hits is [] and error_message explains what went wrong.
    """
    keyword = (keyword or "").strip() or "devops"
    if limit < 1:
        limit = 1
    if limit > 100:
        limit = 100
    if offset < 0:
        offset = 0

    params = {"q": keyword, "limit": limit, "offset": offset}
    url = _search_url()

    try:
        response = requests.get(url, params=params, timeout=timeout)
    except requests.Timeout:
        return [], f"Request timed out after {timeout}s"
    except requests.RequestException as exc:
        return [], f"Network error: {exc!s}"

    if not response.ok:
        return [], f"HTTP {response.status_code}: {response.reason}"

    try:
        payload = response.json()
    except json.JSONDecodeError:
        return [], "Response was not valid JSON"

    if not isinstance(payload, dict):
        return [], "Top-level JSON was not an object"

    hits = payload.get("hits")
    if hits is None:
        return [], "Missing 'hits' in API response"
    if not isinstance(hits, list):
        return [], "'hits' was not a list"

    clean: list[dict[str, Any]] = []
    for item in hits:
        if isinstance(item, dict):
            clean.append(item)
    return clean, None


def normalize_job_hit(hit: dict[str, Any]) -> dict[str, Any]:
    """
    Map one API hit to a flat dict with stable keys for tables/DataFrames.

    Missing nested fields become None instead of raising.
    """
    employer = hit.get("employer") if isinstance(hit.get("employer"), dict) else {}
    workplace = (
        hit.get("workplace_address")
        if isinstance(hit.get("workplace_address"), dict)
        else {}
    )
    employment = (
        hit.get("employment_type")
        if isinstance(hit.get("employment_type"), dict)
        else {}
    )
    duration = hit.get("duration") if isinstance(hit.get("duration"), dict) else {}

    return {
        "Title": hit.get("headline"),
        "Employer": employer.get("name"),
        "City": workplace.get("municipality"),
        "Published": hit.get("publication_date"),
        "Employment": employment.get("label"),
        "Duration": duration.get("label"),
        "Experience Required": hit.get("experience_required"),
        "Apply URL": hit.get("webpage_url"),
    }


def fetch_normalized_jobs(
    keyword: str = "devops",
    limit: int = 50,
    offset: int = 0,
    *,
    timeout: float = DEFAULT_TIMEOUT,
) -> tuple[list[dict[str, Any]], str | None]:
    """
    Fetch from API and normalize each hit. Returns (jobs, error_message).

    Skips non-dict entries in 'hits'. On API/transport errors, jobs is [].
    """
    raw_hits, err = fetch_job_hits(keyword, limit, offset, timeout=timeout)
    if err is not None:
        return [], err

    normalized = [normalize_job_hit(h) for h in raw_hits]
    return normalized, None
