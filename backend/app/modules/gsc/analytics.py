import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.gsc import GscMetric

# Expected baseline CTR curve by SERP position (positions 1..20) for anomaly detection.
EXPECTED_CTR_BY_POS: dict[int, float] = {
    1: 0.28,
    2: 0.15,
    3: 0.10,
    4: 0.07,
    5: 0.05,
    6: 0.04,
    7: 0.032,
    8: 0.026,
    9: 0.022,
    10: 0.018,
}


def _expected_ctr(position: float) -> float:
    rounded = max(1, int(round(position)))
    if rounded in EXPECTED_CTR_BY_POS:
        return EXPECTED_CTR_BY_POS[rounded]
    return 0.012 if rounded <= 20 else 0.005


def _aggregate_rows(rows: list[GscMetric]) -> dict:
    clicks = sum(r.clicks for r in rows)
    impressions = sum(r.impressions for r in rows)
    ctr = round(clicks / impressions, 4) if impressions > 0 else 0.0
    if impressions > 0:
        position = round(sum(r.position * r.impressions for r in rows) / impressions, 2)
    elif rows:
        position = round(sum(r.position for r in rows) / len(rows), 2)
    else:
        position = 0.0
    return {
        "clicks": clicks,
        "impressions": impressions,
        "ctr": ctr,
        "position": position,
    }


def _pct_delta(current: float, previous: float) -> float | None:
    if previous == 0:
        return None if current == 0 else 100.0
    return round(((current - previous) / previous) * 100.0, 2)


def _compute_kpi_block(current_rows: list[GscMetric], previous_rows: list[GscMetric]) -> dict:
    cur = _aggregate_rows(current_rows)
    prev = _aggregate_rows(previous_rows)
    return {
        "current": cur,
        "previous": prev,
        "deltas": {
            "clicks_pct": _pct_delta(cur["clicks"], prev["clicks"]),
            "impressions_pct": _pct_delta(cur["impressions"], prev["impressions"]),
            "ctr_diff": round(cur["ctr"] - prev["ctr"], 4),
            "position_diff": round(prev["position"] - cur["position"], 2)
            if prev["position"] > 0 and cur["position"] > 0
            else 0.0,
        },
    }


def _aggregate_by_key(rows: list[GscMetric], attr: str) -> dict[str, dict]:
    grouped: dict[str, list[GscMetric]] = defaultdict(list)
    for row in rows:
        key = getattr(row, attr)
        if key:
            grouped[key].append(row)
    return {key: _aggregate_rows(items) for key, items in grouped.items()}


async def load_client_metrics(
    db: AsyncSession,
    client_id: uuid.UUID,
    start_date: date,
    end_date: date,
) -> list[GscMetric]:
    result = await db.execute(
        select(GscMetric).where(
            GscMetric.client_id == client_id,
            GscMetric.metric_date >= start_date,
            GscMetric.metric_date <= end_date,
        )
    )
    return list(result.scalars().all())


async def compute_dashboard_data(
    db: AsyncSession,
    client_id: uuid.UUID,
    days: int = 28,
    reference_end: date | None = None,
) -> dict:
    """Compute GSC KPIs (WoW/MoM), daily trend series, top queries/pages, opps, and problems."""
    end_d = reference_end or (datetime.now(UTC).date() - timedelta(days=1))
    # Ensure we cover enough history for MoM (56 days) and WoW (14 days).
    history_start = end_d - timedelta(days=max(days * 2, 56) - 1)
    all_rows = await load_client_metrics(db, client_id, history_start, end_d)

    # Use latest metric_date if reference_end wasn't pinned and recent data exists.
    if reference_end is None and all_rows:
        latest_date = max(r.metric_date for r in all_rows)
        if latest_date < end_d:
            end_d = latest_date

    # WoW windows: last 7 days vs previous 7 days.
    wow_cur_start = end_d - timedelta(days=6)
    wow_prev_end = wow_cur_start - timedelta(days=1)
    wow_prev_start = wow_prev_end - timedelta(days=6)

    # MoM windows: last `days` vs previous `days`.
    mom_cur_start = end_d - timedelta(days=days - 1)
    mom_prev_end = mom_cur_start - timedelta(days=1)
    mom_prev_start = mom_prev_end - timedelta(days=days - 1)

    wow_cur = [r for r in all_rows if wow_cur_start <= r.metric_date <= end_d]
    wow_prev = [r for r in all_rows if wow_prev_start <= r.metric_date <= wow_prev_end]
    mom_cur = [r for r in all_rows if mom_cur_start <= r.metric_date <= end_d]
    mom_prev = [r for r in all_rows if mom_prev_start <= r.metric_date <= mom_prev_end]

    # Daily trend over mom_cur window.
    by_day: dict[date, list[GscMetric]] = defaultdict(list)
    for row in mom_cur:
        by_day[row.metric_date].append(row)

    trend = []
    for day in sorted(by_day.keys()):
        agg = _aggregate_rows(by_day[day])
        trend.append({"date": day.isoformat(), **agg})

    top_queries_map = _aggregate_by_key(mom_cur, "query")
    top_pages_map = _aggregate_by_key(mom_cur, "page")

    top_queries = [
        {"query": q, **stats}
        for q, stats in sorted(
            top_queries_map.items(),
            key=lambda x: (x[1]["clicks"], x[1]["impressions"]),
            reverse=True,
        )[:25]
    ]
    top_pages = [
        {"page": p, **stats}
        for p, stats in sorted(
            top_pages_map.items(),
            key=lambda x: (x[1]["clicks"], x[1]["impressions"]),
            reverse=True,
        )[:25]
    ]

    opportunities = detect_opportunities(mom_cur)
    problems = detect_problems(wow_cur, wow_prev)

    return {
        "period_start": mom_cur_start.isoformat(),
        "period_end": end_d.isoformat(),
        "wow": _compute_kpi_block(wow_cur, wow_prev),
        "mom": _compute_kpi_block(mom_cur, mom_prev),
        "trend": trend,
        "top_queries": top_queries,
        "top_pages": top_pages,
        "opportunities": opportunities,
        "problems": problems,
    }


def detect_opportunities(rows: list[GscMetric], min_impressions: int = 50) -> list[dict]:
    """Identify striking-distance keywords (pos 4–20) and low-CTR anomalies."""
    by_query: dict[str, list[GscMetric]] = defaultdict(list)
    for r in rows:
        if r.query:
            by_query[r.query].append(r)

    opportunities: list[dict] = []
    for query, items in by_query.items():
        stats = _aggregate_rows(items)
        impr = stats["impressions"]
        pos = stats["position"]
        ctr = stats["ctr"]
        if impr < min_impressions:
            continue

        top_page = max(items, key=lambda x: x.impressions).page
        expected = _expected_ctr(pos)

        if 4.0 <= pos <= 20.0:
            opportunities.append(
                {
                    "opportunity_type": "striking_distance",
                    "query": query,
                    "page": top_page,
                    "clicks": stats["clicks"],
                    "impressions": impr,
                    "ctr": ctr,
                    "position": pos,
                    "expected_ctr": expected,
                    "potential_clicks": max(1, int(round(impr * 0.08 - stats["clicks"]))),
                    "recommendation": (
                        f"Query in posizione {pos:.1f} con {impr} impressioni: "
                        "ottimizza title, H1 e link interni per salire in top 3."
                    ),
                }
            )
        elif pos <= 10.0 and ctr < expected * 0.65:
            opportunities.append(
                {
                    "opportunity_type": "low_ctr",
                    "query": query,
                    "page": top_page,
                    "clicks": stats["clicks"],
                    "impressions": impr,
                    "ctr": ctr,
                    "position": pos,
                    "expected_ctr": expected,
                    "potential_clicks": max(1, int(round(impr * expected - stats["clicks"]))),
                    "recommendation": (
                        f"CTR ({ctr * 100:.1f}%) sotto il benchmark ({expected * 100:.1f}%) "
                        f"in posizione {pos:.1f}: migliora title/meta description e rich snippet."
                    ),
                }
            )

    opportunities.sort(key=lambda o: (o["potential_clicks"], o["impressions"]), reverse=True)
    return opportunities[:30]


def detect_problems(
    current_rows: list[GscMetric],
    previous_rows: list[GscMetric],
) -> list[dict]:
    """Identify traffic/impression drops and pages dropping to 0 clicks."""
    cur_pages = _aggregate_by_key(current_rows, "page")
    prev_pages = _aggregate_by_key(previous_rows, "page")
    cur_queries = _aggregate_by_key(current_rows, "query")
    prev_queries = _aggregate_by_key(previous_rows, "query")

    problems: list[dict] = []

    for page, prev in prev_pages.items():
        cur = cur_pages.get(page, {"clicks": 0, "impressions": 0, "ctr": 0.0, "position": 0.0})
        if prev["clicks"] >= 10 and cur["clicks"] == 0:
            problems.append(
                {
                    "problem_type": "zero_clicks",
                    "severity": "critical",
                    "entity": page,
                    "entity_type": "page",
                    "prev_clicks": prev["clicks"],
                    "cur_clicks": 0,
                    "prev_impressions": prev["impressions"],
                    "cur_impressions": cur["impressions"],
                    "delta_clicks_pct": -100.0,
                    "message": (
                        f"La pagina è scesa a 0 click (aveva {prev['clicks']} click nel "
                        "periodo precedente)."
                    ),
                }
            )
            continue

        delta_clicks = _pct_delta(cur["clicks"], prev["clicks"])
        delta_impr = _pct_delta(cur["impressions"], prev["impressions"])
        if prev["clicks"] >= 20 and delta_clicks is not None and delta_clicks <= -30.0:
            problems.append(
                {
                    "problem_type": "traffic_drop",
                    "severity": "critical" if delta_clicks <= -50.0 else "warning",
                    "entity": page,
                    "entity_type": "page",
                    "prev_clicks": prev["clicks"],
                    "cur_clicks": cur["clicks"],
                    "prev_impressions": prev["impressions"],
                    "cur_impressions": cur["impressions"],
                    "delta_clicks_pct": delta_clicks,
                    "message": (
                        f"Calo click del {abs(delta_clicks):.1f}% ({prev['clicks']} -> "
                        f"{cur['clicks']})."
                    ),
                }
            )
        elif prev["impressions"] >= 100 and delta_impr is not None and delta_impr <= -35.0:
            problems.append(
                {
                    "problem_type": "impression_drop",
                    "severity": "warning",
                    "entity": page,
                    "entity_type": "page",
                    "prev_clicks": prev["clicks"],
                    "cur_clicks": cur["clicks"],
                    "prev_impressions": prev["impressions"],
                    "cur_impressions": cur["impressions"],
                    "delta_clicks_pct": delta_clicks or 0.0,
                    "message": (
                        f"Calo impressioni del {abs(delta_impr):.1f}% "
                        f"({prev['impressions']} -> {cur['impressions']})."
                    ),
                }
            )

    for query, prev in prev_queries.items():
        cur = cur_queries.get(query, {"clicks": 0, "impressions": 0, "ctr": 0.0, "position": 0.0})
        if (
            prev["position"] > 0
            and cur["position"] > 0
            and (cur["position"] - prev["position"]) >= 3.0
            and prev["impressions"] >= 50
        ):
            problems.append(
                {
                    "problem_type": "position_loss",
                    "severity": "warning",
                    "entity": query,
                    "entity_type": "query",
                    "prev_clicks": prev["clicks"],
                    "cur_clicks": cur["clicks"],
                    "prev_impressions": prev["impressions"],
                    "cur_impressions": cur["impressions"],
                    "delta_clicks_pct": _pct_delta(cur["clicks"], prev["clicks"]) or 0.0,
                    "message": (
                        f"Posizione peggiorata da {prev['position']:.1f} a "
                        f"{cur['position']:.1f}."
                    ),
                }
            )

    sev_rank = {"critical": 0, "warning": 1}
    problems.sort(key=lambda p: (sev_rank.get(p["severity"], 9), -p["prev_clicks"]))
    return problems[:30]
