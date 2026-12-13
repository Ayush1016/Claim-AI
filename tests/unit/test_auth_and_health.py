from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.mark.unit
def test_health_endpoints(client: TestClient) -> None:
    live = client.get("/api/v1/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"

    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    assert ready.json()["dependencies"]["database"]["ok"] is True

    metrics = client.get("/api/v1/metrics")
    assert metrics.status_code == 200
    assert "claimai_http_requests_total" in metrics.text


@pytest.mark.unit
def test_register_login_refresh_and_rbac(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "asha.sharma@example.com",
            "password": "StrongPassword!123",
            "full_name": "Asha Sharma",
        },
    )
    assert reg.status_code == 201
    user_data = reg.json()
    assert user_data["role"] == "policyholder"

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "asha.sharma@example.com", "password": "StrongPassword!123"},
    )
    assert login.status_code == 200
    tokens = login.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "asha.sharma@example.com"

    # Policyholder cannot access admin user list
    admin_resp = client.get("/api/v1/users", headers=headers)
    assert admin_resp.status_code == 403

    # Refresh token rotation
    ref = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert ref.status_code == 200
    new_tokens = ref.json()
    assert new_tokens["refresh_token"] != tokens["refresh_token"]

    # Old refresh token is revoked
    old_ref = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert old_ref.status_code == 401

    # Logout revokes new refresh token
    logout = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": new_tokens["refresh_token"]},
        headers={"Authorization": f"Bearer {new_tokens['access_token']}"},
    )
    assert logout.status_code == 204
