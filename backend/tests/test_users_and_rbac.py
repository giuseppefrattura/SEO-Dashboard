from httpx import AsyncClient


async def test_multi_user_crud_and_per_client_rbac(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    # Admin creates two clients
    c1_resp = await client.post("/api/v1/clients", headers=auth_headers, json={"name": "Alpha"})
    c2_resp = await client.post("/api/v1/clients", headers=auth_headers, json={"name": "Beta"})
    assert c1_resp.status_code == 201
    assert c2_resp.status_code == 201
    c1_id = c1_resp.json()["id"]
    c2_id = c2_resp.json()["id"]

    # Admin creates a viewer restricted to Alpha and an editor restricted to Beta
    v_resp = await client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "username": "viewer1",
            "email": "viewer@example.com",
            "password": "viewer-password-123",
            "role": "viewer",
        },
    )
    assert v_resp.status_code == 201
    viewer_id = v_resp.json()["id"]

    assign_v = await client.put(
        f"/api/v1/users/{viewer_id}/clients",
        headers=auth_headers,
        json=[{"client_id": c1_id, "role": "viewer"}],
    )
    assert assign_v.status_code == 200
    assert [a["client_id"] for a in assign_v.json()["client_access"]] == [c1_id]

    e_resp = await client.post(
        "/api/v1/users",
        headers=auth_headers,
        json={
            "username": "editor1",
            "password": "editor-password-123",
            "role": "editor",
        },
    )
    assert e_resp.status_code == 201
    editor_id = e_resp.json()["id"]
    assign_e = await client.put(
        f"/api/v1/users/{editor_id}/clients",
        headers=auth_headers,
        json=[{"client_id": c2_id, "role": "editor"}],
    )
    assert assign_e.status_code == 200

    # Viewer logs in and inspects /auth/me
    v_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "viewer1", "password": "viewer-password-123"},
    )
    assert v_login.status_code == 200
    v_headers = {"Authorization": f"Bearer {v_login.json()['access_token']}"}

    me_resp = await client.get("/api/v1/auth/me", headers=v_headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["role"] == "viewer"

    # Viewer cannot access /users (admin only)
    assert (await client.get("/api/v1/users", headers=v_headers)).status_code == 403

    # Viewer sees only Alpha in /clients
    list_c = await client.get("/api/v1/clients", headers=v_headers)
    assert list_c.status_code == 200
    assert [c["id"] for c in list_c.json()] == [c1_id]

    # Viewer can read Alpha monitoring alerts, but is blocked from Beta (403)
    assert (
        await client.get(f"/api/v1/monitoring/watchdog/alerts?client_id={c1_id}", headers=v_headers)
    ).status_code == 200
    assert (
        await client.get(f"/api/v1/monitoring/watchdog/alerts?client_id={c2_id}", headers=v_headers)
    ).status_code == 403

    # Viewer cannot create keywords (write blocked -> 403)
    assert (
        await client.post(
            "/api/v1/rank-tracker/keywords",
            headers=v_headers,
            json={"client_id": c1_id, "keyword": "seo", "target_domain": "https://alpha.test"},
        )
    ).status_code == 403

    # Editor logs in and CAN create a keyword for assigned Beta, NOT Alpha
    e_login = await client.post(
        "/api/v1/auth/login",
        json={"username": "editor1", "password": "editor-password-123"},
    )
    e_headers = {"Authorization": f"Bearer {e_login.json()['access_token']}"}
    ok_kw = await client.post(
        "/api/v1/rank-tracker/keywords",
        headers=e_headers,
        json={
            "client_id": c2_id,
            "keyword": "technical seo",
            "target_domain": "https://beta.test",
        },
    )
    assert ok_kw.status_code == 201
    forbidden_kw = await client.post(
        "/api/v1/rank-tracker/keywords",
        headers=e_headers,
        json={
            "client_id": c1_id,
            "keyword": "technical seo",
            "target_domain": "https://alpha.test",
        },
    )
    assert forbidden_kw.status_code == 403

    # Admin can update viewer access to include Beta and delete viewer afterwards
    upd_access = await client.put(
        f"/api/v1/users/{viewer_id}/clients",
        headers=auth_headers,
        json=[
            {"client_id": c1_id, "role": "viewer"},
            {"client_id": c2_id, "role": "viewer"},
        ],
    )
    assert upd_access.status_code == 200
    assert {a["client_id"] for a in upd_access.json()["client_access"]} == {c1_id, c2_id}
    assert (
        await client.delete(f"/api/v1/users/{viewer_id}", headers=auth_headers)
    ).status_code == 204
