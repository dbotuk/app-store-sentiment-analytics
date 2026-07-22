import pytest
from fastapi.testclient import TestClient

from app import main
from app.main import app


def test_health_check() -> None:
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_lifespan_preloads_sentiment_model(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    monkeypatch.setattr(main, "init_db", lambda: calls.append("init_db"))
    monkeypatch.setattr(
        main,
        "preload_sentiment_model",
        lambda: calls.append("preload_sentiment_model"),
    )

    with TestClient(main.create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert calls == ["init_db", "preload_sentiment_model"]
