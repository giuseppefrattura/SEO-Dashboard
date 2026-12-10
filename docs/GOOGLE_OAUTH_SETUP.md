# Guida alla Configurazione di Google Search Console (OAuth 2.0)

Per collegare le proprietà **Google Search Console** dei clienti all'interno di SEO Dashboard, è necessario creare credenziali OAuth 2.0 su Google Cloud Console.

## 1. Crea o seleziona un progetto su Google Cloud
1. Accedi a [Google Cloud Console](https://console.cloud.google.com/).
2. Crea un nuovo progetto (es. `SEO Dashboard Homelab`) oppure selezionane uno esistente.
3. Vai su **API e servizi → Libreria**, cerca **Google Search Console API** e clicca su **Abilita**.

## 2. Configura la schermata di consenso OAuth
1. Vai su **API e servizi → Schermata consenso OAuth**.
2. Scegli **Esterno** (oppure **Interno** se usi Google Workspace).
3. Compila nome app (es. `SEO Dashboard`) e email di supporto.
4. Nella sezione **Ambiti (Scopes)** aggiungi:
   - `https://www.googleapis.com/auth/webmasters.readonly`
5. Se l'app è in stato **Testing**, aggiungi nella lista **Utenti di test** gli account Google che possiedono le proprietà Search Console.

## 3. Crea le credenziali Client OAuth
1. Vai su **API e servizi → Credenziali → Crea credenziali → ID client OAuth**.
2. Tipo applicazione: **Applicazione web**.
3. Aggiungi tra gli **URI di reindirizzamento autorizzati** l'URL configurato nelle Impostazioni dell'app, ad esempio:
   - In locale: `http://localhost:8000/api/v1/gsc/oauth/callback`
   - In homelab: `https://seo.tuodominio.it/api/v1/gsc/oauth/callback`
4. Copia **Client ID** e **Client Secret**.

## 4. Inserisci le credenziali in SEO Dashboard
1. Apri SEO Dashboard → **Impostazioni → Google Search Console (OAuth 2.0)**.
2. Inserisci `Google OAuth Client ID`, `Google OAuth Client Secret` e `Google OAuth Redirect URI`.
3. Salva le impostazioni (il `Client Secret` verrà cifrato su PostgreSQL con Fernet).

## 5. Collega un cliente
1. Vai su **Search Console**, seleziona il cliente attivo e clicca su **Autorizza con Google**.
2. Completa il consenso nell'account Google.
3. Copia il parametro `code=` dalla URL di callback e incollalo nel campo **Completa Collegamento**.
4. Seleziona la proprietà (`sc-domain:...` o URL-prefix) e avvia la prima sincronizzazione.
