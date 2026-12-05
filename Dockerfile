FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

# .dockerignore is an allowlist: only app/, static/ and requirements.txt are in the context.
COPY . .

# Compile the app at build time. The service runs as a user that cannot write bytecode
# next to the sources, so without this every cold start would recompile every module.
RUN python -m compileall -q app

# Non-root. /app stays read-only to the service; only the local-storage folder is
# writable, for `docker run` on a laptop. Cloud Run keeps its data in the bucket.
RUN useradd --system --no-create-home homesteps \
    && mkdir /app/data \
    && chown homesteps /app/data
USER homesteps

EXPOSE 8080

# Shell form so ${PORT} expands; exec so uvicorn is PID 1 and gets SIGTERM.
# One worker, no reload. Proxy headers let the app see HTTPS behind Cloud Run.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
