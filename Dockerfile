# Claro: one container that serves the React app and the FastAPI backend.
# Works on Hugging Face Spaces (port 7860) and any Docker host.

# ---- 1. Build the React frontend ----
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- 2. Python backend that also serves frontend/dist ----
FROM python:3.12-slim

# Hugging Face Spaces runs containers as user 1000
RUN useradd -m -u 1000 user
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    FRONTEND_URL=""

WORKDIR /home/user/app
COPY --chown=user backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir --user -r backend/requirements.txt

COPY --chown=user backend/ backend/
COPY --chown=user --from=web /web/dist frontend/dist

# Download the embedding and reranker models now, so the first question
# after a restart doesn't wait for a download.
WORKDIR /home/user/app/backend
RUN python -m app.rag.embeddings

EXPOSE 7860
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-7860}"]
