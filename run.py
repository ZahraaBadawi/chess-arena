"""
Development server:  python run.py
(Uses Flask-SocketIO's development server — NOT for public production; see docs/DEPLOYMENT_GUIDE_AR.md.)
"""
import os
import sys

try:
    import flask_socketio  # noqa: F401
    import flask_sqlalchemy  # noqa: F401
except ImportError:
    sys.exit(
        "\n[Chess Arena] Required packages are not installed for this Python:\n"
        f"  {sys.executable}\n\n"
        "Fix (inside the project folder):\n"
        "  python -m venv .venv\n"
        "  .venv\\Scripts\\Activate.ps1        (Linux/macOS: source .venv/bin/activate)\n"
        "  pip install -r requirements-dev.txt\n"
        "  python run.py\n\n"
        "In VS Code also choose the .venv interpreter: Ctrl+Shift+P -> Python: Select Interpreter.\n"
    )

from app import create_app
from app.extensions import socketio

app = create_app(os.environ.get("APP_ENV", "development"))

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5000"))
    print(f"\n  Chess Arena running on http://{host}:{port}\n")
    socketio.run(app, host=host, port=port, debug=app.config.get("DEBUG", False), use_reloader=False,
                 allow_unsafe_werkzeug=True)
