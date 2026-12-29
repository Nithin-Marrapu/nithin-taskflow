# ---------------------------------------------------------------
# TaskFlow API image
# Small Python base image, dependencies installed first so Docker
# can reuse that layer when only the code changes (faster builds).
# ---------------------------------------------------------------
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 1. Install dependencies (cached unless requirements.txt changes)
COPY requirements.txt .
RUN pip install -r requirements.txt

# 2. Copy the application code and the database migrations
COPY app ./app
COPY alembic.ini .
COPY migrations ./migrations

# 3. Run as a normal user, not root (basic container security)
#    The uploads folder (attachments) must belong to that user so it can write files there.
RUN useradd --create-home appuser && mkdir -p /app/uploads && chown appuser /app/uploads
USER appuser

EXPOSE 8000

# Docker marks the container "unhealthy" if the API or database stops answering.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/health')" || exit 1

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
