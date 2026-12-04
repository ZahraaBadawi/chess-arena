# Chess Arena — production image (Gunicorn + Flask-SocketIO threading mode)
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production \
    CHESS_ARENA_DATA_DIR=/data

# Stockfish from Debian (GPLv3, source available from the Debian archive / official repository)
RUN apt-get update && apt-get install -y --no-install-recommends stockfish curl \
    && rm -rf /var/lib/apt/lists/*
ENV STOCKFISH_PATH=/usr/games/stockfish

WORKDIR /app
COPY requirements.txt requirements-prod.txt ./
RUN pip install --no-cache-dir -r requirements-prod.txt

COPY . .
RUN python scripts/fetch_vendor.py || echo "socket.io client not downloaded" \
    && useradd --create-home --uid 1000 chess && mkdir -p /data && chown -R chess:chess /data /app
USER chess

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD curl -fsS http://127.0.0.1:8000/health || exit 1
CMD ["sh", "-c", "flask --app wsgi.py init-db && exec gunicorn -c deployment/gunicorn.conf.py wsgi:app"]
