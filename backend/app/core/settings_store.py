from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decrypt_value
from app.models.setting import AppSetting


async def get_decrypted_settings(db: AsyncSession) -> dict[str, str]:
    """Load all AppSetting rows and decrypt secret values into a flat dict."""
    rows = (await db.execute(select(AppSetting))).scalars().all()
    resolved: dict[str, str] = {}
    for row in rows:
        if row.is_secret and row.value:
            try:
                resolved[row.key] = decrypt_value(row.value)
            except ValueError:
                resolved[row.key] = ""
        else:
            resolved[row.key] = row.value
    return resolved
