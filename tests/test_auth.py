def test_register_and_me_success(client):
    res = client.post(
        "/api/auth/register",
        json={
            "username": "alice",
            "email": "alice@example.com",
            "password": "securepassword",
        },
    )
    assert res.status_code == 201
    body = res.get_json()
    assert body["user"]["username"] == "alice"
    assert "token" in body

    me_res = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {body['token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.get_json()["user"]["email"] == "alice@example.com"


def test_register_validation_and_duplicate(client):
    bad = client.post(
        "/api/auth/register",
        json={"username": "ab", "email": "invalid", "password": "123"},
    )
    assert bad.status_code == 400

    first = client.post(
        "/api/auth/register",
        json={"username": "bob", "email": "bob@example.com", "password": "password123"},
    )
    assert first.status_code == 201

    dup = client.post(
        "/api/auth/register",
        json={"username": "bob", "email": "bob@example.com", "password": "password123"},
    )
    assert dup.status_code == 409


def test_login_invalid_and_valid(client):
    client.post(
        "/api/auth/register",
        json={"username": "charlie", "email": "charlie@example.com", "password": "secret123"},
    )

    bad_login = client.post(
        "/api/auth/login",
        json={"username": "charlie", "password": "wrongpassword"},
    )
    assert bad_login.status_code == 401

    good_login = client.post(
        "/api/auth/login",
        json={"username": "charlie", "password": "secret123"},
    )
    assert good_login.status_code == 200
    assert "token" in good_login.get_json()


def test_invalid_bearer_token_and_logout(client):
    res = client.get("/api/auth/me", headers={"Authorization": "Bearer not-a-valid-jwt"})
    assert res.status_code == 401

    logout_res = client.post("/api/auth/logout")
    assert logout_res.status_code == 200
