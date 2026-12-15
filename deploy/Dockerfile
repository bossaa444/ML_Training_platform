# syntax=docker/dockerfile:1

# ---- Stage 1: build the SvelteKit static app ----
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

# ---- Stage 2: Python runtime ----
FROM python:3.11-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MLTP_DATA_DIR=/data \
    MLTP_FRONTEND_DIR=/app/frontend/build \
    MLTP_CONFIG_DIR=/app/config \
    MLTP_PRETRAINED_DIR=/app/pretrained

# XGBoost and LightGBM need the OpenMP runtime, which the slim image leaves out.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/backend

# Image classification needs PyTorch. Set WITH_VISION=false to build a tabular-only image
# (much smaller). TORCH_INDEX picks the build: the CPU one by default, or a CUDA one such as
# https://download.pytorch.org/whl/cu126 (deploy/docker-compose.gpu.yml sets it for you).
ARG WITH_VISION=true
ARG TORCH_INDEX=https://download.pytorch.org/whl/cpu

# PyTorch goes in first, before any source is copied, so editing the code does not download
# these large wheels again.
RUN if [ "${WITH_VISION}" = "true" ]; then \
      pip install --no-cache-dir torch torchvision --index-url ${TORCH_INDEX}; \
    fi

COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN if [ "${WITH_VISION}" = "true" ]; then \
      pip install --no-cache-dir ".[vision]"; \
    else \
      pip install --no-cache-dir .; \
    fi

COPY --from=frontend /app/frontend/build /app/frontend/build
COPY config /app/config

RUN useradd --create-home --uid 1000 app && mkdir -p /data && chown app /data
USER app
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).status == 200 else 1)"

CMD ["uvicorn", "mltp.main:app", "--host", "0.0.0.0", "--port", "8000"]
