"""
Check that every translation key used in templates, Python and JavaScript exists in BOTH
app/translations/ar/messages.json and app/translations/en/messages.json.
Dynamic keys (e.g. 'level_' ~ lvl) are expanded from the known value lists below.

Run:  python scripts/check_translations.py      (exit code 1 if something is missing)
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "app"

DYNAMIC = {
    "level_": ["beginner", "easy", "intermediate", "advanced", "expert"],
    "mode_": ["online", "computer", "local"],
    "cat_": ["bullet", "blitz", "rapid", "classical"],
    "tc_": ["bullet", "blitz", "rapid", "classical", "unlimited"],
    "theme_": ["luxury", "wooden", "emerald", "neon"],
    "pieces_": ["classic", "modern"],
    "role_": ["player", "moderator", "admin"],
    "term_": ["checkmate", "stalemate", "insufficient_material", "seventyfive_moves", "fivefold_repetition",
              "fifty_moves", "threefold_repetition", "resignation", "timeout", "timeout_vs_insufficient",
              "agreement", "abandoned", "aborted", "unfinished"],
    "label_": ["best", "good", "inaccuracy", "mistake", "blunder"],
    "reason_": ["cheating", "abuse", "spam", "other"],
    "report_": ["open", "resolved", "dismissed"],
    "status_": ["active", "finished", "aborted", "waiting"],
    "piece_": ["K", "Q", "R", "B", "N", "P"],
    "rules_piece_": ["K", "Q", "R", "B", "N", "P"],
    "notif_": ["friend_request", "friend_accepted", "challenge_received", "achievement_unlocked"],
    "error_": ["403_title", "403_desc", "404_title", "404_desc", "500_title", "500_desc"],
}
RULE_KEYS = (["rules_" + k for k in ("castling", "en_passant", "promotion", "check")]
             + ["rules_" + k + "_title" for k in ("castling", "en_passant", "promotion", "check")]
             + ["rules_end_" + k for k in ("checkmate", "stalemate", "insufficient", "threefold", "fivefold", "fifty",
                                          "seventyfive", "agreement", "resign", "timeout")]
             + ["rules_end_" + k + "_title" for k in ("checkmate", "stalemate", "insufficient", "threefold", "fivefold",
                                                      "fifty", "seventyfive", "agreement", "resign", "timeout")])

PATTERNS = [
    re.compile(r"""_\(\s*['"]([a-z0-9_]+)['"]"""),             # Jinja _('key')
    re.compile(r"""translate\(\s*['"]([a-z0-9_]+)['"]"""),     # Python translate("key")
    re.compile(r"""\bt\(\s*['"]([a-z0-9_]+)['"]"""),           # JS t('key')
    re.compile(r"""(?:GameError|InvalidMoveError|AccountError|SocialError|error|emit_error)\(\s*['"]([a-z0-9_]+)['"]"""),
    re.compile(r"""raise_code\(['"]([a-z0-9_]+)['"]"""),
]


def used_keys() -> set[str]:
    keys: set[str] = set()
    for path in list(APP.rglob("*.html")) + list(APP.rglob("*.py")) + list((APP / "static" / "js").glob("*.js")):
        text = path.read_text(encoding="utf-8")
        for pat in PATTERNS:
            keys.update(pat.findall(text))
    for prefix, values in DYNAMIC.items():
        keys.update(prefix + v for v in values)
    keys.update(RULE_KEYS)
    # message keys of validation codes raised as strings
    keys.update({"saved", "invalid_url", "unauthorized", "forbidden", "not_found", "bad_request", "win", "loss"})
    return {k for k in keys if k not in {"key", "x"} and not k.endswith("_")}


def main() -> int:
    keys = used_keys()
    ok = True
    for lang in ("ar", "en"):
        catalog = json.loads((APP / "translations" / lang / "messages.json").read_text(encoding="utf-8"))
        missing = sorted(k for k in keys if k not in catalog)
        if missing:
            ok = False
            print(f"[{lang}] missing {len(missing)} keys:")
            for k in missing:
                print("   ", k)
        else:
            print(f"[{lang}] OK — {len(catalog)} entries, {len(keys)} keys used")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
