"""
Gunicorn settings for Flask-SocketIO (threading async mode + simple-websocket).
ONE worker: real-time rooms and in-memory socket maps live in a single process.
Scale out only with SOCKETIO_MESSAGE_QUEUE (Redis) + sticky sessions — see docs/DEPLOYMENT_GUIDE_AR.md.
"""
import os

bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")
workers = 1
threads = int(os.environ.get("GUNICORN_THREADS", "100"))
worker_class = "gthread"
timeout = 120
graceful_timeout = 30
keepalive = 5
accesslog = "-"
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOGLEVEL", "info")
forwarded_allow_ips = "*"
