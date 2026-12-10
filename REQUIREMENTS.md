# SEO Dashboard — Documento dei Requisiti & Task

- **Versione target corrente**: `v1.3.0`
- **Ultimo aggiornamento**: `2026-12-10`
- **Scopo del documento**: Fonte unica di verità per requisiti funzionali, architetturali e tracciamento dello stato di avanzamento di **SEO Dashboard**. Ogni nuova feature va definita qui prima di passare all'implementazione.

---

## 1. Riepilogo Avanzamento

| Fase | Completati | Totali | Avanzamento (%) | Stato |
| :--- | :---: | :---: | :---: | :--- |
| Fase 1 — Bootstrap, Docker & Fondamenta | 11 | 11 | 100% | `DONE` |
| Fase 2 — SEO Spider | 10 | 10 | 100% | `DONE` |
| Fase 3 — Google Search Console & Report Settimanali | 9 | 9 | 100% | `DONE` |
| Fase 4 — Agente Autonomo di Discovery & Schede | 10 | 10 | 100% | `DONE` |
| Fase 5 — Hardening Homelab & Release GitHub v1.0 | 6 | 6 | 100% | `DONE` |
| **Totale v1.0** | **46** | **46** | **100%** | **`DONE`** |
| Fase 6 — Server MCP Integrato (v1.1) | 6 | 6 | 100% | `DONE` |
| Fase 7 — Spider Avanzato & Multi-Utente (v1.1) | 6 | 6 | 100% | `DONE` |
| Fase 8 — Monitoring, AI Visibility & White-Label (v1.1) | 8 | 8 | 100% | `DONE` |
| Fase 9 — Analytics Esterni & SERP Rank Tracker (v1.1) | 7 | 7 | 100% | `DONE` |
| Fase 10 — AI Auto-Fix su GitHub (v1.2) | 8 | 8 | 100% | `DONE` |
| Fase 11 — Dark Mode & Integrazione Umami (v1.3) | 8 | 8 | 100% | `DONE` |
| **Totale Complessivo** | **89** | **89** | **100%** | **`DONE`** |

---

## 2. Legenda Livelli di Avanzamento

Ogni task utilizza una checkbox standard Markdown affiancata da un tag di stato esplicito:

- `[ ]` `TODO` — Pianificato, non ancora iniziato
- `[~]` `IN_PROGRESS` — In lavorazione
- `[!]` `BLOCKED` — Bloccato (specificare sempre il motivo accanto al task)
- `[x]` `DONE` — Completato e verificato

---

## 3. Processo per Aggiungere Nuove Feature

Per mantenere allineati analisi, pianificazione e codice, ogni nuova funzionalità deve seguire questo flusso obbligatorio:

1. **Proposta nel Backlog**: Aggiungere la nuova feature nella sezione [Backlog — Nuove Feature Future (`v1.1+`)](#5-backlog--nuove-feature-future-v11) (oppure in una nuova fase/versione dedicata) assegnando il primo ID progressivo disponibile (`F-XXX`).
2. **Specifica e Scomposizione**: Definire obiettivo, criteri di accettazione e scomporre il lavoro in task concreti e verificabili con ID progressivo (`T-XXX`) in stato `[ ]` `TODO`.
3. **Promozione & Sviluppo**: Quando la feature viene pianificata per lo sviluppo, spostarla nella release/fase attiva, aggiornare la tabella di riepilogo e portare i task in `[~]` `IN_PROGRESS`.
4. **Chiusura & Verifica**: Completata l'implementazione e i relativi test, marcare i task `[x]` `DONE` e aggiornare conteggi e percentuali nella sezione **Riepilogo Avanzamento**.

### Template Feature (copia/incolla)

```markdown
### F-XXX — [Titolo Feature]
- **Stato**: `TODO`
- **Target**: `v1.X`
- **Obiettivo**: Breve descrizione del valore aggiunto e del caso d'uso.
- **Criteri di accettazione**:
  - Criterio verificabile 1
  - Criterio verificabile 2
- **Task**:
  - [ ] `TODO` **T-XXX**: Descrizione concreta del primo task tecnico
  - [ ] `TODO` **T-XXX**: Descrizione concreta del secondo task tecnico
```

---

## 4. Requisiti & Task v1.0

### Fase 1 — Bootstrap, Docker & Fondamenta

#### F-001 — Struttura repository e ambiente Docker
- **Stato**: `DONE`
- **Obiettivo**: Predisporre la struttura del repository pronta per GitHub e lo stack Docker Compose per l'esecuzione in homelab.
- **Criteri di accettazione**:
  - Un unico comando `docker compose up -d` avvia `web`, `api`, `worker`, `db` e `redis` con healthcheck funzionanti.
  - Tutte le configurazioni sensibili sono esternalizzate in `.env` partendo da `.env.example`.
- **Task**:
  - [x] `DONE` **T-001**: Creare la struttura delle directory (`backend/`, `frontend/`, `.github/workflows/`) e `.gitignore`
  - [x] `DONE` **T-002**: Configurare `docker-compose.yml` con i servizi `web`, `api`, `worker`, `db` (PostgreSQL 16) e `redis`, volumi persistenti e healthcheck
  - [x] `DONE` **T-003**: Creare `.env.example` con tutte le variabili di configurazione (credenziali admin `ADMIN_USERNAME` e `ADMIN_PASSWORD`, DB, Redis, JWT secret, encryption key, porte)

#### F-002 — Backend FastAPI, Database e Autenticazione
- **Stato**: `DONE`
- **Obiettivo**: Mettere in piedi il backend API asincrono, la persistenza su PostgreSQL, la coda job su Redis e l'accesso protetto.
- **Criteri di accettazione**:
  - Le migrazioni Alembic creano lo schema iniziale senza errori.
  - Le API protette richiedono un token JWT valido ottenuto tramite login con `ADMIN_USERNAME` e `ADMIN_PASSWORD` configurati nel file `.env`.
- **Task**:
  - [x] `DONE` **T-004**: Inizializzare progetto Python (`pyproject.toml`) con FastAPI, SQLAlchemy 2.x, Alembic, Pydantic e ARQ
  - [x] `DONE` **T-005**: Configurare connessione PostgreSQL, migrazioni Alembic iniziali e worker ARQ + APScheduler su Redis
  - [x] `DONE` **T-006**: Implementare autenticazione locale con username e password impostati in `.env` (`ADMIN_USERNAME`, `ADMIN_PASSWORD`), verifica sicura in tempo costante, sessione JWT e middleware di protezione API

#### F-003 — Gestione Multi-Cliente, Progetti & Settings
- **Stato**: `DONE`
- **Obiettivo**: Supportare più clienti/siti web isolati e gestire in sicurezza le credenziali esterne.
- **Criteri di accettazione**:
  - È possibile creare, modificare ed eliminare clienti con i rispettivi domini target e competitor.
  - API key e token sono cifrati a riposo nel database.
- **Task**:
  - [x] `DONE` **T-007**: Creare modelli e CRUD API per `Client`, `Site` (domini target) e `Competitor`
  - [x] `DONE` **T-008**: Implementare modulo di crittografia su DB per salvare in sicurezza credenziali Google OAuth, API key LLM, URL Ollama e webhook
  - [x] `DONE` **T-009**: Creare endpoint e UI Settings per configurare provider AI, OAuth e canali di notifica

#### F-004 — Frontend Next.js & CI GitHub Actions
- **Stato**: `DONE`
- **Obiettivo**: Costruire la shell applicativa moderna e automatizzare i controlli di qualità su GitHub.
- **Criteri di accettazione**:
  - L'interfaccia web consente il login, la navigazione tra i moduli e la selezione del cliente attivo.
  - La pipeline CI esegue lint, test e build Docker ad ogni push/PR.
- **Task**:
  - [x] `DONE` **T-010**: Inizializzare app Next.js (App Router, TypeScript, Tailwind CSS, shadcn/ui) con login, layout sidebar e selettore cliente
  - [x] `DONE` **T-011**: Configurare `.github/workflows/ci.yml` per lint, test backend/frontend e build delle immagini Docker

---

### Fase 2 — SEO Spider

#### F-005 — Motore Crawler Asincrono & Audit Tecnico
- **Stato**: `DONE`
- **Obiettivo**: Analizzare la struttura tecnica di un sito web individuando errori bloccanti, avvisi SEO e anomalie di linking.
- **Criteri di accettazione**:
  - Il crawler rispetta rate-limit, limiti di profondità/URL e opzionalmente `robots.txt`.
  - Ogni URL scansionato espone tutte le metriche tecniche e le segnalazioni classificate per severità.
- **Task**:
  - [x] `DONE` **T-012**: Implementare crawler asincrono con `httpx` + `selectolax` (rate-limit configurabile, max URL/profondità, rispetto opzionale `robots.txt`, discovery da `sitemap.xml`)
  - [x] `DONE` **T-013**: Estrarre metriche tecniche per URL (status code, catene redirect, canonical, meta title/description, H1–H6, word count, link interni/esterni, broken link 4xx/5xx, immagini senza `alt`, `noindex`/`nofollow`, JSON-LD, TTFB)
  - [x] `DONE` **T-014**: Implementare rilevamento pagine orfane e regole di severità (Critici / Avvisi / Info) salvate su PostgreSQL

#### F-006 — Rilevamento Contenuti Duplicati & Quasi-Duplicati
- **Stato**: `DONE`
- **Obiettivo**: Individuare duplicazioni esatte e contenuti molto simili all'interno del sito scansionato.
- **Criteri di accettazione**:
  - I duplicati esatti e quasi-duplicati sopra soglia configurabile vengono raggruppati in cluster consultabili.
- **Task**:
  - [x] `DONE` **T-015**: Implementare hashing SHA-256 del testo principale normalizzato per individuare duplicati esatti
  - [x] `DONE` **T-016**: Implementare calcolo SimHash / MinHash con soglia configurabile (es. >85%) e raggruppamento in cluster

#### F-007 — Analisi Keyword Gap & Cannibalizzazione
- **Stato**: `DONE`
- **Obiettivo**: Scoprire opportunità di keyword mancanti rispetto ai competitor e conflitti interni di intento.
- **Criteri di accettazione**:
  - Il sistema genera una matrice keyword gap confrontando il sito target con 1–3 competitor o liste CSV.
  - Segnala potenziali cannibalizzazioni e pagine con contenuto scarso su query rilevanti.
- **Task**:
  - [x] `DONE` **T-017**: Implementare estrazione keyword/n-grammi principali dalle pagine tramite TF-IDF (`scikit-learn`) con integrazione opzionale query GSC
  - [x] `DONE` **T-018**: Implementare scansione siti competitor (1–3 domini) o import CSV keyword per calcolare il gap di topic/keyword
  - [x] `DONE` **T-019**: Aggiungere rilevamento cannibalizzazione interna e pagine thin-content su query ad alte impressioni

#### F-008 — Interfaccia UI Spider & Export
- **Stato**: `DONE`
- **Obiettivo**: Offrire una UI reattiva per avviare crawl, seguire il progresso dal vivo ed esplorare/esportare i risultati.
- **Criteri di accettazione**:
  - L'utente vede l'avanzamento in tempo reale via SSE e può filtrare ed esportare i dati in CSV/JSON.
- **Task**:
  - [x] `DONE` **T-020**: Implementare endpoint SSE per avanzamento crawl in tempo reale e pagina di lancio/monitoraggio crawl
  - [x] `DONE` **T-021**: Creare dashboard audit con riepilogo severità, tabella URL filtrabile, vista cluster duplicati, matrice keyword gap ed export CSV/JSON

---

### Fase 3 — Google Search Console & Report Settimanali

#### F-009 — Integrazione OAuth 2.0 & Sync Giornaliero GSC
- **Stato**: `DONE`
- **Obiettivo**: Collegare in sicurezza le proprietà Google Search Console dei clienti e storicizzarne i dati su PostgreSQL.
- **Criteri di accettazione**:
  - Il collegamento OAuth salva refresh token cifrati e consente la selezione di proprietà `sc-domain:` o URL-prefix.
  - Il sync giornaliero popola senza duplicati lo storico click, impressioni, CTR e posizione media.
- **Task**:
  - [x] `DONE` **T-022**: Implementare flusso OAuth 2.0 Google Search Console con refresh token cifrato e selezione proprietà (`sc-domain:` o URL-prefix)
  - [x] `DONE` **T-023**: Creare job schedulato giornaliero su ARQ/APScheduler per sincronizzare metriche (click, impressioni, CTR, posizione media per data, query, pagina, device, paese) su PostgreSQL

#### F-010 — Dashboard Google Search Console
- **Stato**: `DONE`
- **Obiettivo**: Monitorare l'andamento organico ed evidenziare automaticamente opportunità di crescita e criticità.
- **Criteri di accettazione**:
  - La dashboard mostra KPI con delta WoW/MoM, trend grafici e viste dedicate a Opportunità e Problemi.
- **Task**:
  - [x] `DONE` **T-024**: Realizzare vista KPI con delta WoW/MoM, grafici trend temporali (Recharts) e tabelle top query/pagine
  - [x] `DONE` **T-025**: Implementare vista Opportunità (keyword in striking distance posizioni 4–20 con alte impressioni, CTR anomalo rispetto alla posizione)
  - [x] `DONE` **T-026**: Implementare vista Problemi (cali improvvisi di traffico/impressioni, pagine in perdita o scese a 0 click)

#### F-011 — Generatore Report Settimanali Automatici
- **Stato**: `DONE`
- **Obiettivo**: Generare ogni settimana un report strutturato con confronti temporali, problemi, possibilità e sintesi azionabile.
- **Criteri di accettazione**:
  - Ogni settimana (su giorno/orario configurabile) viene prodotto e archiviato un report completo per ciascun cliente attivo.
- **Task**:
  - [x] `DONE` **T-027**: Implementare motore di calcolo confronto 7 giorni vs 7 giorni precedenti (e YoY se disponibile) con rilevamento automatico anomalie e opportunità
  - [x] `DONE` **T-028**: Aggiungere generazione opzionale del riassunto esecutivo e lista azioni prioritarie tramite LLM + archivio storico report in dashboard

#### F-012 — Export Report & Notifiche
- **Stato**: `DONE`
- **Obiettivo**: Rendere i report facilmente condivisibili e recapitati automaticamente sui canali preferiti.
- **Criteri di accettazione**:
  - I report sono esportabili in Markdown/PDF e recapitati via Email, Telegram o Webhook.
- **Task**:
  - [x] `DONE` **T-029**: Implementare export report settimanali in formato Markdown e PDF
  - [x] `DONE` **T-030**: Implementare invio automatico settimanale tramite Email (SMTP), Telegram e Webhook Discord/Slack

---

### Fase 4 — Agente Autonomo di Discovery & Schede

#### F-013 — Gestione Fonti di Discovery & Deduplica
- **Stato**: `DONE`
- **Obiettivo**: Permettere all'agente di monitorare fonti esterne e segnali interni per scoprire nuovi argomenti da trasformare in schede.
- **Criteri di accettazione**:
  - L'agente legge periodicamente le fonti configurate, scarta duplicati già elaborati e assegna un punteggio di rilevanza.
- **Task**:
  - [x] `DONE` **T-031**: Creare CRUD fonti di discovery per progetto (feed RSS/Atom, sitemap/pagine monitorate, ricerche web via SearXNG/Brave/Tavily, segnali automatici da Keyword Gap e GSC)
  - [x] `DONE` **T-032**: Implementare job periodico di discovery con deduplica rispetto a contenuti già trattati e calcolo punteggio di rilevanza

#### F-014 — Astrazione Provider LLM & Osservabilità
- **Stato**: `DONE`
- **Obiettivo**: Supportare sia LLM cloud che modelli locali Ollama mantenendo controllo su costi, token e tracciabilità dell'agente.
- **Criteri di accettazione**:
  - Il sistema può cambiare provider/modello da Settings senza modificare la logica di pipeline.
  - Ogni esecuzione dell'agente mostra log step-by-step nella UI.
- **Task**:
  - [x] `DONE` **T-033**: Implementare layer unificato multi-provider (OpenAI, Gemini, Anthropic e Ollama locale) con limiti configurabili di token/costo
  - [x] `DONE` **T-034**: Registrare log step-by-step delle esecuzioni dell'agente e stream stato avanzamento verso la UI

#### F-015 — Template Schede & Pipeline Agente
- **Stato**: `DONE`
- **Obiettivo**: Generare schede complete, coerenti e ottimizzate SEO partendo dai contenuti scoperti dall'agente.
- **Criteri di accettazione**:
  - Le schede generate seguono il template configurato e includono meta SEO, JSON-LD e suggerimenti di link interni dai dati dello Spider.
- **Task**:
  - [x] `DONE` **T-035**: Creare sistema di template personalizzabili per le "Schede" (campi strutturati, prompt, schema JSON-LD, formato output)
  - [x] `DONE` **T-036**: Implementare pipeline agente `Discover → Research → Drafting` (fetch fonti, estrazione entità, generazione titolo, slug SEO, meta title/description, corpo Markdown/HTML, JSON-LD, tag/categorie e suggerimenti di link interni dai dati dello Spider)

#### F-016 — Coda Editoriale & Editor Schede
- **Stato**: `DONE`
- **Obiettivo**: Offrire controllo editoriale human-in-the-loop (con auto-publish opzionale) prima della pubblicazione online.
- **Criteri di accettazione**:
  - L'utente può rivedere, modificare in Markdown con anteprima live, verificare le fonti citate e approvare o pubblicare la scheda.
- **Task**:
  - [x] `DONE` **T-037**: Implementare macchina a stati della coda editoriale (`Bozza` → `In Revisione` → `Approvata` → `Pubblicata`) con regola opzionale di auto-publish per fonte
  - [x] `DONE` **T-038**: Creare UI coda editoriale con editor Markdown, anteprima live e pannello citazione fonti usate

#### F-017 — Connettori di Pubblicazione v1
- **Stato**: `DONE`
- **Obiettivo**: Pubblicare le schede approvate direttamente online sui target configurati.
- **Criteri di accettazione**:
  - Almeno un connettore configurato consente la pubblicazione end-to-end registrando URL pubblico e stato di conferma.
- **Task**:
  - [x] `DONE` **T-039**: Implementare connettore di pubblicazione verso WordPress REST API
  - [x] `DONE` **T-040**: Implementare connettore Webhook generico (per n8n/Make/CMS custom) ed export Markdown/Git

---

### Fase 5 — Hardening Homelab & Release GitHub v1.0

#### F-018 — Ottimizzazione Docker, Reverse Proxy & Backup
- **Stato**: `DONE`
- **Obiettivo**: Rendere lo stack stabile, leggero e sicuro per esecuzione continua 24/7 in homelab.
- **Criteri di accettazione**:
  - Immagini Docker multi-stage ridotte, esempi reverse proxy testati e script di backup/restore PostgreSQL funzionante.
- **Task**:
  - [x] `DONE` **T-041**: Ottimizzare `Dockerfile` backend e frontend con build multi-stage per ridurre impronta RAM/disco nell'homelab
  - [x] `DONE` **T-042**: Aggiungere esempi di configurazione reverse proxy (Traefik/Caddy/Nginx) e script di backup/restore PostgreSQL

#### F-019 — Documentazione & Licenza
- **Stato**: `DONE`
- **Obiettivo**: Fornire documentazione chiara per installazione, setup OAuth e contributo su GitHub.
- **Criteri di accettazione**:
  - Un nuovo utente riesce ad avviare l'app in locale/homelab seguendo solo `README.md` e la guida OAuth.
- **Task**:
  - [x] `DONE` **T-043**: Scrivere `README.md` completo con architettura, guida rapida Docker, deploy homelab e descrizione funzionalità
  - [x] `DONE` **T-044**: Scrivere guida dedicata alla configurazione Google OAuth (GSC) e aggiungere file `LICENSE`

#### F-020 — Release su GHCR & Tag v1.0.0
- **Stato**: `DONE`
- **Obiettivo**: Automatizzare il rilascio delle immagini container su GitHub Container Registry e pubblicare la v1.0.0.
- **Criteri di accettazione**:
  - Il push di un tag semver pubblica le immagini su GHCR e i test end-to-end sullo stack completo passano.
- **Task**:
  - [x] `DONE` **T-045**: Configurare `.github/workflows/release.yml` per build e pubblicazione automatica immagini su GitHub Container Registry (GHCR)
  - [x] `DONE` **T-046**: Eseguire test end-to-end su stack Docker completo e pubblicare release `v1.0.0`

---

### Fase 6 — Server MCP Integrato (v1.1)

#### F-026 — Server MCP Integrato con Attivazione/Disattivazione
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Esporre un server Model Context Protocol (MCP) direttamente nell'applicazione per permettere ad assistenti AI e IDE esterni (es. Antigravity, Cursor, Claude Desktop) di interrogare in sicurezza clienti, crawl SEO, dati Search Console, report e schede, con possibilità di attivare o disattivare il servizio a runtime e da configurazione.
- **Criteri di accettazione**:
  - Il server MCP può essere attivato o disattivato tramite variabile `.env` (`MCP_ENABLED=false` di default) e tramite toggle nella sezione **Impostazioni** (`mcp_enabled` su `app_settings`); quando disattivato, gli endpoint MCP rifiutano le richieste (`404`/`503`).
  - L'accesso MCP è protetto tramite `mcp_api_key` dedicata (cifrata su DB) o token JWT valido.
  - I client MCP possono elencare e invocare i tool di consultazione (e avvio operazioni consentite) su Clienti, SEO Spider, Search Console, Report Settimanali e Coda Editoriale.
  - La pagina Impostazioni mostra stato attivo/disattivo, toggle di attivazione, generazione/rigenerazione API key MCP e snippet JSON pronto da copiare per i client MCP.
- **Task**:
  - [x] `DONE` **T-047**: Aggiungere flag `MCP_ENABLED` in `.env.example` / `Settings` e impostazioni DB `mcp_enabled` (booleano) e `mcp_api_key` (segreto cifrato) con gate runtime sui route MCP
  - [x] `DONE` **T-048**: Implementare endpoint server MCP (`GET`/`POST /api/v1/mcp` JSON-RPC 2.0 / Streamable HTTP & SSE) con autenticazione tramite `mcp_api_key` o JWT Bearer
  - [x] `DONE` **T-049**: Esporre i tool MCP per Clienti e SEO Spider (`list_clients`, `list_crawls`, `get_crawl_summary`, `get_crawl_issues`, `get_duplicate_clusters`, `get_keyword_gap`)
  - [x] `DONE` **T-050**: Esporre i tool MCP per Search Console, Report e Agente (`get_gsc_dashboard`, `get_gsc_opportunities`, `get_gsc_problems`, `list_weekly_reports`, `list_content_cards`)
  - [x] `DONE` **T-051**: Aggiungere nella UI **Impostazioni** la sezione **Server MCP** con toggle Attiva/Disattiva, stato runtime, rotazione `mcp_api_key` e snippet JSON di configurazione client copiabile
  - [x] `DONE` **T-052**: Scrivere test backend dedicati per verifica disattivazione (`MCP_ENABLED=false`), autenticazione `mcp_api_key`, discovery `tools/list` e invocazione `tools/call`, aggiornando `README.md`

---

### Fase 7 — Spider Avanzato & Multi-Utente (v1.1)

#### F-021 — Rendering JavaScript / SPA nello Spider
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Supportare opzionalmente il rendering JavaScript tramite Playwright nei crawl dello Spider per siti SPA o client-side rendered.
- **Criteri di accettazione**:
  - `CrawlConfig` espone `render_js` e `js_wait_ms`, salvando `rendered_with_js` per pagina.
  - Il toggle è attivabile dalla UI di lancio crawl dello Spider.
- **Task**:
  - [x] `DONE` **T-053**: Implementare modulo `renderer.py` con supporto Playwright opzionale (`js_renderer` iniettabile in `AsyncSpider`), campo `rendered_with_js` su `CrawledPage` e toggle in UI Spider

#### F-024 — Crawl Diff (Confronto tra scansioni)
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Confrontare automaticamente l'ultimo crawl con uno precedente evidenziando nuovi 4xx/5xx, cambi di title/canonical e nuove pagine `noindex`.
- **Criteri di accettazione**:
  - L'API `GET /api/v1/spider/crawls/{crawl_id}/diff` calcola il diff rispetto al crawl precedente (o `baseline_crawl_id`).
  - La UI Spider mostra la tab dedicata **Diff Crawl**.
- **Task**:
  - [x] `DONE` **T-054**: Implementare motore `diff.py` e endpoint `GET /api/v1/spider/crawls/{crawl_id}/diff` con tab dedicata nella UI Spider

#### F-022 — Multi-Utente & Controllo Accessi per Cliente
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Permettere l'accesso multi-utente con ruoli (`admin`, `editor`, `viewer`) e assegnazione granulare ai clienti.
- **Criteri di accettazione**:
  - Oltre al superadmin `.env`, gli utenti su DB possono autenticarsi via `/api/v1/auth/login` con password hashata PBKDF2.
  - Gli utenti non admin vedono solo i clienti assegnati e rispettano i permessi di lettura/scrittura.
- **Task**:
  - [x] `DONE` **T-055**: Creare modelli `User` e `UserClientAccess` con migrazione Alembic `0005_v1_1_features`
  - [x] `DONE` **T-056**: Estendere `security.py` e `/api/v1/auth` per utenti DB, ruoli `admin`/`editor`/`viewer` e `assert_client_access`
  - [x] `DONE` **T-057**: Creare CRUD `/api/v1/users` (admin-only) + assegnazione permessi per cliente e UI gestione utenti in Impostazioni
  - [x] `DONE` **T-058**: Scrivere test backend `test_users_and_rbac.py` e `test_spider_v1_1.py`

---

### Fase 8 — Monitoring, AI Visibility & White-Label (v1.1)

#### F-023 — Monitoraggio Core Web Vitals & PageSpeed Insights
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Eseguire controlli PageSpeed Insights (Performance/SEO/Accessibility, LCP, INP, CLS, FCP, TTFB) e includerli nei report settimanali.
- **Criteri di accettazione**:
  - Gli snapshot CWV sono salvati su `pagespeed_snapshots` e consultabili in UI.
- **Task**:
  - [x] `DONE` **T-059**: Implementare `pagespeed.py` + endpoint `/api/v1/monitoring/pagespeed` e integrazione nei report settimanali

#### F-025 — AI Visibility / GEO & AI Bot Audit
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Analizzare `robots.txt` per i bot AI (`GPTBot`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`), validare `llms.txt` e stimare lo score GEO + citazioni AI.
- **Criteri di accettazione**:
  - L'audit calcola `geo_score` (0–100), regole bot AI, stato `llms.txt` e raccomandazioni salvati su `ai_visibility_audits`.
- **Task**:
  - [x] `DONE` **T-060**: Implementare `ai_visibility.py` + endpoint `/api/v1/monitoring/ai-visibility`

#### F-027 — Watchdog `robots.txt` / Sitemap / Meta Critici
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Monitorare giornalmente `robots.txt`, `sitemap.xml` e homepage inviando alert immediati in caso di modifiche critiche o `noindex`.
- **Criteri di accettazione**:
  - Ogni controllo salva `WatchdogSnapshot`, genera `WatchdogAlert` su anomalie e notifica i canali configurati.
- **Task**:
  - [x] `DONE` **T-061**: Implementare `watchdog.py` + endpoint `/api/v1/monitoring/watchdog` e job schedulato giornaliero nel worker ARQ/APScheduler
  - [x] `DONE` **T-062**: Creare pagina UI **Monitoraggio** (`/monitoring`) con tab CWV, AI Visibility/GEO e Watchdog

#### F-028 — White-Label & Link Report Condivisibile
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Generare link pubblici protetti da token per i report settimanali e PDF brandizzati con nome, logo e colore primario.
- **Criteri di accettazione**:
  - I report condivisi sono accessibili senza login su `/share/report/[token]` e scaricabili in PDF brandizzato.
- **Task**:
  - [x] `DONE` **T-063**: Aggiungere impostazioni `branding` (`brand_name`, `brand_logo_url`, `brand_primary_color`) e aggiornare `render_report_pdf` con banner brandizzato
  - [x] `DONE` **T-064**: Implementare `POST /api/v1/gsc/reports/{id}/share` e gli endpoint pubblici `/api/v1/public/reports/{token}` (+ `/pdf`)
  - [x] `DONE` **T-065**: Creare pagina pubblica `/share/report/[token]` e pulsante Condividi Link in `/reports`
  - [x] `DONE` **T-066**: Scrivere test backend `test_monitoring_and_whitelabel.py`

---

### Fase 9 — Analytics Esterni & SERP Rank Tracker (v1.1)

#### F-029 — Integrazione Analytics (GA4 / Plausible / Umami)
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Sincronizzare sessioni, pageview e conversioni da GA4, Plausible o Umami incrociandoli con i dati organici GSC.
- **Criteri di accettazione**:
  - I connettori sincronizzano le metriche su `analytics_metrics` e forniscono una vista blended con GSC.
- **Task**:
  - [x] `DONE` **T-067**: Implementare `analytics_ext.py` (Plausible, Umami, GA4 + blended GSC) e endpoint `/api/v1/analytics/*`

#### F-030 — SERP Rank Tracker Dedicato
- **Stato**: `DONE`
- **Target**: `v1.1`
- **Obiettivo**: Monitorare periodicamente le posizioni esatte in SERP (desktop/mobile/local) per keyword prioritarie tramite SearXNG, Serper o Brave.
- **Criteri di accettazione**:
  - Ogni check registra `SerpRankSnapshot` con posizione, URL posizionato, delta rispetto al check precedente e schedulazione giornaliera.
- **Task**:
  - [x] `DONE` **T-068**: Implementare `rank_tracker.py` + endpoint `/api/v1/rank-tracker/*` e job schedulato giornaliero nel worker
  - [x] `DONE` **T-069**: Esporre i nuovi tool MCP (`get_crawl_diff`, `get_ai_visibility`, `get_watchdog_alerts`, `get_pagespeed_history`, `get_rank_tracker_summary`)
  - [x] `DONE` **T-070**: Creare pagina UI **Analytics & SERP** (`/analytics`) con vista blended GSC/Analytics e grafico storico SERP Rank Tracker
  - [x] `DONE` **T-071**: Aggiornare `AppShell` e `Settings` (sezione Branding/Monitoring)
  - [x] `DONE` **T-072**: Scrivere test backend `test_analytics_and_rank.py` e aggiornare i test MCP
  - [x] `DONE` **T-073**: Verificare suite completa (`ruff`, `pytest`, `npm run lint`, `npm run build`) e aggiornare `README.md`

---

### Fase 10 — AI Auto-Fix su GitHub (`v1.2`)

#### F-032 — AI Auto-Fix su GitHub (PR, Diff Preview & Merge 1-Click)
- **Stato**: `DONE`
- **Target**: `v1.2`
- **Obiettivo**: Dato un problema notificato da SEO Dashboard (Spider, Watchdog, AI Visibility, GSC, Keyword Gap) o un prompt manuale, analizzare via GitHub REST API i file sorgente del sito statico/Markdown (`HTML`, `Hugo`, `Astro`, `Jekyll`, `Eleventy`), generare la patch con AI, validarla e aprire una Pull Request verso `master` con preview dello unified diff, merge 1-click (o auto-merge per fix low-risk a CI verde) e rollback 1-click.
- **Criteri di accettazione**:
  - È possibile collegare uno o più repository GitHub per cliente/sito con PAT cifrato, branch di destinazione (default `master`) e regole di auto-merge.
  - Il worker genera la patch, valida sintassi YAML/JSON-LD e blocca file sensibili (`.github/workflows/*`, `.env*`), creando branch + commit atomico + Pull Request su GitHub.
  - La UI `/autofix` mostra lo unified diff colorato, lo stato CI e permette **Approva & Merge su master**, **Chiudi PR** e **Rollback (Revert)**.
  - I pulsanti contestuali **Fix con AI** sono presenti su Problemi/Keyword Gap Spider, Monitoraggio (AI Visibility/Watchdog) e GSC.
- **Task**:
  - [x] `DONE` **T-074**: Creare modelli `GitHubRepoConnection` e `AutoFixJob` + migrazione Alembic `0006_github_autofix`
  - [x] `DONE` **T-075**: Implementare client async `github_client.py` (Git Data API, PR, check CI, merge, close, revert)
  - [x] `DONE` **T-076**: Implementare resolver `resolver.py` URL → file sorgente per siti statici e Markdown
  - [x] `DONE` **T-077**: Implementare generatore patch LLM `generator.py` con validatori YAML/JSON-LD, guard-rail e unified diff
  - [x] `DONE` **T-078**: Implementare orchestrazione `service.py`, API `/api/v1/autofix/*` (con RBAC) e job ARQ + polling auto-merge in `worker/settings.py`
  - [x] `DONE` **T-079**: Aggiungere tool MCP (`list_autofix_jobs`, `get_autofix_job_diff`) e scrivere test backend `test_autofix.py`
  - [x] `DONE` **T-080**: Creare pagina UI `/autofix` (configurazione repo, coda fix, diff viewer, merge 1-click, rollback) e pulsanti contestuali **Fix con AI** in Spider, Monitoring e GSC
  - [x] `DONE` **T-081**: Verificare suite completa (`ruff`, `pytest`, `npm run lint`, `npm run build`, `docker compose config`) e aggiornare `README.md`

---

### Fase 11 — Dark Mode & Integrazione Umami (`v1.3`)

#### F-033 — Tema Chiaro / Scuro con Preferenza di Sistema
- **Stato**: `DONE`
- **Target**: `v1.3`
- **Obiettivo**: Supportare tema chiaro e scuro su tutta la dashboard seguendo il tema di sistema di default, con toggle rapido nella sidebar e selettore Sistema / Chiaro / Scuro in Impostazioni (senza flash FOUC e con adattamento dei grafici Recharts).
- **Criteri di accettazione**:
  - `<meta name="color-scheme" content="light dark">` e CSS custom properties + `light-dark()` applicati a tutte le superfici, badge e controlli della dashboard.
  - Il toggle rapido nella sidebar alterna il tema e rimuove l'override quando torna a coincidere con la preferenza OS.
  - La pagina Impostazioni espone il selettore esplicito Sistema / Chiaro / Scuro persistito in `localStorage`.
- **Task**:
  - [x] `DONE` **T-082**: Configurare `<meta name="color-scheme">`, script anti-FOUC in `layout.tsx`, `ThemeContext.tsx` e token light/dark in `globals.css`
  - [x] `DONE` **T-083**: Aggiungere toggle rapido in `AppShell.tsx` e selettore a 3 stati Sistema/Chiaro/Scuro in `settings/page.tsx`
  - [x] `DONE` **T-084**: Adattare grafici Recharts, Diff Viewer e report pubblici condivisi (`/share/report/[token]`) al sistema di temi

#### F-034 — Integrazione Umami Self-Hosted & Cloud Completa
- **Stato**: `DONE`
- **Target**: `v1.3`
- **Obiettivo**: Supportare completamente `umami-software/umami` sia self-hosted (URL + username + password con login/refresh JWT automatico) sia Cloud (API Key), con autodiscovery siti (`/api/websites`), metriche real-time, trend pageviews/sessioni, breakdown (pagine, referrer, paesi, dispositivi, browser) e vista blended GSC.
- **Criteri di accettazione**:
  - L'utente può fare autodiscovery dei siti Umami configurati e collegarli con 1 click per cliente.
  - L'autenticazione self-hosted esegue login `POST /api/auth/login` e rinnova automaticamente il token JWT in caso di 401.
  - La UI `/analytics` espone una tab dedicata **Umami Analytics** con visitatori attivi live, KPI con delta, grafico trend e top breakdown.
- **Task**:
  - [x] `DONE` **T-085**: Implementare modulo `umami.py` (auth JWT self-hosted + API key Cloud, autodiscovery `/websites`, dashboard live/stats/pageviews/metrics) e aggiornare `analytics_ext.py`
  - [x] `DONE` **T-086**: Aggiungere endpoint `POST /api/v1/analytics/umami/discover` e `GET /api/v1/analytics/umami/dashboard` in `monitoring.py`
  - [x] `DONE` **T-087**: Aggiornare `frontend/src/lib/api.ts` e aggiungere la tab **Umami Analytics** completa in `/analytics`
  - [x] `DONE` **T-088**: Scrivere suite di test `test_umami.py` con mock completo Umami v2 self-hosted & Cloud
  - [x] `DONE` **T-089**: Verificare `ruff`, `pytest`, `npm run lint`, `npm run build` e aggiornare `README.md`

---

## 5. Backlog — Nuove Feature Future (`v1.3+`)

Questa sezione raccoglie eventuali nuove proposte successive alla `v1.3`. Prima di implementare qualsiasi voce, completarne criteri di accettazione e task `T-XXX` seguendo la Sezione 3.

*(Nessuna feature in coda al momento)*

---

## 6. Feature Ispirate al Mercato (Completate o Promosse)

Tutte le funzionalità proposte (`F-024`, `F-025`, `F-026`, `F-027`, `F-028`, `F-029`, `F-030`) sono state promosse nelle **Fasi 6–9**.

