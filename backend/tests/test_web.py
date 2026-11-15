from __future__ import annotations

from fastapi.testclient import TestClient

from designdojo.main import app

client = TestClient(app)


def test_static_web_serving():
    """Verifies that the compiled static Next.js frontend is served at root."""
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    assert "DesignDojo" in response.text


def test_get_and_update_config():
    """Verifies GET /api/config and POST /api/config BYOK configuration."""
    # Test GET
    get_res = client.get("/api/config")
    assert get_res.status_code == 200
    data = get_res.json()
    assert "provider" in data
    assert "model" in data
    assert "has_key" in data

    # Test POST update
    post_res = client.post(
        "/api/config",
        json={
            "provider": "openrouter",
            "model": "openai/gpt-4o-mini",
            "base_url": "https://openrouter.ai/api/v1",
        },
    )
    assert post_res.status_code == 200
    post_data = post_res.json()
    assert post_data["status"] == "updated"
    assert post_data["provider"] == "openrouter"


def test_problems_metadata():
    """Verifies that /interview/problems returns rich details for frontend cards."""
    res = client.get("/interview/problems")
    assert res.status_code == 200
    data = res.json()
    assert "problems" in data
    assert "details" in data
    assert len(data["details"]) >= 3
    first = data["details"][0]
    assert "id" in first
    assert "title" in first
    assert "belt" in first
