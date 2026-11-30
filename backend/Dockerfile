# CareCircle backend (FastAPI + LangGraph agents)
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY demo_documents ./demo_documents

# non-root user
RUN useradd -m appuser && mkdir -p /app/storage && chown -R appuser /app
USER appuser

# Secrets (AI_API_KEY, AI_BASE_URL, DATABASE_URL, JWT_SECRET, CRON_SECRET) come from the host's environment settings.
# Hosts set PORT; health check path for the host: /api/health
ENV PORT=8000
EXPOSE 8000
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'"]
