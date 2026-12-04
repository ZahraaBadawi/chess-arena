# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the Chess Arena desktop app (Windows "one-folder" build).
# Build:  pyinstaller desktop/chess_arena.spec --noconfirm      (run from the project root)
import os
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # noqa: F821  (SPECPATH is provided by PyInstaller)

datas = [
    (str(ROOT / "app" / "templates"), "app/templates"),
    (str(ROOT / "app" / "static"), "app/static"),
    (str(ROOT / "app" / "translations"), "app/translations"),
    (str(ROOT / "migrations"), "migrations"),
    (str(ROOT / "desktop" / "assets"), "desktop/assets"),
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "THIRD_PARTY_LICENSES.md"), "."),
]
if (ROOT / "LICENSE-GPL-3.0.txt").exists():
    datas.append((str(ROOT / "LICENSE-GPL-3.0.txt"), "."))
# Optional: ship Stockfish (GPLv3 — keep its license file and a link to its source code next to it).
if (ROOT / "engines").is_dir():
    datas.append((str(ROOT / "engines"), "engines"))

hiddenimports = (
    collect_submodules("app")
    + collect_submodules("engineio.async_drivers")
    + ["simple_websocket", "engineio.async_drivers.threading", "flask_sqlalchemy", "sqlalchemy.dialects.sqlite",
       "chess.engine", "chess.pgn", "PIL.Image", "email_validator"]
)

a = Analysis(  # noqa: F821
    [str(ROOT / "desktop" / "desktop_launcher.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "gevent", "eventlet"],
    noarchive=False,
)
pyz = PYZ(a.pure)  # noqa: F821

exe = EXE(  # noqa: F821
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ChessArena",
    icon=str(ROOT / "desktop" / "assets" / "app_icon.ico"),
    console=False,
    debug=False,
    strip=False,
    upx=False,
)

coll = COLLECT(  # noqa: F821
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="ChessArena",
)
