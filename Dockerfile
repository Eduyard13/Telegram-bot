FROM node:24-bookworm-slim AS frontend
WORKDIR /build
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 DATABASE_PATH=/data/salon.sqlite3
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && pip check \
    && groupadd --system lumiere && useradd --system --gid lumiere lumiere \
    && mkdir /data && chown lumiere:lumiere /data
COPY --chown=lumiere:lumiere backend/ backend/
COPY --chown=lumiere:lumiere bot.py catalog.py database.py ./
COPY --from=frontend --chown=lumiere:lumiere /build/dist/ frontend/dist/
VOLUME ["/data"]
USER lumiere
EXPOSE 3000
HEALTHCHECK --interval=20s --timeout=4s --start-period=10s \
  CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:3000/api/health', timeout=3).close()"]
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "3000"]
