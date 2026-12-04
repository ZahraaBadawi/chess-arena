"""Render real Jinja templates with fake Flask globals (front-end harness, not part of the project)."""
import json, os, sys, types
from jinja2 import Environment, FileSystemLoader
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "app")
lang = sys.argv[1] if len(sys.argv) > 1 else "ar"
cat = json.load(open(f"{ROOT}/translations/{lang}/messages.json", encoding="utf-8"))
def tr(key, **p):
    s = cat.get(key, key)
    try: return s.format(**p) if p else s
    except Exception: return s
def url_for(endpoint, **kw):
    if endpoint == "static": return "/static/" + kw["filename"]
    return "/" + endpoint.replace(".", "/")
from jinja2 import StrictUndefined
env = Environment(loader=FileSystemLoader(f"{ROOT}/templates"), undefined=StrictUndefined)
env.filters.update({"result_for": lambda *a: "", "notification_text": lambda *a: ""})
anon = types.SimpleNamespace(is_authenticated=False, is_moderator=False)
ui = {"theme": "luxury", "piece_set": "classic", "color_mode": "dark", "sound_enabled": False, "show_coordinates": True,
      "show_legal_moves": True, "auto_flip_local": False, "reduced_motion": True, "language": lang}
tcs = {"1+0": ("Bullet", 60, 0), "5+0": ("Blitz", 300, 0), "5+3": ("Blitz", 300, 3), "10+0": ("Rapid", 600, 0), "unlimited": ("Unlimited", None, 0)}
ctx = dict(_=tr, t=tr, current_lang=lang, text_dir="rtl" if lang == "ar" else "ltr", i18n_catalog=cat,
           socketio_client_available=False, ui=ui, unread_notifications=0, app_version="1.0.0", desktop_mode=False,
           url_for=url_for, csrf_token=lambda: "x", current_user=anon, get_flashed_messages=lambda **k: [],
           request=types.SimpleNamespace(endpoint="play.local"), config={"DESKTOP_DOWNLOAD_URL": ""},
           time_controls=tcs, levels=["beginner", "easy", "intermediate", "advanced", "expert"],
           engines={"stockfish": False, "minimax": True}, stats={"players": 3, "online": 1, "games": 7}, is_logged_in=False)
pages = {"local": "games/local.html", "offline": "main/offline.html", "computer": "games/computer.html",
         "settings": "main/settings.html", "landing": "main/landing.html", "rules": "main/rules.html", "analysis": "dashboard/analysis.html"}
os.makedirs("site", exist_ok=True)
if not os.path.exists("site/static"): os.symlink(f"{ROOT}/static", "site/static")
for name, tpl in pages.items():
    extra = {"game": None} if name == "analysis" else {}
    html = env.get_template(tpl).render(**ctx, **extra)
    os.makedirs(f"site/{name}-{lang}", exist_ok=True)
    open(f"site/{name}-{lang}/index.html", "w", encoding="utf-8").write(html)
print("rendered", list(pages))
