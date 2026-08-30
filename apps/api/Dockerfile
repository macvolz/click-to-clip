# Click to Clip — API service
# Mirrors the repo layout so config path defaults work:
#   /srv/c2c/apps/api/...  /srv/c2c/assets/fonts/...
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# unzip is needed by scripts/fetch-models.sh
RUN apt-get update \
    && apt-get install -y --no-install-recommends unzip \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /srv/c2c

COPY apps/api/requirements.txt apps/api/requirements.txt
RUN pip install --no-cache-dir -r apps/api/requirements.txt

COPY apps/api/app apps/api/app
COPY apps/api/pyproject.toml apps/api/pyproject.toml
COPY scripts/fetch-models.sh scripts/fetch-models.sh
RUN chmod +x scripts/fetch-models.sh

# Caption fonts (Inter, Noto Sans Devanagari)
COPY assets/fonts assets/fonts

# Runtime data: database, uploads, artifacts, models
ENV C2C_DATA_DIR=/data \
    C2C_MODELS_DIR=/data/models \
    C2C_VOSK_MODEL_PATH=/data/models/vosk-model-small-en-us-0.15 \
    C2C_HOST=0.0.0.0 \
    C2C_PORT=8000
VOLUME ["/data"]
EXPOSE 8000

# Fetch the ASR model at image build time (delete this line + RUN to make
# the image model-agnostic and mount your own model into /data/models).
ARG FETCH_MODEL=1
RUN if [ "$FETCH_MODEL" = "1" ]; then bash scripts/fetch-models.sh; fi

CMD ["python", "-m", "uvicorn", "app.main:app", "--app-dir", "apps/api", "--host", "0.0.0.0", "--port", "8000"]
