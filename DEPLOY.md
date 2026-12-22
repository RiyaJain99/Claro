# Deploying Claro

Claro ships as one Docker container: FastAPI serves the API and the built React app on port 7860. The steps below put it on a free Hugging Face Space and redeploy it on every push to `main`.

The public demo runs in **demo mode** (there is no `credentials.json` in the image), so visitors see the sample mailbox and nobody's real Gmail is connected.

## 1. Create the Space

1. On huggingface.co, click **New Space**.
2. Name it `claro`, choose **Docker** → **Blank**, hardware **CPU basic (free)**, visibility **Public**.
3. In the Space, open **Settings → Variables and secrets → New secret**: name `GROQ_API_KEY`, value = your Groq key.

## 2. Let GitHub push to the Space

1. On Hugging Face: **Settings → Access Tokens → Create new token**, role **Write**. Copy it.
2. On GitHub, in this repo: **Settings → Secrets and variables → Actions**
   - **Secrets** tab → New repository secret: `HF_TOKEN` = the token.
   - **Variables** tab → New repository variable: `HF_SPACE` = `<your-hf-username>/claro`.

## 3. Deploy

Push to `main`, or open **Actions → Deploy to Hugging Face Space → Run workflow**. The first build takes several minutes (it installs packages and downloads the embedding models). The app is then live at:

```
https://<your-hf-username>-claro.hf.space
```

Open it and click **Connect Gmail**. That starts the demo session, which loads and indexes the sample mailbox, sent mail and PDFs on its own.

## Good to know

- **Storage resets** when the Space restarts. The demo mailbox reloads and is indexed again on the next visit.
- **Free Spaces sleep** when nobody has visited for a while. The first visit after that takes about a minute to wake up.
- **Your Groq key is used by every visitor.** Groq's free tier has rate limits, not charges, unless you add billing.
- **Memory:** the embedding model plus the reranker need roughly 1 GB of RAM. On a smaller host, set `RERANKER_MODEL=none`.

## Run the same container on your machine

```bash
docker build -t claro .
docker run -p 7860:7860 -e GROQ_API_KEY=your_key claro
# open http://localhost:7860
```
