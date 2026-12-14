# CiaNet Self 𝒗₁.₁ — Docker image (selfbot + web panel / Mini App)
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    SELFBOT_DATA_DIR=/data \
    PORT=8000

# ffmpeg: needed for .تبدیل به دایره (round video note)
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg curl \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN chmod +x entrypoint.sh \
 && mkdir -p /data/sessions /data/downloads /data/tracker_media

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD curl -fsS "http://127.0.0.1:${PORT}/miniapp/" >/dev/null || exit 1

ENTRYPOINT ["./entrypoint.sh"]
