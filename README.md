# SEO Dashboard

Piattaforma self-hosted dockerizzata per **Homelab**, pensata per consulenti SEO e gestione multi-cliente. Unisce in un'unica webapp:

1. **SEO Spider**: crawler asincrono per audit tecnici, rilevamento contenuti duplicati/quasi-duplicati e analisi Keyword Gap contro competitor o CSV.
2. **Google Search Console & Report Settimanali**: storicizzazione su PostgreSQL, viste Opportunità/Problemi, grafici trend, report settimanali con sintesi AI, export Markdown/PDF e invio automatico (Email, Telegram, Webhook).
3. **Agente Autonomo di Discovery & Schede**: monitoraggio fonti (RSS, sitemap, ricerche web, segnali da Spider/GSC), generazione schede tramite LLM (Ollama locale o provider cloud) con coda editoriale e pubblicazione diretta (WordPress, Webhook, Markdown/Git).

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
Espone 11 tool read-only su Clienti, SEO Spider (`list_crawls`, `get_crawl_summary`, `get_crawl_issues`, `get_duplicate_clusters`, `get_keyword_gap`), Search Console (`get_gsc_dashboard`, `get_gsc_opportunities`, `get_gsc_problems`), Report (`list_weekly_reports`) e Schede (`list_content_cards`).

---

## Deploy in Homelab & Backup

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
