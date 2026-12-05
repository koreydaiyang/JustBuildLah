FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# .dockerignore is an allowlist: only app/, static/ and requirements.txt are in the context.
COPY . .

RUN useradd --system --no-create-home homesteps
USER homesteps

EXPOSE 8080

# Shell form so ${PORT} expands; exec so uvicorn is PID 1 and gets SIGTERM.
# One worker, no reload. Proxy headers let the app see HTTPS behind Cloud Run.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
