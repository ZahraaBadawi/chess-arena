"""
Production entry point for Gunicorn (Flask-SocketIO, threading mode + simple-websocket):

    gunicorn -w 1 --threads 100 --bind 127.0.0.1:8000 wsgi:app

One worker process keeps real-time state consistent. To scale to several workers/servers
set SOCKETIO_MESSAGE_QUEUE=redis://… and use sticky sessions in Nginx (see docs/DEPLOYMENT_GUIDE_AR.md).
"""
import os

from app import create_app

app = create_app(os.environ.get("APP_ENV", "production"))
