"""
Lightweight i18n: JSON translation files in app/translations/<lang>/messages.json.
اختيار اللغة: إعدادات المستخدم ← الجلسة ← الكوكي ← العربية (الافتراضية).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from flask import current_app, g, request, session

TRANSLATIONS_DIR = Path(__file__).resolve().parent.parent / "translations"
RTL_LANGUAGES = {"ar"}


@lru_cache(maxsize=8)
def load_catalog(lang: str) -> dict:
    path = TRANSLATIONS_DIR / lang / "messages.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def get_locale() -> str:
    if "lang" in g:
        return g.lang
    supported = current_app.config.get("LANGUAGES", ["ar", "en"])
    lang = None
    try:
        from flask_login import current_user
        if current_user and current_user.is_authenticated and current_user.settings:
            lang = current_user.settings.language
    except Exception:  # noqa: BLE001 - outside request / login not initialised
        lang = None
    lang = lang or session.get("lang") or request.cookies.get("lang") or current_app.config["DEFAULT_LANGUAGE"]
    if lang not in supported:
        lang = current_app.config["DEFAULT_LANGUAGE"]
    g.lang = lang
    return lang


def translate(key: str, lang: str | None = None, **params) -> str:
    lang = lang or get_locale()
    text = load_catalog(lang).get(key) or load_catalog("en").get(key) or key
    if params:
        try:
            text = text.format(**params)
        except (KeyError, IndexError, ValueError):
            pass
    return text


def text_direction(lang: str | None = None) -> str:
    return "rtl" if (lang or get_locale()) in RTL_LANGUAGES else "ltr"
