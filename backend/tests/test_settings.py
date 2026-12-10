from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.settings import MASKED_PLACEHOLDER
from app.core.security import decrypt_value
from app.models.setting import AppSetting


async def test_settings_encryption_and_masking(
    client: AsyncClient,
    auth_headers: dict[str, str],
    db_session: AsyncSession,
) -> None:
    # Initial GET returns defaults without secret values
    init_resp = await client.get("/api/v1/settings", headers=auth_headers)
    assert init_resp.status_code == 200
    items = {item["key"]: item for item in init_resp.json()["items"]}
    assert items["default_llm_provider"]["value"] == "ollama"
    assert items["openai_api_key"]["has_value"] is False
    assert items["openai_api_key"]["value"] == ""

    # Save plaintext and secret settings
    update_resp = await client.put(
        "/api/v1/settings",
        headers=auth_headers,
        json={
            "values": {
                "default_llm_provider": "gemini",
                "gemini_api_key": "AIza-fake-secret-token",
            }
        },
    )
    assert update_resp.status_code == 200
    updated_items = {item["key"]: item for item in update_resp.json()["items"]}
    assert updated_items["default_llm_provider"]["value"] == "gemini"
    assert updated_items["gemini_api_key"]["has_value"] is True
    assert updated_items["gemini_api_key"]["value"] == MASKED_PLACEHOLDER

    # Verify DB row stores encrypted ciphertext, not plaintext
    row = (
        await db_session.execute(select(AppSetting).where(AppSetting.key == "gemini_api_key"))
    ).scalar_one()
    assert row.value != "AIza-fake-secret-token"
    assert decrypt_value(row.value) == "AIza-fake-secret-token"

    # Updating other fields with masked/empty secret preserves existing secret
    preserve_resp = await client.put(
        "/api/v1/settings",
        headers=auth_headers,
        json={
            "values": {
                "ollama_base_url": "http://192.168.1.50:11434",
                "gemini_api_key": MASKED_PLACEHOLDER,
            }
        },
    )
    assert preserve_resp.status_code == 200
    await db_session.refresh(row)
    assert decrypt_value(row.value) == "AIza-fake-secret-token"


async def test_settings_rejects_unknown_keys(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    resp = await client.put(
        "/api/v1/settings",
        headers=auth_headers,
        json={"values": {"nonexistent_key": "abc"}},
    )
    assert resp.status_code == 400
