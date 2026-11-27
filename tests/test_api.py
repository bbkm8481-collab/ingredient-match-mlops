import pytest
from fastapi.testclient import TestClient
from prometheus_client.parser import text_string_to_metric_families

from ingredient_match.api.main import create_app
from ingredient_match.modeling.recommender import Recommender


def sample(text: str, name: str, **labels: str) -> float:
    """Read one Prometheus sample without depending on label order in the text format."""
    for family in text_string_to_metric_families(text):
        for item in family.samples:
            if item.name == name and item.labels == labels:
                return item.value
    raise AssertionError(f"Missing sample {name} {labels}")


def test_prediction_health_and_metrics(model: Recommender, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_GIT_COMMIT", "abc123")
    with TestClient(create_app(model)) as client:
        health = client.get("/health").json()
        assert health["status"] == "ok"
        assert health["git_commit"] == "abc123"
        response = client.post("/similar", json={"ingredient": "apple", "top_k": 2})
        assert response.status_code == 200
        assert response.json()["model_version"] == "test"
        assert len(response.json()["matches"]) == 2
        assert client.post("/similar", json={"ingredient": "zzzzzzzzz"}).status_code == 404
        text = client.get("/metrics").text
        assert sample(text, "ingredient_http_requests_total", route="/similar", status="200") == 1
        assert sample(text, "ingredient_http_errors_total", route="/similar", kind="client") == 1
        assert sample(text, "ingredient_http_request_duration_seconds_count", route="/similar") == 2


@pytest.mark.parametrize(
    "payload",
    [
        {"ingredient": " "},
        {"ingredient": "a" * 201},
        {"ingredient": "apple", "top_k": 11},
        {"ingredient": "apple", "top_k": True},
        {"ingredient": "apple", "extra": 1},
    ],
)
def test_invalid_inputs(model: Recommender, payload: dict) -> None:
    with TestClient(create_app(model)) as client:
        assert client.post("/similar", json=payload).status_code == 422


def test_server_errors_are_observable(model: Recommender, monkeypatch: pytest.MonkeyPatch) -> None:
    def broken(query: str, top_k: int) -> dict:
        raise RuntimeError("test failure")

    monkeypatch.setattr(model, "similar", broken)
    with TestClient(create_app(model), raise_server_exceptions=False) as client:
        assert client.post("/similar", json={"ingredient": "apple"}).status_code == 500
        text = client.get("/metrics").text
        assert sample(text, "ingredient_http_errors_total", route="/similar", kind="server") == 1
