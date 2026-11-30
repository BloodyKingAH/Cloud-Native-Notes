def test_health_and_metrics_endpoints(client):
    health_res = client.get("/health")
    assert health_res.status_code == 200
    data = health_res.get_json()
    assert data["status"] == "healthy"
    assert data["database"] == "connected"

    metrics_res = client.get("/metrics")
    assert metrics_res.status_code == 200
    assert b"notes_http_requests_total" in metrics_res.data


def test_ui_homepage_loads(client):
    res = client.get("/")
    assert res.status_code == 200
    assert b"CloudNotes" in res.data


def test_notes_require_authentication(client):
    res = client.get("/api/notes")
    assert res.status_code == 401


def test_full_notes_crud_and_search(client, auth_headers):
    # Create
    create_res = client.post(
        "/api/notes",
        headers=auth_headers,
        json={
            "title": "Kubernetes Lab Notes",
            "content": "Deployment, Service, ConfigMap, Secret, and PV/PVC.",
            "category": "DevOps",
            "tags": ["k8s", "devops"],
        },
    )
    assert create_res.status_code == 201
    note = create_res.get_json()["note"]
    note_id = note["id"]
    assert note["tags"] == ["k8s", "devops"]

    # List & Search
    list_res = client.get("/api/notes?q=Kubernetes&category=DevOps", headers=auth_headers)
    assert list_res.status_code == 200
    assert list_res.get_json()["count"] == 1

    # Read Single
    get_res = client.get(f"/api/notes/{note_id}", headers=auth_headers)
    assert get_res.status_code == 200
    assert get_res.get_json()["note"]["title"] == "Kubernetes Lab Notes"

    # Update
    upd_res = client.put(
        f"/api/notes/{note_id}",
        headers=auth_headers,
        json={"title": "K8s Capstone Notes", "tags": "k8s, helm, argocd"},
    )
    assert upd_res.status_code == 200
    assert upd_res.get_json()["note"]["title"] == "K8s Capstone Notes"
    assert upd_res.get_json()["note"]["tags"] == ["k8s", "helm", "argocd"]

    # Delete
    del_res = client.delete(f"/api/notes/{note_id}", headers=auth_headers)
    assert del_res.status_code == 200

    # Verify 404 after delete
    missing_res = client.get(f"/api/notes/{note_id}", headers=auth_headers)
    assert missing_res.status_code == 404


def test_note_validation_and_user_isolation(client, auth_headers):
    # Empty title returns 400
    bad_note = client.post(
        "/api/notes",
        headers=auth_headers,
        json={"title": "", "content": "Missing title"},
    )
    assert bad_note.status_code == 400

    # User A creates a private note
    created = client.post(
        "/api/notes",
        headers=auth_headers,
        json={"title": "Private Note", "content": "Top secret study plan"},
    )
    note_id = created.get_json()["note"]["id"]

    # User B registers and tries to access/delete User A's note -> 403 Forbidden
    user_b = client.post(
        "/api/auth/register",
        json={"username": "other_user", "email": "other@example.com", "password": "password123"},
    )
    headers_b = {"Authorization": f"Bearer {user_b.get_json()['token']}"}

    assert client.get(f"/api/notes/{note_id}", headers=headers_b).status_code == 403
    assert client.put(f"/api/notes/{note_id}", headers=headers_b, json={"title": "Hacked"}).status_code == 403
    assert client.delete(f"/api/notes/{note_id}", headers=headers_b).status_code == 403
