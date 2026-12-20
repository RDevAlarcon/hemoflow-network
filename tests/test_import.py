from app.main import app


def test_app_imports_and_health_route_exists():
    assert app.title == "HemoFlow Network"
    assert any(route.path == "/health" for route in app.routes)
