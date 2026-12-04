"""
Static project checks that need only the standard library + Jinja2 (+ Node.js for the JS engine):
 - every template compiles
 - every translation key exists in Arabic AND English
 - the JavaScript rules engine passes perft & rule tests
 - every Python file compiles
"""
import importlib.util
import json
import py_compile
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(script: str):
    spec = importlib.util.spec_from_file_location(script, ROOT / "scripts" / f"{script}.py")
    module = importlib.util.module_from_spec(spec)
    return spec, module


def test_templates_compile():
    result = subprocess.run(["python3" if shutil.which("python3") else "python", str(ROOT / "scripts" / "check_templates.py")],
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr


def test_translations_complete():
    spec, module = _load("check_translations")
    spec.loader.exec_module(module)
    keys = module.used_keys()
    for lang in ("ar", "en"):
        catalog = json.loads((ROOT / "app" / "translations" / lang / "messages.json").read_text(encoding="utf-8"))
        missing = sorted(k for k in keys if k not in catalog)
        assert not missing, f"{lang}: {missing}"


def test_translation_catalogs_have_same_keys():
    ar = json.loads((ROOT / "app/translations/ar/messages.json").read_text(encoding="utf-8"))
    en = json.loads((ROOT / "app/translations/en/messages.json").read_text(encoding="utf-8"))
    assert set(ar) == set(en)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
def test_javascript_chess_engine():
    result = subprocess.run(["node", str(ROOT / "tests" / "js" / "chess-core.test.js")], capture_output=True, text=True,
                            timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr


def test_all_python_files_compile():
    for path in ROOT.rglob("*.py"):
        if any(part in {".venv", "venv", "build", "dist", "node_modules"} for part in path.parts):
            continue
        py_compile.compile(str(path), doraise=True)


def test_piece_assets_exist():
    for piece_set in ("classic", "modern"):
        for color in "wb":
            for piece in "KQRBNP":
                assert (ROOT / "app/static/pieces" / piece_set / f"{color}{piece}.svg").exists()


def test_no_cdn_in_templates():
    """Offline mode must not depend on CDNs."""
    for path in (ROOT / "app" / "templates").rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        assert "cdn." not in text and "googleapis" not in text, path
