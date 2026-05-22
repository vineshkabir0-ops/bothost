# Dockerfile
# Production image for the Telegram VPS Manager Bot.
FROM python:3.12-slim

LABEL maintainer="tgvpsbot"

# ── System deps ───────────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    docker.io \
    && rm -rf /var/lib/apt/lists/*

# ── Non-root user ─────────────────────────────────────────────────────────────
RUN groupadd -r botuser && useradd -r -g botuser -G docker botuser

WORKDIR /app

# ── Python deps ───────────────────────────────────────────────────────────────
COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# ── Application code ──────────────────────────────────────────────────────────
COPY . .

# Create directories
RUN mkdir -p /app/data /app/logs && \
    chown -R botuser:botuser /app

USER botuser

CMD ["python", "bot.py"]
