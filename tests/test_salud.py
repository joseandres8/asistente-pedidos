from fastapi.testclient import TestClient

from app.main import app


def test_salud() -> None:
    assert TestClient(app).get("/salud").json() == {"estado": "ok"}
