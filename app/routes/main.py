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
