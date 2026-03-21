from collections import Counter
from html import escape as html_escape
from typing import Any

from flask import (
    Blueprint,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from app.services.jobtech import fetch_normalized_jobs
from app.services.send_email import email_is_configured, send_chart_summary_email

bp = Blueprint("main", __name__)


def _coerce_limit(raw: str | None) -> int:
    try:
        limit = int((raw or "50").strip())
    except (TypeError, ValueError):
        limit = 50
    return max(1, min(100, limit))


def _parse_limit() -> int:
    return _coerce_limit(request.args.get("limit"))


def _parse_keyword() -> tuple[str, bool]:
    """
    Returns (effective_keyword, keyword_was_empty_submission).

    If ?keyword= is omitted (e.g. first visit), uses devops and does not flag.
    If ?keyword= is present but blank after strip, uses devops and flags True.
    """
    if "keyword" not in request.args:
        return "devops", False
    raw = request.args.get("keyword") or ""
    stripped = raw.strip()
    if not stripped:
        return "devops", True
    return stripped, False


def _load_devops_jobs(limit: int) -> tuple[list[dict[str, Any]], str | None]:
    # Keep keyword + job loading in one place for reuse across routes.
    return fetch_normalized_jobs(keyword="devops", limit=limit)


def _load_jobs(keyword: str, limit: int) -> tuple[list[dict[str, Any]], str | None]:
    return fetch_normalized_jobs(keyword=keyword, limit=limit)


def _chart_summary_from_rows(rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Reuse chart logic: top city stats from normalized job rows (or None if no cities)."""
    city_counts = Counter((job.get("City") or "Unknown") for job in rows)
    top = city_counts.most_common(10)
    if not top:
        return None
    top_city_name, top_city_count = top[0]
    return {
        "top_city": top_city_name or "Unknown",
        "top_city_count": top_city_count,
        "total_jobs": len(rows),
    }


def _page_context(
    keyword: str,
    limit: int,
    rows: list[dict[str, Any]],
    *,
    keyword_was_empty_submission: bool,
) -> dict[str, Any]:
    """Shared template context: search params + result count (+ empty-keyword note)."""
    return {
        "keyword": keyword,
        "limit": limit,
        "result_count": len(rows),
        "keyword_was_empty_submission": keyword_was_empty_submission,
    }


def _alert_jobs(api_error: str | None, rows: list[dict[str, Any]]) -> tuple[str | None, bool]:
    """User-facing message for /jobs and is_api_error for banner styling."""
    if api_error:
        return (
            "We couldn’t load job listings right now — the JobTech API may be busy or unreachable. "
            "Check your connection and try again. "
            f"(Technical detail: {api_error})",
            True,
        )
    if not rows:
        return (
            "No job listings matched this search. Try a broader keyword or raise the limit (1–100).",
            False,
        )
    return None, False


def _alert_chart(
    api_error: str | None,
    rows: list[dict[str, Any]],
    *,
    no_city_data: bool,
) -> tuple[str | None, bool]:
    """User-facing message for /chart and is_api_error for banner styling."""
    if api_error:
        return (
            "We couldn’t load chart data — the JobTech API may be busy or unreachable. "
            "Check your connection and try again. "
            f"(Technical detail: {api_error})",
            True,
        )
    if not rows:
        return (
            "No listings matched this search, so there’s nothing to chart. "
            "Try another keyword or a higher limit.",
            False,
        )
    if no_city_data:
        return (
            "We got results, but none include a city we can group for this chart. "
            "Try a different keyword.",
            False,
        )
    return None, False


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
    keyword, keyword_was_empty = _parse_keyword()
    limit = _parse_limit()
    rows, api_error = _load_jobs(keyword=keyword, limit=limit)
    user_message, is_api_error = _alert_jobs(api_error, rows)
    page_ctx = _page_context(
        keyword,
        limit,
        rows,
        keyword_was_empty_submission=keyword_was_empty,
    )

    return render_template(
        "jobs.html",
        jobs=rows,
        user_message=user_message,
        is_api_error=is_api_error,
        **page_ctx,
    )


@bp.get("/chart")
def chart():
    keyword, keyword_was_empty = _parse_keyword()
    limit = _parse_limit()
    rows, api_error = _load_jobs(keyword=keyword, limit=limit)

    user_message = None
    is_api_error = False
    chart_html = None
    chart_summary: dict[str, Any] | None = None

    if api_error:
        user_message, is_api_error = _alert_chart(api_error, rows, no_city_data=False)
    elif not rows:
        user_message, is_api_error = _alert_chart(api_error, rows, no_city_data=False)
    else:
        city_counts = Counter((job.get("City") or "Unknown") for job in rows)
        top = city_counts.most_common(10)

        if not top:
            user_message, is_api_error = _alert_chart(api_error, rows, no_city_data=True)
        else:
            import plotly.graph_objects as go
            import plotly.io as pio

            chart_summary = {
                "top_city": top[0][0] or "Unknown",
                "top_city_count": top[0][1],
                "total_jobs": len(rows),
            }

            # Horizontal bars: list cities low → high so the #1 city appears at the top.
            top_low_to_high = list(reversed(top))
            cities = [c or "Unknown" for c, _ in top_low_to_high]
            counts = [n for _, n in top_low_to_high]

            safe_kw = html_escape(keyword)
            fig = go.Figure(
                data=[
                    go.Bar(
                        x=counts,
                        y=cities,
                        orientation="h",
                        marker=dict(color="#2563eb", line=dict(width=0)),
                        text=[str(n) for n in counts],
                        textposition="outside",
                        cliponaxis=False,
                    )
                ]
            )
            fig.update_layout(
                title=dict(
                    text=(
                        f"<b>Top municipalities</b><br>"
                        f"<sup>Search: {safe_kw} · {len(rows)} listings returned · "
                        f"{len(top)} cities shown (highest first)</sup>"
                    ),
                    x=0,
                    xanchor="left",
                    font=dict(size=15),
                ),
                xaxis=dict(
                    title="Number of listings",
                    showgrid=True,
                    gridcolor="rgba(0,0,0,0.08)",
                    zeroline=False,
                ),
                yaxis=dict(title="", automargin=True),
                height=min(640, 140 + len(top) * 34),
                margin=dict(l=8, r=56, t=72, b=40),
                plot_bgcolor="rgba(0,0,0,0.02)",
                paper_bgcolor="#ffffff",
                bargap=0.35,
            )
            chart_html = pio.to_html(
                fig, full_html=False, include_plotlyjs="cdn")

    page_ctx = _page_context(
        keyword,
        limit,
        rows,
        keyword_was_empty_submission=keyword_was_empty,
    )

    return render_template(
        "chart.html",
        chart_html=chart_html,
        chart_summary=chart_summary,
        user_message=user_message,
        is_api_error=is_api_error,
        email_configured=email_is_configured(),
        **page_ctx,
    )


@bp.post("/chart/email-summary")
def chart_email_summary():
    """POST from chart page: re-fetch jobs and email a short plain-text summary."""
    keyword = (request.form.get("keyword") or "").strip() or "devops"
    limit = _coerce_limit(request.form.get("limit"))
    redirect_target = redirect(url_for("main.chart", keyword=keyword, limit=limit))

    rows, api_error = _load_jobs(keyword=keyword, limit=limit)
    if api_error:
        flash(f"Could not load data to email: {api_error}", "error")
        return redirect_target
    if not rows:
        flash("No listings to email for that search.", "error")
        return redirect_target

    summary = _chart_summary_from_rows(rows)
    if summary is None:
        flash("No city data to include in the email for that search.", "error")
        return redirect_target

    if not email_is_configured():
        flash(
            "Email is not configured. Set SMTP_HOST, SMTP_USER, and SMTP_PASSWORD "
            "in your environment.",
            "error",
        )
        return redirect_target

    ok, err = send_chart_summary_email(keyword=keyword, limit=limit, summary=summary)
    if ok:
        flash("Summary email sent.", "success")
    else:
        flash(f"Could not send email: {err}", "error")

    return redirect_target
