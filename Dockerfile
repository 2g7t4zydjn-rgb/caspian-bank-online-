# ---- stage 1: build the React UI ----
FROM node:20-alpine AS ui
WORKDIR /ui
COPY frontend-react/package*.json ./
RUN npm install --no-audit --no-fund
COPY frontend-react/ ./
RUN npm run build

# ---- stage 2: FastAPI app (serves the API and the built UI) ----
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 APP_ENV=production DB_PATH=/data/app.db
WORKDIR /srv
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
COPY --from=ui /ui/dist frontend-react/dist
RUN useradd -m app && mkdir /data && chown app /data
USER app
WORKDIR /srv/backend
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips=*"]
