def test_home_returns_200(client):
    response = client.get("/")
    assert response.status_code == 200


def test_jobs_returns_200(client):
    response = client.get("/jobs")
    assert response.status_code == 200


def test_chart_returns_200(client):
    response = client.get("/chart")
    assert response.status_code == 200
