import pytest

from app import create_app

# Minimal fake rows so /jobs renders and /chart can build city counts without the real API.
_SAMPLE_JOBS = [
    {
        "Title": "DevOps Engineer",
        "Employer": "Acme AB",
        "City": "Stockholm",
        "Published": "2024-01-01",
        "Apply URL": "https://example.com/job/1",
    },
    {
        "Title": "Platform Engineer",
        "Employer": "Beta AB",
        "City": "Göteborg",
        "Published": "2024-01-02",
        "Apply URL": "",
    },
]


def _fake_fetch_normalized_jobs(keyword: str, limit: int):
    """Stub used in tests; signature matches app.services.jobtech.fetch_normalized_jobs."""
    n = max(0, min(limit, len(_SAMPLE_JOBS)))
    return _SAMPLE_JOBS[:n], None


@pytest.fixture
def app():
    flask_app = create_app()
    flask_app.config.update(TESTING=True)
    return flask_app


@pytest.fixture
def client(app, monkeypatch):
    # Patch where the blueprint uses the function (already imported there).
    monkeypatch.setattr(
        "app.routes.main.fetch_normalized_jobs",
        _fake_fetch_normalized_jobs,
    )
    return app.test_client()
