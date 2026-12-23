# Deploying Claro

Claro ships as one Docker container: FastAPI serves the API and the built React app on port 7860. The steps below put it on a free Hugging Face Space, let invited people sign in with their own Gmail, and redeploy on every push to `main`.

Anyone can click **Try the demo** (a sample mailbox, no account). **Sign in with Google** is invite-only: while the Google app is in *Testing* mode, only the Gmail addresses you add as test users (up to 100) can sign in.

## 1. Google sign-in (Google Cloud console)

1. Go to console.cloud.google.com and create a project (e.g. `claro`).
2. **APIs & Services → Library →** search **Gmail API → Enable**.
3. **Google Auth Platform → Get started**:
   - App name `Claro`, your email as support and contact email.
   - Audience: **External**.
4. **Data Access → Add or remove scopes**, add:
   - `https://www.googleapis.com/auth/gmail.readonly`
   - `https://www.googleapis.com/auth/gmail.modify`
5. **Audience → Test users → Add users**: add each Gmail address you invite (your own first). Leave the app in **Testing**.
6. **Clients → Create client** → type **Web application**. Under **Authorized redirect URIs** add both:
   - `https://<your-hf-username>-claro.hf.space/auth/callback`
   - `http://localhost:8001/auth/callback` (for running on your laptop)

   Copy the **Client ID** and **Client secret**.

## 2. A database that survives restarts

A Space's own disk is wiped when it restarts, which would sign everyone out. Create a free Postgres database (for example on Neon or Supabase) and copy its connection string (`postgresql://...`). Claro creates its tables on first start.

## 3. Create the Space

1. On huggingface.co, click **New Space**. Name it `claro`, choose **Docker → Blank**, hardware **CPU basic (free)**, visibility **Public**.
2. **Settings → Variables and secrets**:

| Name | Kind | Value |
|---|---|---|
| `GROQ_API_KEY` | Secret | your Groq key (starts with `gsk_`) |
| `GOOGLE_CLIENT_ID` | Secret | from step 1 |
| `GOOGLE_CLIENT_SECRET` | Secret | from step 1 |
| `SECRET_KEY` | Secret | a long random string, e.g. the output of `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | Secret | from step 2 |
| `REDIRECT_URI` | Variable | `https://<your-hf-username>-claro.hf.space/auth/callback` |

`SECRET_KEY` signs the login cookie and encrypts stored Google tokens. Keep it the same forever: if it changes, everyone has to sign in again.

## 4. Let GitHub push to the Space

1. On Hugging Face: **Settings → Access Tokens → Create new token**, role **Write**. Copy it.
2. On GitHub, in this repo: **Settings → Secrets and variables → Actions**
   - **Secrets** tab → New repository secret: `HF_TOKEN` = the token.
   - **Variables** tab → New repository variable: `HF_SPACE` = `<your-hf-username>/claro`.

## 5. Deploy

Push to `main`, or open **Actions → Deploy to Hugging Face Space → Run workflow**. The first build takes several minutes. Then share this link (not the huggingface.co/spaces page):

```
https://<your-hf-username>-claro.hf.space
```

Google sign-in doesn't work inside the huggingface.co page, because that page shows the app in a frame. Always use the direct `hf.space` link.

## Good to know

- **"Google hasn't verified this app."** Invited users see this warning first. They click **Continue**. Removing it needs Google's app verification, and for Gmail scopes also a yearly security assessment.
- **Weekly re-login.** In Testing mode, Google ends a test user's access 7 days after they sign in. Claro then shows "Your Google sign-in expired" and they sign in again.
- **Someone not on the list** gets "Google didn't let you in" with an offer to try the demo.
- **Groq sees email text** (with codes, passwords, card and account numbers removed first). In the Groq console, turn on **Zero Data Retention** under Data Controls so Groq doesn't keep it.
- **Is the AI working?** Open `https://<your-hf-username>-claro.hf.space/health/ai`. `"ok": true` means the key and model work; otherwise `error` says what's wrong. The Ask Inbox page shows the same message.
- **Free Spaces sleep** when nobody has visited for a while. The first visit after that takes about a minute.
- **Your Groq key is used by every visitor.** On Groq's free plan that means a shared limit (for `openai/gpt-oss-20b`, about 100 requests a day; see console.groq.com/docs/rate-limits). When it runs out, labels and drafts pause until it resets, and nothing is charged. Claro also limits each account to 60 AI calls per 10 minutes and 6 mailbox syncs per hour.
- **Memory:** the embedding model plus the reranker need roughly 1 GB of RAM. On a smaller host, set `RERANKER_MODEL=none`.

## Run it on your laptop

In `backend/app/.env` (copy `backend/.env.example`):

```
GROQ_API_KEY=gsk_...
GOOGLE_CLIENT_ID=...apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=...
REDIRECT_URI=http://localhost:8001/auth/callback
FRONTEND_URL=http://localhost:5174
```

Instead of the two `GOOGLE_` lines, you can put the client's downloaded JSON at `backend/credentials.json`. Then start the backend on port 8001 and the frontend on port 5174 (see the README), and open `http://localhost:5174`.

Or run the same container:

```bash
docker build -t claro .
docker run -p 7860:7860 --env-file backend/app/.env -e REDIRECT_URI=http://localhost:7860/auth/callback -e FRONTEND_URL= claro
# open http://localhost:7860  (add http://localhost:7860/auth/callback to the Google client's redirect URIs)
```
