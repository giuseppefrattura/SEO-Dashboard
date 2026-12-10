import uuid

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.agent import ContentCard
from app.models.autofix import AutoFixJob
from app.models.client import Client
from app.models.crawl import (
    CrawlIssue,
    CrawlJob,
    DuplicateCluster,
    KeywordGapAnalysis,
)
from app.models.gsc import WeeklyReport
from app.models.monitoring import AiVisibilityAudit, PageSpeedSnapshot, WatchdogAlert
from app.modules.gsc.analytics import compute_dashboard_data
from app.modules.monitoring.rank_tracker import get_rank_tracker_summary
from app.modules.spider.diff import compute_crawl_diff


class MCPToolError(ValueError):
    """Raised when an MCP tool receives invalid arguments or references missing entities."""


MCP_TOOLS: list[dict] = [
    {
        "name": "list_clients",
        "description": "Elenca tutti i clienti configurati con i rispettivi domini e competitor.",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "list_crawls",
        "description": "Elenca le scansioni SEO Spider eseguite, filtrabili per client_id.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente (opzionale)"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_crawl_summary",
        "description": "Restituisce il riepilogo tecnico e i contatori severità di un crawl.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "crawl_id": {"type": "string", "description": "UUID della scansione SEO Spider"},
            },
            "required": ["crawl_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_crawl_issues",
        "description": (
            "Elenca i problemi tecnici rilevati da un crawl filtrati per severità o codice."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "crawl_id": {"type": "string", "description": "UUID della scansione SEO Spider"},
                "severity": {"type": "string", "enum": ["critical", "warning", "info"]},
                "code": {"type": "string", "description": "Codice problema (es. HTTP_4XX)"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
            },
            "required": ["crawl_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_duplicate_clusters",
        "description": "Restituisce i cluster di contenuti duplicati esatti e quasi-duplicati.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "crawl_id": {"type": "string", "description": "UUID della scansione SEO Spider"},
            },
            "required": ["crawl_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_keyword_gap",
        "description": (
            "Restituisce matrice Keyword Gap, cannibalizzazione e opportunità thin-content."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "crawl_id": {"type": "string", "description": "UUID della scansione SEO Spider"},
            },
            "required": ["crawl_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_gsc_dashboard",
        "description": (
            "Restituisce KPI WoW/MoM, trend giornaliero e top query/pagine Search Console."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
                "days": {"type": "integer", "minimum": 7, "maximum": 365, "default": 28},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_gsc_opportunities",
        "description": "Restituisce keyword striking distance (pos 4-20) e anomalie CTR da GSC.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
                "days": {"type": "integer", "minimum": 7, "maximum": 365, "default": 28},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_gsc_problems",
        "description": (
            "Restituisce cali di traffico, pagine a 0 click e perdite di posizione da GSC."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
                "days": {"type": "integer", "minimum": 7, "maximum": 365, "default": 28},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_weekly_reports",
        "description": "Elenca i report settimanali generati per un cliente con sintesi e azioni.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_content_cards",
        "description": "Elenca le schede editoriali generate dall'agente AI, filtrabili per stato.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente (opzionale)"},
                "status": {
                    "type": "string",
                    "enum": ["draft", "in_review", "approved", "published"],
                },
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_crawl_diff",
        "description": (
            "Confronta un crawl SEO Spider con una baseline precedente "
            "(nuovi/rimossi URL e variazione issue)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "crawl_id": {"type": "string", "description": "UUID della scansione corrente"},
                "baseline_crawl_id": {
                    "type": "string",
                    "description": "UUID crawl baseline (opzionale)",
                },
            },
            "required": ["crawl_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_ai_visibility",
        "description": (
            "Restituisce gli audit AI Visibility / GEO (regole bot AI, llms.txt, geo_score)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 5},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_watchdog_alerts",
        "description": (
            "Restituisce gli alert attivi o recenti del Watchdog SEO "
            "(robots.txt, sitemap, noindex, downtime)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
                "only_unacknowledged": {"type": "boolean", "default": False},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_pagespeed_history",
        "description": (
            "Restituisce lo storico Core Web Vitals & PageSpeed Insights per un cliente."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 10},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_rank_tracker_summary",
        "description": (
            "Restituisce le posizioni SERP aggiornate e i delta per le keyword tracciate."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_autofix_jobs",
        "description": "Elenca i job AI Auto-Fix su GitHub (stato PR, CI, file toccati).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "client_id": {"type": "string", "description": "UUID del cliente"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 20},
            },
            "required": ["client_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_autofix_job_diff",
        "description": "Restituisce unified diff, spiegazione AI e dettagli PR di un AutoFixJob.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "job_id": {"type": "string", "description": "UUID dell'AutoFixJob"},
            },
            "required": ["job_id"],
            "additionalProperties": False,
        },
    },
]


def _parse_uuid(value: object, field_name: str) -> uuid.UUID:
    if not isinstance(value, str) or not value.strip():
        raise MCPToolError(f"Missing or invalid UUID for '{field_name}'")
    try:
        return uuid.UUID(value.strip())
    except ValueError as exc:
        raise MCPToolError(f"Invalid UUID for '{field_name}': {value}") from exc


async def call_mcp_tool(db: AsyncSession, name: str, arguments: dict | None = None) -> dict:
    """Execute one of the registered SEO Dashboard MCP tools against the database."""
    args = arguments or {}

    if name == "list_clients":
        clients = (
            (await db.execute(select(Client).order_by(Client.created_at.desc()))).scalars().all()
        )
        return {
            "clients": [
                {
                    "id": str(c.id),
                    "name": c.name,
                    "slug": c.slug,
                    "sites": [
                        {"id": str(s.id), "domain": s.domain, "gsc_property": s.gsc_property}
                        for s in c.sites
                    ],
                    "competitors": [comp.domain for comp in c.competitors],
                }
                for c in clients
            ]
        }

    if name == "list_crawls":
        limit = min(100, max(1, int(args.get("limit", 20))))
        stmt = select(CrawlJob).order_by(CrawlJob.created_at.desc()).limit(limit)
        if args.get("client_id"):
            stmt = stmt.where(CrawlJob.client_id == _parse_uuid(args["client_id"], "client_id"))
        crawls = (await db.execute(stmt)).scalars().all()
        return {
            "crawls": [
                {
                    "id": str(c.id),
                    "client_id": str(c.client_id),
                    "start_url": c.start_url,
                    "status": c.status,
                    "urls_crawled": c.urls_crawled,
                    "issues_critical": c.issues_critical,
                    "issues_warning": c.issues_warning,
                    "issues_info": c.issues_info,
                    "duplicate_clusters_count": c.duplicate_clusters_count,
                    "created_at": c.created_at.isoformat(),
                }
                for c in crawls
            ]
        }

    if name == "get_crawl_summary":
        crawl_id = _parse_uuid(args.get("crawl_id"), "crawl_id")
        crawl = await db.get(CrawlJob, crawl_id)
        if crawl is None:
            raise MCPToolError(f"Crawl {crawl_id} not found")
        return {
            "id": str(crawl.id),
            "client_id": str(crawl.client_id),
            "start_url": crawl.start_url,
            "status": crawl.status,
            "urls_discovered": crawl.urls_discovered,
            "urls_crawled": crawl.urls_crawled,
            "issues_critical": crawl.issues_critical,
            "issues_warning": crawl.issues_warning,
            "issues_info": crawl.issues_info,
            "duplicate_clusters_count": crawl.duplicate_clusters_count,
            "created_at": crawl.created_at.isoformat(),
        }

    if name == "get_crawl_issues":
        crawl_id = _parse_uuid(args.get("crawl_id"), "crawl_id")
        limit = min(200, max(1, int(args.get("limit", 50))))
        stmt = select(CrawlIssue).where(CrawlIssue.crawl_id == crawl_id)
        if args.get("severity"):
            stmt = stmt.where(CrawlIssue.severity == str(args["severity"]))
        if args.get("code"):
            stmt = stmt.where(CrawlIssue.code == str(args["code"]))
        issues = (await db.execute(stmt.limit(limit))).scalars().all()
        return {
            "crawl_id": str(crawl_id),
            "issues": [
                {
                    "severity": i.severity,
                    "code": i.code,
                    "url": i.url,
                    "message": i.message,
                }
                for i in issues
            ],
        }

    if name == "get_duplicate_clusters":
        crawl_id = _parse_uuid(args.get("crawl_id"), "crawl_id")
        clusters = (
            (
                await db.execute(
                    select(DuplicateCluster)
                    .where(DuplicateCluster.crawl_id == crawl_id)
                    .order_by(DuplicateCluster.similarity.desc())
                )
            )
            .scalars()
            .all()
        )
        return {
            "crawl_id": str(crawl_id),
            "clusters": [
                {
                    "cluster_type": cl.cluster_type,
                    "similarity": cl.similarity,
                    "canonical_candidate_url": cl.canonical_candidate_url,
                    "urls": cl.urls,
                    "size": cl.size,
                }
                for cl in clusters
            ],
        }

    if name == "get_keyword_gap":
        crawl_id = _parse_uuid(args.get("crawl_id"), "crawl_id")
        gap = (
            await db.execute(
                select(KeywordGapAnalysis)
                .where(KeywordGapAnalysis.crawl_id == crawl_id)
                .order_by(KeywordGapAnalysis.created_at.desc())
            )
        ).scalar_one_or_none()
        if gap is None:
            return {"crawl_id": str(crawl_id), "analysis": None}
        return {
            "crawl_id": str(crawl_id),
            "competitor_domains": gap.competitor_domains,
            "gap_matrix": gap.gap_matrix[:50],
            "cannibalization": gap.cannibalization,
            "thin_content_opportunities": gap.thin_content_opportunities,
        }

    if name in ("get_gsc_dashboard", "get_gsc_opportunities", "get_gsc_problems"):
        client_id = _parse_uuid(args.get("client_id"), "client_id")
        days = min(365, max(7, int(args.get("days", 28))))
        dash = await compute_dashboard_data(db, client_id, days=days)
        if name == "get_gsc_opportunities":
            return {"client_id": str(client_id), "opportunities": dash["opportunities"]}
        if name == "get_gsc_problems":
            return {"client_id": str(client_id), "problems": dash["problems"]}
        return dash

    if name == "list_weekly_reports":
        client_id = _parse_uuid(args.get("client_id"), "client_id")
        limit = min(50, max(1, int(args.get("limit", 10))))
        reports = (
            (
                await db.execute(
                    select(WeeklyReport)
                    .where(WeeklyReport.client_id == client_id)
                    .order_by(WeeklyReport.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return {
            "client_id": str(client_id),
            "reports": [
                {
                    "id": str(r.id),
                    "period_start": r.period_start.isoformat(),
                    "period_end": r.period_end.isoformat(),
                    "ai_executive_summary": r.ai_executive_summary,
                    "action_items": r.action_items,
                    "problems_count": len(r.problems),
                    "opportunities_count": len(r.opportunities),
                }
                for r in reports
            ],
        }

    if name == "list_content_cards":
        limit = min(100, max(1, int(args.get("limit", 20))))
        stmt = select(ContentCard).order_by(ContentCard.created_at.desc()).limit(limit)
        if args.get("client_id"):
            stmt = stmt.where(ContentCard.client_id == _parse_uuid(args["client_id"], "client_id"))
        if args.get("status"):
            stmt = stmt.where(ContentCard.status == str(args["status"]))
        cards = (await db.execute(stmt)).scalars().all()
        return {
            "cards": [
                {
                    "id": str(card.id),
                    "client_id": str(card.client_id),
                    "status": card.status,
                    "title": card.title,
                    "slug": card.slug,
                    "meta_title": card.meta_title,
                    "meta_description": card.meta_description,
                    "tags": card.tags,
                    "published_url": card.published_url,
                }
                for card in cards
            ]
        }

    if name == "get_crawl_diff":
        crawl_id = _parse_uuid(args.get("crawl_id"), "crawl_id")
        baseline_raw = args.get("baseline_crawl_id")
        baseline_id = _parse_uuid(baseline_raw, "baseline_crawl_id") if baseline_raw else None
        return await compute_crawl_diff(db, crawl_id, baseline_crawl_id=baseline_id)

    if name == "get_ai_visibility":
        client_id = _parse_uuid(args.get("client_id"), "client_id")
        limit = min(20, max(1, int(args.get("limit", 5))))
        audits = (
            (
                await db.execute(
                    select(AiVisibilityAudit)
                    .where(AiVisibilityAudit.client_id == client_id)
                    .order_by(desc(AiVisibilityAudit.checked_at))
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return {
            "client_id": str(client_id),
            "audits": [
                {
                    "id": str(a.id),
                    "domain": a.domain,
                    "geo_score": a.geo_score,
                    "robots_found": a.robots_found,
                    "ai_bot_rules": a.ai_bot_rules,
                    "llms_txt_found": a.llms_txt_found,
                    "llms_txt_valid": a.llms_txt_valid,
                    "recommendations": a.recommendations,
                    "checked_at": a.checked_at.isoformat(),
                }
                for a in audits
            ],
        }

    if name == "get_watchdog_alerts":
        client_id = _parse_uuid(args.get("client_id"), "client_id")
        stmt = select(WatchdogAlert).where(WatchdogAlert.client_id == client_id)
        if args.get("only_unacknowledged"):
            stmt = stmt.where(WatchdogAlert.acknowledged.is_(False))
        alerts = (
            (await db.execute(stmt.order_by(desc(WatchdogAlert.created_at)).limit(50)))
            .scalars()
            .all()
        )
        return {
            "client_id": str(client_id),
            "alerts": [
                {
                    "id": str(a.id),
                    "alert_type": a.alert_type,
                    "severity": a.severity,
                    "message": a.message,
                    "acknowledged": a.acknowledged,
                    "created_at": a.created_at.isoformat(),
                }
                for a in alerts
            ],
        }

    if name == "get_pagespeed_history":
        client_id = _parse_uuid(args.get("client_id"), "client_id")
        limit = min(50, max(1, int(args.get("limit", 10))))
        snaps = (
            (
                await db.execute(
                    select(PageSpeedSnapshot)
                    .where(PageSpeedSnapshot.client_id == client_id)
                    .order_by(desc(PageSpeedSnapshot.checked_at))
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return {
            "client_id": str(client_id),
            "snapshots": [
                {
                    "id": str(s.id),
                    "url": s.url,
                    "strategy": s.strategy,
                    "performance_score": s.performance_score,
                    "seo_score": s.seo_score,
                    "lcp_ms": s.lcp_ms,
                    "inp_ms": s.inp_ms,
                    "cls": s.cls,
                    "checked_at": s.checked_at.isoformat(),
                }
                for s in snaps
            ],
        }

    if name == "get_rank_tracker_summary":
        client_id = _parse_uuid(args.get("client_id"), "client_id")
        summary = await get_rank_tracker_summary(db, client_id)
        return {
            "client_id": str(client_id),
            "keywords": [
                {
                    "keyword_id": str(item["keyword_id"]),
                    "keyword": item["keyword"],
                    "target_domain": item["target_domain"],
                    "latest_position": item["latest_position"],
                    "previous_position": item["previous_position"],
                    "delta": item["delta"],
                    "matched_url": item["matched_url"],
                }
                for item in summary
            ],
        }

    if name == "list_autofix_jobs":
        client_id = _parse_uuid(args.get("client_id"), "client_id")
        limit = min(50, max(1, int(args.get("limit", 20))))
        jobs = (
            (
                await db.execute(
                    select(AutoFixJob)
                    .where(AutoFixJob.client_id == client_id)
                    .order_by(desc(AutoFixJob.created_at))
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return {
            "client_id": str(client_id),
            "jobs": [
                {
                    "id": str(j.id),
                    "category": j.category,
                    "risk_level": j.risk_level,
                    "status": j.status,
                    "ci_status": j.ci_status,
                    "pr_number": j.pr_number,
                    "pr_url": j.pr_url,
                    "target_url": j.target_url,
                    "target_files": j.target_files,
                    "created_at": j.created_at.isoformat(),
                }
                for j in jobs
            ],
        }

    if name == "get_autofix_job_diff":
        job_id = _parse_uuid(args.get("job_id"), "job_id")
        job = await db.get(AutoFixJob, job_id)
        if job is None:
            raise MCPToolError(f"AutoFixJob not found: {job_id}")
        return {
            "job_id": str(job.id),
            "status": job.status,
            "pr_url": job.pr_url,
            "risk_level": job.risk_level,
            "ai_explanation": job.ai_explanation,
            "unified_diff": job.unified_diff,
        }

    raise MCPToolError(f"Unknown MCP tool: {name}")
