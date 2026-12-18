FROM node:22-alpine AS web-builder
ARG VITE_BASE_PATH=/
ENV VITE_BASE_PATH=${VITE_BASE_PATH}
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim AS runtime
ARG INSTALL_TORCH_CPU=false
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY services/router/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && \
    if [ "$INSTALL_TORCH_CPU" = "true" ]; then \
      pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch; \
    fi

COPY services/router/main.py ./main.py
COPY services/router/marketplace.py ./marketplace.py
COPY services/router/seed_100.py ./seed_100.py
COPY services/router/semantic_matcher.py ./semantic_matcher.py
COPY services/router/check_ui.html ./check_ui.html
COPY services/router/domain ./domain
COPY services/router/data/uploads ./data/uploads
COPY final-arch/models/bge_m3_contrastive_adapter_rtx4050.pt ./final-arch/models/bge_m3_contrastive_adapter_rtx4050.pt
COPY --from=web-builder /web/dist /app/web/dist

EXPOSE 8010
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]
