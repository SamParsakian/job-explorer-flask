from collections import Counter
from typing import Any

from flask import Blueprint, render_template, request

from app.services.jobtech import fetch_normalized_jobs

bp = Blueprint("main", __name__)


def _parse_limit() -> int:
    raw_limit = request.args.get("limit", default="50")
    try:
        limit = int(raw_limit)
    except (TypeError, ValueError):
        limit = 50
    return max(1, min(100, limit))


def _parse_keyword() -> str:
    raw_keyword = request.args.get("keyword", default="devops")
    keyword = (raw_keyword or "").strip()
    return keyword or "devops"


def _load_devops_jobs(limit: int) -> tuple[list[dict[str, Any]], str | None]:
    # Keep keyword + job loading in one place for reuse across routes.
    return fetch_normalized_jobs(keyword="devops", limit=limit)


def _load_jobs(keyword: str, limit: int) -> tuple[list[dict[str, Any]], str | None]:
    return fetch_normalized_jobs(keyword=keyword, limit=limit)


def _jobs_user_message(api_error: str | None, rows: list[dict[str, Any]]) -> str | None:
    if api_error:
        return f"We could not load jobs right now. Details: {api_error}"
    if not rows:
        return "No jobs were returned for this search."
    return None


def _jobs_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    total_jobs = len(rows)

    city_counts = Counter((job.get("City") or "Unknown") for job in rows)
    top_city = city_counts.most_common(1)[0][0] if city_counts else None

    employers = {job.get("Employer") for job in rows if job.get("Employer")}
    company_count = len(employers)

    return {
        "total_jobs": total_jobs,
        "top_city": top_city or "—",
        "company_count": company_count,
    }


@bp.get("/")
def home():
    stats_limit = 25
    rows, api_error = _load_devops_jobs(stats_limit)

    summary_error = api_error
    stats = _jobs_summary(rows) if api_error is None else None

    return render_template(
        "index.html",
        stats=stats,
        summary_error=summary_error,
        stats_limit=stats_limit,
    )


@bp.get("/jobs")
def jobs():
    keyword = _parse_keyword()
    limit = _parse_limit()
    rows, api_error = _load_jobs(keyword=keyword, limit=limit)
    user_message = _jobs_user_message(api_error, rows)

    return render_template(
        "jobs.html",
        jobs=rows,
        user_message=user_message,
        keyword=keyword,
        limit=limit,
    )


@bp.get("/chart")
def chart():
    keyword = _parse_keyword()
    limit = _parse_limit()
    rows, api_error = _load_jobs(keyword=keyword, limit=limit)

    is_api_error = api_error is not None
    user_message = None
    chart_html = None

    if api_error:
        user_message = _jobs_user_message(api_error, rows)
    elif not rows:
        user_message = _jobs_user_message(api_error, rows)
    else:
        # Group by city and count occurrences (top 10 for readability).
        city_counts = Counter((job.get("City") or "Unknown") for job in rows)
        top = city_counts.most_common(10)

        if not top:
            user_message = "No city data available to build a chart."
        else:
            import plotly.graph_objects as go
            import plotly.io as pio

            cities = [city for city, _count in top]
            counts = [count for _city, count in top]

            fig = go.Figure(data=[go.Bar(x=cities, y=counts)])
            fig.update_layout(
                title=f'Job ads by city (top 10) — search: "{keyword}"',
                xaxis_title="City",
                yaxis_title="Jobs",
                height=520,
                margin=dict(l=20, r=20, t=60, b=20),
            )
            chart_html = pio.to_html(
                fig, full_html=False, include_plotlyjs="cdn")

    return render_template(
        "chart.html",
        chart_html=chart_html,
        user_message=user_message,
        is_api_error=is_api_error,
        keyword=keyword,
        limit=limit,
    )
