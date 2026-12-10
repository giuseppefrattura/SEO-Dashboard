from httpx import AsyncClient


async def test_client_site_and_competitor_crud(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    # Create client
    create_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Acme Corp", "notes": "Cliente principale"},
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    client_id = created["id"]
    assert created["slug"] == "acme-corp"

    # Duplicate slug rejected
    dup_resp = await client.post(
        "/api/v1/clients",
        headers=auth_headers,
        json={"name": "Acme Corp"},
    )
    assert dup_resp.status_code == 409

    # Add site
    site_resp = await client.post(
        f"/api/v1/clients/{client_id}/sites",
        headers=auth_headers,
        json={"domain": "https://acme.example", "gsc_property": "sc-domain:acme.example"},
    )
    assert site_resp.status_code == 201
    site_id = site_resp.json()["id"]

    # Add competitor
    comp_resp = await client.post(
        f"/api/v1/clients/{client_id}/competitors",
        headers=auth_headers,
        json={"domain": "https://rival.example", "notes": "Top SERP competitor"},
    )
    assert comp_resp.status_code == 201
    comp_id = comp_resp.json()["id"]

    # Fetch client with nested relations
    get_resp = await client.get(f"/api/v1/clients/{client_id}", headers=auth_headers)
    assert get_resp.status_code == 200
    fetched = get_resp.json()
    assert len(fetched["sites"]) == 1
    assert len(fetched["competitors"]) == 1

    # Update client
    patch_resp = await client.patch(
        f"/api/v1/clients/{client_id}",
        headers=auth_headers,
        json={"name": "Acme Group", "notes": "Aggiornato"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["name"] == "Acme Group"

    # Delete site & competitor
    assert (
        await client.delete(
            f"/api/v1/clients/{client_id}/sites/{site_id}",
            headers=auth_headers,
        )
    ).status_code == 204
    assert (
        await client.delete(
            f"/api/v1/clients/{client_id}/competitors/{comp_id}",
            headers=auth_headers,
        )
    ).status_code == 204

    # Delete client
    assert (
        await client.delete(f"/api/v1/clients/{client_id}", headers=auth_headers)
    ).status_code == 204
    assert (
        await client.get(f"/api/v1/clients/{client_id}", headers=auth_headers)
    ).status_code == 404
