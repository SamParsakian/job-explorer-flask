from collections import Counter

from flask import Blueprint, render_template, request

from app.services.jobtech import fetch_normalized_jobs

bp = Blueprint("main", __name__)


@bp.get("/")
def home():
    return render_template("index.html")


@bp.get("/jobs")
def jobs():
    raw_limit = request.args.get("limit", default="50")
    try:
        limit = int(raw_limit)
    except (TypeError, ValueError):
        limit = 50
    if limit < 1:
        limit = 1
    if limit > 100:
        limit = 100

    rows, api_error = fetch_normalized_jobs(keyword="devops", limit=limit)

    user_message = None
    if api_error:
        user_message = (
            "We could not load jobs right now. "
            f"Details: {api_error}"
        )
    elif not rows:
        user_message = "No jobs were returned for this search."

    return render_template(
        "jobs.html",
        jobs=rows,
        user_message=user_message,
        limit=limit,
    )


@bp.get("/chart")
def chart():
    raw_limit = request.args.get("limit", default="50")
    try:
        limit = int(raw_limit)
    except (TypeError, ValueError):
        limit = 50
    if limit < 1:
        limit = 1
    if limit > 100:
        limit = 100

    rows, api_error = fetch_normalized_jobs(keyword="devops", limit=limit)

    is_api_error = api_error is not None
    user_message = None
    chart_html = None

    if api_error:
        user_message = (
            "We could not load jobs right now. "
            f"Details: {api_error}"
        )
    elif not rows:
        user_message = "No jobs were returned for this search."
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
                title="DevOps job ads by city (top 10)",
                xaxis_title="City",
                yaxis_title="Jobs",
                height=520,
                margin=dict(l=20, r=20, t=60, b=20),
            )
            chart_html = pio.to_html(fig, full_html=False, include_plotlyjs="cdn")

    return render_template(
        "chart.html",
        chart_html=chart_html,
        user_message=user_message,
        is_api_error=is_api_error,
        limit=limit,
    )
