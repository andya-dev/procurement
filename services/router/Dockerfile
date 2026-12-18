FROM node:22-alpine AS web-builder
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.13-slim AS runtime
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY services/router/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY services/router/main.py ./main.py
COPY services/router/marketplace.py ./marketplace.py
COPY services/router/seed_100.py ./seed_100.py
COPY services/router/semantic_matcher.py ./semantic_matcher.py
COPY services/router/check_ui.html ./check_ui.html
COPY services/router/domain ./domain
COPY services/router/data/uploads ./data/uploads
COPY --from=web-builder /web/dist /app/web/dist

EXPOSE 8010
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8010"]
