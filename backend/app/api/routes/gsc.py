import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import encrypt_value, get_current_user
from app.core.settings_store import get_decrypted_settings
from app.models.client import Client
from app.models.gsc import GscConnection, WeeklyReport
from app.modules.gsc.analytics import compute_dashboard_data
from app.modules.gsc.notifications import dispatch_report_notifications
from app.modules.gsc.oauth import (
    GscOAuthError,
    build_oauth_url,
    exchange_code_for_tokens,
    list_gsc_properties,
)
from app.modules.gsc.reports import generate_weekly_report, render_report_pdf
from app.modules.gsc.sync import sync_gsc_metrics
from app.schemas.gsc import (
    GscConnectionResponse,
    GscOAuthCallbackRequest,
    GscOAuthUrlResponse,
    GscPropertySelectRequest,
    GscSyncRequest,
    GscSyncResponse,
    ReportGenerateRequest,
    ReportNotifyRequest,
    ReportShareRequest,
    WeeklyReportResponse,
)

DbSession = Annotated[AsyncSession, Depends(get_db)]

router = APIRouter(
    prefix="/gsc",
    tags=["gsc"],
    dependencies=[Depends(get_current_user)],
)
public_router = APIRouter(prefix="/public", tags=["public"])


async def _get_client_or_404(client_id: uuid.UUID, db: AsyncSession) -> Client:
    client = (await db.execute(select(Client).where(Client.id == client_id))).scalar_one_or_none()
    if client is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    return client


async def _get_connection_or_404(client_id: uuid.UUID, db: AsyncSession) -> GscConnection:
    conn = (
        await db.execute(select(GscConnection).where(GscConnection.client_id == client_id))
    ).scalar_one_or_none()
    if conn is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Connessione Google Search Console non trovata per questo cliente",
        )
    return conn


@router.get("/oauth/url", response_model=GscOAuthUrlResponse)
async def get_oauth_url(
    client_id: Annotated[uuid.UUID, Query()],
    db: DbSession,
    redirect_uri: Annotated[str | None, Query()] = None,
) -> GscOAuthUrlResponse:
    await _get_client_or_404(client_id, db)
    try:
        url = await build_oauth_url(db, state=str(client_id), redirect_uri_override=redirect_uri)
    except GscOAuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return GscOAuthUrlResponse(auth_url=url)


@router.post("/oauth/callback", response_model=GscConnectionResponse)
async def oauth_callback(
    payload: GscOAuthCallbackRequest,
    db: DbSession,
) -> GscConnection:
    await _get_client_or_404(payload.client_id, db)
    try:
        tokens = await exchange_code_for_tokens(
            db,
            code=payload.code,
            redirect_uri_override=payload.redirect_uri,
        )
        access_token = tokens["access_token"]
        properties = await list_gsc_properties(access_token)
    except GscOAuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Errore comunicazione Google OAuth: {exc}",
        ) from exc

    refresh_token = tokens.get("refresh_token", "")
    expires_in = int(tokens.get("expires_in", 3600))
    expires_at = datetime.now(UTC) + timedelta(seconds=expires_in)

    conn = (
        await db.execute(select(GscConnection).where(GscConnection.client_id == payload.client_id))
    ).scalar_one_or_none()
    if conn is None:
        conn = GscConnection(
            client_id=payload.client_id,
            property_url=properties[0]["site_url"] if properties else None,
            encrypted_refresh_token=encrypt_value(refresh_token) if refresh_token else "",
            encrypted_access_token=encrypt_value(access_token),
            token_expires_at=expires_at,
            available_properties=properties,
        )
        db.add(conn)
    else:
        if refresh_token:
            conn.encrypted_refresh_token = encrypt_value(refresh_token)
        conn.encrypted_access_token = encrypt_value(access_token)
        conn.token_expires_at = expires_at
        conn.available_properties = properties
        if not conn.property_url and properties:
            conn.property_url = properties[0]["site_url"]

    await db.commit()
    await db.refresh(conn)
    return conn


@router.get("/connection", response_model=GscConnectionResponse | None)
async def get_connection(
    client_id: Annotated[uuid.UUID, Query()],
    db: DbSession,
) -> GscConnection | None:
    await _get_client_or_404(client_id, db)
    return (
        await db.execute(select(GscConnection).where(GscConnection.client_id == client_id))
    ).scalar_one_or_none()


@router.put("/property", response_model=GscConnectionResponse)
async def select_property(
    payload: GscPropertySelectRequest,
    db: DbSession,
) -> GscConnection:
    conn = await _get_connection_or_404(payload.client_id, db)
    conn.property_url = payload.property_url.strip()
    conn.sync_enabled = payload.sync_enabled
    await db.commit()
    await db.refresh(conn)
    return conn


@router.post("/sync", response_model=GscSyncResponse)
async def trigger_sync(
    payload: GscSyncRequest,
    db: DbSession,
) -> GscSyncResponse:
    conn = await _get_connection_or_404(payload.client_id, db)
    try:
        rows_upserted = await sync_gsc_metrics(db, conn, days=payload.days)
    except GscOAuthError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Errore sincronizzazione GSC API: {exc}",
        ) from exc

    return GscSyncResponse(
        client_id=conn.client_id,
        property_url=conn.property_url or "",
        rows_upserted=rows_upserted,
        synced_at=conn.last_synced_at or datetime.now(UTC),
    )


@router.get("/dashboard")
async def get_dashboard(
    client_id: Annotated[uuid.UUID, Query()],
    db: DbSession,
    days: Annotated[int, Query(ge=7, le=365)] = 28,
) -> dict:
    await _get_client_or_404(client_id, db)
    return await compute_dashboard_data(db, client_id, days=days)


@router.get("/opportunities")
async def get_opportunities(
    client_id: Annotated[uuid.UUID, Query()],
    db: DbSession,
    days: Annotated[int, Query(ge=7, le=365)] = 28,
) -> list[dict]:
    await _get_client_or_404(client_id, db)
    data = await compute_dashboard_data(db, client_id, days=days)
    return data["opportunities"]


@router.get("/problems")
async def get_problems(
    client_id: Annotated[uuid.UUID, Query()],
    db: DbSession,
    days: Annotated[int, Query(ge=7, le=365)] = 28,
) -> list[dict]:
    await _get_client_or_404(client_id, db)
    data = await compute_dashboard_data(db, client_id, days=days)
    return data["problems"]


@router.post(
    "/reports/generate", response_model=WeeklyReportResponse, status_code=status.HTTP_201_CREATED
)
async def create_weekly_report(
    payload: ReportGenerateRequest,
    db: DbSession,
) -> WeeklyReport:
    client_obj = await _get_client_or_404(payload.client_id, db)
    return await generate_weekly_report(
        db=db,
        client_obj=client_obj,
        end_date=payload.end_date,
        use_ai=payload.use_ai,
    )


@router.get("/reports", response_model=list[WeeklyReportResponse])
async def list_weekly_reports(
    client_id: Annotated[uuid.UUID, Query()],
    db: DbSession,
) -> list[WeeklyReport]:
    await _get_client_or_404(client_id, db)
    rows = (
        (
            await db.execute(
                select(WeeklyReport)
                .where(WeeklyReport.client_id == client_id)
                .order_by(WeeklyReport.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


@router.get("/reports/{report_id}", response_model=WeeklyReportResponse)
async def get_weekly_report(report_id: uuid.UUID, db: DbSession) -> WeeklyReport:
    report = await db.get(WeeklyReport, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    return report


@router.delete("/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_weekly_report(report_id: uuid.UUID, db: DbSession) -> Response:
    report = await db.get(WeeklyReport, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    await db.delete(report)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/reports/{report_id}/export")
async def export_weekly_report(
    report_id: uuid.UUID,
    db: DbSession,
    fmt: Annotated[str, Query(alias="format", pattern="^(md|pdf)$")] = "md",
) -> Response:
    report = await db.get(WeeklyReport, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    client_obj = await db.get(Client, report.client_id)
    client_name = client_obj.name if client_obj else "SEO Client"

    if fmt == "pdf":
        settings_map = await get_decrypted_settings(db)
        pdf_bytes = render_report_pdf(
            report,
            client_name=client_name,
            brand_name=settings_map.get("brand_name") or "SEO Dashboard",
            brand_primary_color=settings_map.get("brand_primary_color") or "#4f46e5",
        )
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="seo-report-{report.id}.pdf"'},
        )

    return Response(
        content=report.markdown_body,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="seo-report-{report.id}.md"'},
    )


@router.post("/reports/{report_id}/share", response_model=WeeklyReportResponse)
async def share_weekly_report(
    report_id: uuid.UUID,
    payload: ReportShareRequest,
    db: DbSession,
) -> WeeklyReport:
    report = await db.get(WeeklyReport, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    report.share_enabled = payload.enabled
    if payload.enabled and not report.share_token:
        report.share_token = secrets.token_urlsafe(24)
    await db.commit()
    await db.refresh(report)
    return report


@public_router.get("/reports/{share_token}")
async def get_public_shared_report(share_token: str, db: DbSession) -> dict:
    report = (
        await db.execute(
            select(WeeklyReport).where(
                WeeklyReport.share_token == share_token,
                WeeklyReport.share_enabled.is_(True),
            )
        )
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shared report not found or disabled",
        )
    client_obj = await db.get(Client, report.client_id)
    settings_map = await get_decrypted_settings(db)
    return {
        "client_name": client_obj.name if client_obj else "SEO Client",
        "branding": {
            "brand_name": settings_map.get("brand_name") or "SEO Dashboard",
            "brand_logo_url": settings_map.get("brand_logo_url") or "",
            "brand_primary_color": settings_map.get("brand_primary_color") or "#4f46e5",
        },
        "report": WeeklyReportResponse.model_validate(report).model_dump(mode="json"),
    }


@public_router.get("/reports/{share_token}/pdf")
async def download_public_shared_report_pdf(share_token: str, db: DbSession) -> Response:
    report = (
        await db.execute(
            select(WeeklyReport).where(
                WeeklyReport.share_token == share_token,
                WeeklyReport.share_enabled.is_(True),
            )
        )
    ).scalar_one_or_none()
    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shared report not found or disabled",
        )
    client_obj = await db.get(Client, report.client_id)
    settings_map = await get_decrypted_settings(db)
    pdf_bytes = render_report_pdf(
        report,
        client_name=client_obj.name if client_obj else "SEO Client",
        brand_name=settings_map.get("brand_name") or "SEO Dashboard",
        brand_primary_color=settings_map.get("brand_primary_color") or "#4f46e5",
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="seo-report-{report.id}.pdf"'},
    )


@router.post("/reports/{report_id}/notify")
async def notify_weekly_report(
    report_id: uuid.UUID,
    payload: ReportNotifyRequest,
    db: DbSession,
) -> dict[str, str]:
    report = await db.get(WeeklyReport, report_id)
    if report is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Report not found")
    client_obj = await db.get(Client, report.client_id)
    client_name = client_obj.name if client_obj else "SEO Client"
    try:
        return await dispatch_report_notifications(
            db=db,
            report=report,
            client_name=client_name,
            channels=payload.channels,
            email_to=payload.email_to,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Errore invio notifica: {exc}",
        ) from exc
