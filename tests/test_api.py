from fastapi.testclient import TestClient
from app.main import app


def test_openapi_and_health():
    client = TestClient(app)
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/health").status_code == 200
