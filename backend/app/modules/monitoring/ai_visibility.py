import json
import uuid
from urllib.parse import urlparse

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.monitoring import AiVisibilityAudit
from app.modules.llm.client import LLMClient, LLMConfigurationError

AI_BOTS = [
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "PerplexityBot",
    "Google-Extended",
]


def _normalize_origin(domain: str) -> str:
    raw = domain.strip()
    if not raw.startswith(("http://", "https://")):
        raw = f"https://{raw}"
    parsed = urlparse(raw)
    return f"{parsed.scheme}://{parsed.netloc}".rstrip("/")


def parse_ai_bot_rules(robots_text: str) -> dict[str, str]:
    """Evaluate robots.txt User-agent blocks for common AI crawlers."""
    blocks: dict[str, list[str]] = {}
    current_agents: list[str] = []

    for raw_line in robots_text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, val = line.split(":", 1)
        k_low = key.strip().lower()
        v_clean = val.strip()
        if k_low == "user-agent":
            if current_agents and any(a in blocks for a in current_agents):
                current_agents = [v_clean.lower()]
            else:
                current_agents.append(v_clean.lower())
            blocks.setdefault(v_clean.lower(), [])
        elif k_low in ("disallow", "allow") and current_agents:
            for ag in current_agents:
                blocks.setdefault(ag, []).append(f"{k_low}:{v_clean}")

    wildcard_rules = blocks.get("*", [])
    wildcard_blocked = "disallow:/" in [r.lower() for r in wildcard_rules]

    rules: dict[str, str] = {}
    for bot in AI_BOTS:
        bot_rules = blocks.get(bot.lower())
        if bot_rules is not None:
            lowered = [r.lower() for r in bot_rules]
            if "disallow:/" in lowered:
                rules[bot] = "blocked"
            elif any(r.startswith("disallow:") and r != "disallow:" for r in lowered):
                rules[bot] = "partial"
            else:
                rules[bot] = "allowed"
        else:
            rules[bot] = "blocked" if wildcard_blocked else "allowed"
    return rules


def _validate_llms_txt(text: str) -> tuple[bool, str]:
    cleaned = text.strip()
    if not cleaned:
        return False, ""
    has_heading = any(line.lstrip().startswith("#") for line in cleaned.splitlines())
    has_links_or_sections = ("http" in cleaned) or ("##" in cleaned) or (len(cleaned) >= 60)
    return bool(has_heading and has_links_or_sections), cleaned[:600]


async def run_ai_visibility_audit(
    db: AsyncSession,
    client_id: uuid.UUID,
    domain: str,
    brand_name: str = "",
    queries: list[str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> AiVisibilityAudit:
    """Audit AI bot rules in robots.txt, validate llms.txt, and check AI brand citations."""
    origin = _normalize_origin(domain)
    client_kwargs: dict = {"timeout": httpx.Timeout(20.0), "follow_redirects": True}
    if transport is not None:
        client_kwargs["transport"] = transport

    robots_found = False
    ai_bot_rules: dict[str, str] = {bot: "allowed" for bot in AI_BOTS}
    llms_found = False
    llms_valid = False
    llms_excerpt = ""

    async with httpx.AsyncClient(**client_kwargs) as client:
        try:
            r_resp = await client.get(f"{origin}/robots.txt")
            if r_resp.status_code == 200 and r_resp.text.strip():
                robots_found = True
                ai_bot_rules = parse_ai_bot_rules(r_resp.text)
        except Exception:
            pass

        try:
            l_resp = await client.get(f"{origin}/llms.txt")
            if l_resp.status_code == 200 and l_resp.text.strip():
                llms_found = True
                llms_valid, llms_excerpt = _validate_llms_txt(l_resp.text)
        except Exception:
            pass

    citation_checks: list[dict] = []
    target_brand = (brand_name or urlparse(origin).netloc).strip()
    if queries:
        try:
            llm = await LLMClient.from_db(db, transport=transport)
            for q in queries[:5]:
                try:
                    resp = await llm.generate(
                        prompt=(
                            f"Domanda utente: {q}\n"
                            "Elenca fino a 5 brand o fonti web autorevoli pertinenti in JSON "
                            'con chiave `"brands"` (array di stringhe).'
                        ),
                        system_prompt="Rispondi esclusivamente in JSON valido.",
                        max_tokens=300,
                    )
                    raw = (
                        resp.text.strip()
                        .removeprefix("```json")
                        .removeprefix("```")
                        .removesuffix("```")
                        .strip()
                    )
                    parsed = json.loads(raw)
                    brands = [str(b) for b in (parsed.get("brands") or [])]
                    cited = any(target_brand.lower() in b.lower() for b in brands)
                    citation_checks.append(
                        {"query": q, "cited": cited, "mentioned_brands": brands[:5]}
                    )
                except (LLMConfigurationError, json.JSONDecodeError, httpx.HTTPError, ValueError):
                    citation_checks.append(
                        {"query": q, "cited": False, "mentioned_brands": [], "skipped": True}
                    )
        except Exception:
            pass

    allowed_bots = sum(1 for status in ai_bot_rules.values() if status == "allowed")
    bot_score = int(round((allowed_bots / len(AI_BOTS)) * 45))
    llms_score = 35 if llms_valid else (15 if llms_found else 0)
    citation_score = 0
    evaluated_citations = [c for c in citation_checks if not c.get("skipped")]
    if evaluated_citations:
        cited_cnt = sum(1 for c in evaluated_citations if c.get("cited"))
        citation_score = int(round((cited_cnt / len(evaluated_citations)) * 20))
    else:
        # Neutral baseline when no LLM citation check was run.
        citation_score = 10

    geo_score = min(100, bot_score + llms_score + citation_score)

    recommendations: list[str] = []
    blocked = [b for b, st in ai_bot_rules.items() if st == "blocked"]
    if blocked:
        recommendations.append(
            f"Sblocca in robots.txt i crawler AI desiderati ({', '.join(blocked)}) se vuoi "
            "massimizzare la visibilità nelle risposte generative."
        )
    if not llms_found:
        recommendations.append(
            "Pubblica un file /llms.txt strutturato con titoli Markdown e link alle pagine chiave."
        )
    elif not llms_valid:
        recommendations.append(
            "Migliora /llms.txt includendo intestazione H1 (#), descrizioni e URL chiave."
        )
    if evaluated_citations and all(not c["cited"] for c in evaluated_citations):
        recommendations.append(
            f"Il brand '{target_brand}' non risulta citato nelle query testate: rafforza entità "
            "Schema.org e guide verticali."
        )

    audit = AiVisibilityAudit(
        client_id=client_id,
        domain=origin,
        robots_found=robots_found,
        ai_bot_rules=ai_bot_rules,
        llms_txt_found=llms_found,
        llms_txt_valid=llms_valid,
        llms_txt_excerpt=llms_excerpt,
        citation_checks=citation_checks,
        geo_score=geo_score,
        recommendations=recommendations,
    )
    db.add(audit)
    await db.commit()
    await db.refresh(audit)
    return audit
