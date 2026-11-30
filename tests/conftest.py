import pytest
from app import create_app
from app.config import TestConfig
from app.models import db


@pytest.fixture
def app():
    app = create_app(TestConfig)
    yield app
    with app.app_context():
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_headers(client):
    res = client.post(
        "/api/auth/register",
        json={
            "username": "vansh_test",
            "email": "vansh@example.com",
            "password": "password123",
        },
    )
    token = res.get_json()["token"]
    return {"Authorization": f"Bearer {token}"}
