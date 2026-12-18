from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health() -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_ping() -> None:
    resp = client.get("/ping")
    assert resp.status_code == 200
    assert resp.json() == {"status": "pong"}


def test_create_and_list_tasks() -> None:
    resp = client.post("/tasks", params={"title": "Write unit test"})
    assert resp.status_code == 201
    created = resp.json()
    assert created["title"] == "Write unit test"
    assert created["done"] is False

    tasks_resp = client.get("/tasks")
    assert tasks_resp.status_code == 200
    assert any(t["id"] == created["id"] for t in tasks_resp.json())