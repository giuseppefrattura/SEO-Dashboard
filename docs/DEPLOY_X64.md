# Deploy Automatico su `x64.giuseppefrattura.it` (Docker + GitHub Actions + Cloudflare Tunnel)

Questa guida descrive la configurazione una-tantum per aggiornare automaticamente **SEO Dashboard** sul tuo server `x64.giuseppefrattura.it` ad ogni push su **`main`** o **`master`** tramite GitHub Actions ([docker-publish.yml](../.github/workflows/docker-publish.yml)) e [docker-compose.prod.yml](../docker-compose.prod.yml).

> **Nota sui branch**: il branch attuale del repository è `main`, ma il workflow è configurato per partire ad ogni push sia su **`main`** sia su **`master`** (oltre che manualmente con `workflow_dispatch`).

---

## 1. Architettura per Cloudflare Tunnel & Porte Dirette

Il frontend Next.js include un reverse-proxy interno (`/api/[...path]`) verso `INTERNAL_API_URL=http://api:8000` (rete interna Docker). In questo modo:

- **Opzione più semplice (1 solo tunnel / porta `:3000`)**: punti un hostname del tuo **Cloudflare Tunnel** (es. `https://seo.giuseppefrattura.it`) a `http://localhost:3000`. Sia la UI sia tutte le chiamate `/api/*` (incluse SSE e export) funzionano automaticamente in same-origin senza problemi di CORS o URL hardcoded.
- **Porte dirette**: `3000` (`web`) e `8000` (`api` — utile anche per Swagger `/api/docs` o endpoint MCP `/api/v1/mcp` se esposti su un secondo hostname tunnel).

---

## 2. Preparazione sul Server (`x64.giuseppefrattura.it`)

Accedi al server via SSH ed esegui:

```bash
# 1. Crea la cartella di deploy
sudo mkdir -p /opt/seo-dashboard
sudo chown -R "$USER":"$USER" /opt/seo-dashboard
cd /opt/seo-dashboard

# 2. Scarica .env.example (o copialo dal repo) e crea .env
curl -fsSL https://raw.githubusercontent.com/giuseppefrattura/SEO-Dashboard/main/.env.example -o .env
nano .env
```

Imposta almeno questi valori in `/opt/seo-dashboard/.env`:

```env
ADMIN_USERNAME=giuseppe
ADMIN_PASSWORD=ScegliUnaPasswordMoltoSicura
JWT_SECRET_KEY=<genera con: openssl rand -hex 32>
# Se usi same-origin proxy (1 tunnel su :3000), lascia vuoto NEXT_PUBLIC_API_URL:
NEXT_PUBLIC_API_URL=
# Imposta il tuo URL pubblico del Cloudflare Tunnel:
CORS_ORIGINS=https://seo.giuseppefrattura.it,http://localhost:3000
```

### Chiave SSH dedicata per GitHub Actions

Sul server (o sul tuo Mac copiando poi la chiave pubblica su `x64.giuseppefrattura.it`):

```bash
ssh-keygen -t ed25519 -C "github-actions-deploy-seo-dashboard" -f ~/.ssh/seo_deploy -N ""
cat ~/.ssh/seo_deploy.pub >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys
# Mostra la chiave privata da incollare su GitHub Secrets:
cat ~/.ssh/seo_deploy
```

---

## 3. Configurazione GitHub Secrets & Variables

Nel repository GitHub vai su **Settings → Secrets and variables → Actions**:

### Repository Secrets (obbligatori)
| Nome | Valore |
| :--- | :--- |
| `SSH_USER` | L'utente SSH su `x64.giuseppefrattura.it` (es. `giuseppe`) con permessi `docker` |
| `SSH_PRIVATE_KEY` | Contenuto completo della chiave privata (`~/.ssh/seo_deploy`, incluse righe BEGIN/END) |

### Repository Secrets / Variables (opzionali)
| Tipo | Nome | Default | Descrizione |
| :--- | :--- | :--- | :--- |
| Secret | `SSH_HOST` | `x64.giuseppefrattura.it` | Hostname o IP pubblico/Tailscale raggiungibile dai runner GitHub |
| Secret | `SSH_PORT` | `22` | Porta SSH se diversa da `22` |
| Variable | `DEPLOY_PATH` | `/opt/seo-dashboard` | Cartella di deploy sul server |
| Variable | `NEXT_PUBLIC_API_URL` | `""` (proxy `/api/*`) | Impostala solo se vuoi puntare direttamente a una URL backend separata (es. `https://api-seo.giuseppefrattura.it`) |

> **Importante per Runner GitHub**: la porta SSH impostata (`SSH_PORT`, default `22`) di `x64.giuseppefrattura.it` deve essere raggiungibile dai runner `ubuntu-latest` di GitHub (port forwarding/firewall o proxy SSH).

---

## 4. Verifica Primo Deploy

1. Esegui un push su `main` (o `master`), oppure avvia manualmente **Actions → Build & Deploy SEO Dashboard (x64) → Run workflow**.
2. La Action eseguirà:
   - **Job 1 (`build-and-push`)**: build multi-stadio `linux/amd64` di `api` e `web` con push su `ghcr.io/giuseppefrattura/seo-dashboard-{api,web}:latest`.
   - **Job 2 (`deploy`)**: copia `docker-compose.prod.yml` su `/opt/seo-dashboard`, effettua `docker compose -f docker-compose.prod.yml pull` e `up -d --remove-orphans`, poi verifica `/api/health`.
