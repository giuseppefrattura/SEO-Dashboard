# SEO Dashboard

Piattaforma self-hosted dockerizzata per **Homelab**, pensata per consulenti SEO e gestione multi-cliente. Unisce in un'unica webapp:

1. **SEO Spider Avanzato**: crawler asincrono per audit tecnici, rendering JS opzionale (Playwright), rilevamento contenuti duplicati/quasi-duplicati, **Crawl Diff** tra scansioni e analisi Keyword Gap contro competitor o CSV.
2. **Google Search Console, CWV & Report White-Label**: storicizzazione su PostgreSQL, viste Opportunità/Problemi, Core Web Vitals (PageSpeed Insights), report settimanali con sintesi AI, export Markdown/PDF brandizzati e link pubblici condivisibili (`/share/report/[token]`).
3. **Monitoraggio Tecnico, AI Visibility & Watchdog**: audit `robots.txt` per bot AI (`GPTBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`), validazione `llms.txt` / GEO score e Watchdog giornaliero con alert immediati.
4. **Analytics Esterni & SERP Rank Tracker**: integrazione **GA4 / Plausible / Umami** in vista blended con GSC e monitoraggio storico keyword via **SearXNG / Serper / Brave**.
5. **Agente Autonomo & Multi-Utente RBAC**: discovery fonti (RSS, sitemap, web, Spider/GSC), generazione schede LLM (Ollama o cloud), coda editoriale con pubblicazione diretta e gestione multi-utente (`admin`, `editor`, `viewer`) per cliente.

---

## Architettura

```text
[Reverse Proxy Homelab (Caddy / Traefik / Nginx)]
                      │
          ┌───────────┴───────────┐
          ▼                       ▼
   [Frontend: Next.js]     [Backend API: FastAPI]
   (UI, Grafici, Editor)    (REST, SSE, JWT, OAuth)
                                  │
          ┌───────────────────────┼───────────────────────┐
          ▼                       ▼                       ▼
   [PostgreSQL 16]            [Redis]           [Worker: ARQ + APScheduler]
 (Crawl, GSC, Schede)     (Coda & PubSub)       (Spider, Sync GSC, Agente)
```

---

## Avvio Rapido con Docker

```bash
git clone https://github.com/giuseppefrattura/SEO-Dashboard.git
cd SEO-Dashboard

cp .env.example .env
# Modifica .env impostando ADMIN_USERNAME, ADMIN_PASSWORD e JWT_SECRET_KEY

docker compose up -d --build
```

- **Web UI**: `http://localhost:3000`
- **Backend API & Swagger**: `http://localhost:8000/api/docs`
- **Healthcheck**: `http://localhost:8000/api/health`

Le migrazioni database Alembic vengono eseguite automaticamente all'avvio del servizio `api`.

---

## Configurazione `.env`

| Variabile | Descrizione |
| :--- | :--- |
| `ADMIN_USERNAME` | Username per accedere alla dashboard |
| `ADMIN_PASSWORD` | Password amministratore (verificata in tempo costante) |
| `JWT_SECRET_KEY` | Chiave segreta per firma token JWT |
| `ENCRYPTION_KEY` | Chiave Fernet opzionale (se vuota viene derivata da `JWT_SECRET_KEY`) |
| `DATABASE_URL` | Connessione PostgreSQL async (`postgresql+asyncpg://...`) |
| `REDIS_URL` | Connessione Redis per worker ARQ e streaming SSE |
| `NEXT_PUBLIC_API_URL` | URL pubblico/locale dell'API raggiungibile dal browser |
| `MCP_ENABLED` | Abilita di default il server MCP integrato (`false` di default) |

Le chiavi API esterne (OpenAI, Gemini, Anthropic, Ollama URL, Google OAuth, SMTP, Telegram, Webhook) e lo stato del Server MCP si configurano direttamente dalla pagina **Impostazioni** della UI e vengono cifrate su database.

---

## Server MCP Integrato

SEO Dashboard include un server **Model Context Protocol (MCP)** opzionale (`/api/v1/mcp`) attivabile/disattivabile a runtime dalla pagina **Impostazioni → Server MCP Integrato** oppure tramite `MCP_ENABLED=true` in `.env`.

1. Attiva il Server MCP dalla UI **Impostazioni** e genera la **MCP API Key**.
2. Copia lo snippet JSON mostrato in UI nel tuo client MCP (Antigravity, Cursor, Claude Desktop):
```json
{
  "mcpServers": {
    "seo-dashboard": {
      "url": "http://localhost:8000/api/v1/mcp",
      "headers": {
        "X-MCP-API-Key": "seomcp_..."
      }
    }
  }
}
```
Espone 18 tool read-only su Clienti, SEO Spider (`list_crawls`, `get_crawl_summary`, `get_crawl_issues`, `get_duplicate_clusters`, `get_keyword_gap`, `get_crawl_diff`), Search Console (`get_gsc_dashboard`, `get_gsc_opportunities`, `get_gsc_problems`), Report (`list_weekly_reports`), Schede (`list_content_cards`), Monitoraggio (`get_pagespeed_history`, `get_ai_visibility`, `get_watchdog_alerts`), Rank Tracker (`get_rank_tracker_summary`) e AI Auto-Fix (`list_autofix_jobs`, `get_autofix_job_diff`).

---

## AI Auto-Fix su GitHub (Siti Statici & Markdown)

Dalla pagina **AI Auto-Fix** (`/autofix`) o direttamente dai pulsanti **Fix AI** presenti su Problemi Spider, Alert Watchdog, AI Visibility e GSC è possibile generare automaticamente una **Pull Request verso `master`** (senza clonare il repository in locale) per siti statici/Markdown (`HTML`, `Hugo`, `Astro`, `Jekyll`, `Eleventy`):

1. Genera un **Fine-Grained Personal Access Token** su GitHub limitato al solo repository del sito con permessi:
   - `Contents`: Read and write
   - `Pull requests`: Read and write
   - `Commit statuses` / `Checks`: Read-only
2. Collega il repository in **AI Auto-Fix → Repository GitHub** indicando branch (`master`), stack e preferenza di auto-merge.
3. Verifica lo **Unified Diff** generato e lo stato CI nella dashboard, poi clicca **Approva & Merge su master** (con possibilità di **Rollback** 1-click).

---

## Tema Chiaro/Scuro & Integrazione Umami

- **Tema Chiaro / Scuro**: di default SEO Dashboard segue la preferenza del sistema operativo (`color-scheme: light dark`), con toggle rapido nella sidebar e selettore esplicito **Sistema / Chiaro / Scuro** in **Impostazioni → Aspetto & Tema**.
- **Umami (`umami-software/umami`)**: in **Analytics & SERP → Umami Analytics** supporta sia **Umami Self-Hosted** (URL + `username` + `password` con login/refresh JWT automatico) sia **Umami Cloud** (API Key), con autodiscovery dei siti (`/api/websites`), visitatori attivi live, grafico trend e breakdown (pagine, referrer, paesi, dispositivi e browser).

---

## Deploy in Homelab & Backup

- **Deploy Automatico su Server (`x64.giuseppefrattura.it`)**: guida completa per GitHub Actions (`GHCR` + `SSH` + Cloudflare Tunnel) in [`docs/DEPLOY_X64.md`](docs/DEPLOY_X64.md) con [`docker-compose.prod.yml`](docker-compose.prod.yml).
- **Reverse Proxy**: esempi pronti in [`deploy/reverse-proxy/`](deploy/reverse-proxy/) per **Caddy**, **Traefik** e **Nginx** (con `proxy_buffering off` per gli stream SSE).
- **Backup & Restore PostgreSQL**:
  ```bash
  ./deploy/scripts/backup-db.sh ./backups
  ./deploy/scripts/restore-db.sh ./backups/seodashboard_YYYYMMDD_HHMMSS.sql.gz
  ```
- **Google Search Console OAuth**: segui la guida passo-passo in [`docs/GOOGLE_OAUTH_SETUP.md`](docs/GOOGLE_OAUTH_SETUP.md).

---

## Sviluppo Locale & Test

### Backend
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
# Opzionale per rendering JS/SPA nello Spider:
# .venv/bin/pip install -e ".[js]" && .venv/bin/playwright install chromium
.venv/bin/ruff check .
.venv/bin/pytest -v
```

### Frontend
```bash
cd frontend
npm install
npm run lint
npm run build
```

---

## Roadmap & Nuove Feature

Lo stato dei task `v1.0` e le feature future in backlog sono tracciati in [`REQUIREMENTS.md`](REQUIREMENTS.md).

## Licenza

Distribuito sotto licenza MIT. Vedi [`LICENSE`](LICENSE).
