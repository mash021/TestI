"""Integration tests against a real Postgres (set TEST_DATABASE_URL)."""

from __future__ import annotations

import pytest


pytestmark = pytest.mark.asyncio


async def test_healthz(client):
    r = await client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


async def test_readyz(client):
    r = await client.get("/readyz")
    assert r.status_code == 200


async def test_login_returns_access_and_refresh(client):
    r = await client.post(
        "/auth/login",
        json={"email": "admin@test.local", "password": "AdminPass!123"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["expires_in"] > 0


async def test_login_with_wrong_password_is_401(client):
    r = await client.post(
        "/auth/login",
        json={"email": "admin@test.local", "password": "wrong"},
    )
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "http_401"


async def test_refresh_flow(client):
    login = await client.post(
        "/auth/login",
        json={"email": "admin@test.local", "password": "AdminPass!123"},
    )
    refresh_token = login.json()["refresh_token"]
    r = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
    assert r.status_code == 200
    assert r.json()["access_token"]


async def test_protected_endpoint_requires_auth(client):
    r = await client.get("/datasets")
    assert r.status_code == 401


async def test_dataset_crud_end_to_end(auth_client):
    blobs = await auth_client.get("/datasets/blobs")
    assert blobs.status_code == 200
    blob_names = [b["name"] for b in blobs.json()]
    assert "customers.csv" in blob_names

    imp = await auth_client.post("/datasets/import", json={"blob_name": "customers.csv"})
    assert imp.status_code == 201, imp.text
    dataset_id = imp.json()["id"]

    records = await auth_client.get(
        f"/datasets/{dataset_id}/records", params={"page_size": 50}
    )
    assert records.status_code == 200
    assert records.json()["total"] >= 1

    create = await auth_client.post(
        f"/datasets/{dataset_id}/records",
        json={"external_id": "test-1", "payload": {"name": "Test Co"}},
    )
    assert create.status_code == 201
    new_id = create.json()["id"]

    patch = await auth_client.patch(
        f"/datasets/{dataset_id}/records/{new_id}",
        json={"notes": "updated"},
    )
    assert patch.status_code == 200
    assert patch.json()["notes"] == "updated"

    search = await auth_client.get("/search", params={"q": "Test Co"})
    assert search.status_code == 200
    assert any(r["id"] == new_id for r in search.json()["records"])

    delete = await auth_client.delete(
        f"/datasets/{dataset_id}/records/{new_id}"
    )
    assert delete.status_code == 204

    drop = await auth_client.delete(f"/datasets/{dataset_id}")
    assert drop.status_code == 204
