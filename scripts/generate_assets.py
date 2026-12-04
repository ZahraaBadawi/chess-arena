"""
Generate ORIGINAL graphic & audio assets for Chess Arena (no third-party artwork):
  * app/static/pieces/<set>/<color><piece>.svg   — two piece sets: classic, modern
  * app/static/icons/*.png, favicon.ico, desktop/assets/app_icon.ico — app icons
  * app/static/sounds/*.wav                       — synthesized sound effects

كل الأصول مولّدة برمجياً هنا، لذلك لا توجد مشكلة حقوق ملكية، وتعمل دون إنترنت.
Run:  python scripts/generate_assets.py   (requires Pillow)
"""
from __future__ import annotations

import math
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "app" / "static"

# ----------------------------------------------------------------------------- pieces
CLASSIC = {
    "p": ['<circle cx="22.5" cy="12.5" r="5.5"/>',
          '<path d="M17.5 20.5h10l-1.5 2.5c3 2.5 5 7 5 13h-17c0-6 2-10.5 5-13z"/>',
          '<path d="M11 36h23v4H11z"/>'],
    "r": ['<path d="M9.5 36h26v4h-26z"/>',
          '<path d="M13 36l1.5-18h16L32 36z"/>',
          '<path d="M11.5 18v-8h4.5v3h4v-3h5v3h4v-3h4.5v8z"/>',
          '<path d="M15 22h15" fill="none"/>', '<path d="M14 32h17" fill="none"/>'],
    "n": ['<path d="M11 40h24v-4H11z"/>',
          '<path d="M14 36c0-5 3-8 6-11 2-2 2-4 1-5-2 2-5 3-8 3-2 0-3-2-2-4l5-7c2-3 5-5 9-5l2-3 2 4c4 2 7 7 7 14 0 6-1 10-2 14z"/>',
          '<circle cx="21" cy="12.5" r="1.3" class="eye"/>',
          '<path d="M29 9c2 3 3 7 3 11" fill="none"/>'],
    "b": ['<path d="M11 40h23v-4H11z"/>',
          '<path d="M15 36c0-5 2-8 4.5-10.5-4-3-5-8-2.5-12 1.5-2.5 3.5-4 5.5-5.5 2 1.5 4 3 5.5 5.5 2.5 4 1.5 9-2.5 12C28 28 30 31 30 36z"/>',
          '<circle cx="22.5" cy="5.5" r="2.5"/>',
          '<path d="M25 13l-4.5 5.5" fill="none"/>', '<path d="M17 30h11" fill="none"/>'],
    "q": ['<path d="M10 40h25v-4H10z"/>',
          '<path d="M12 36L8.5 15.5l6.5 8 3-11.5 4.5 10.5 4.5-10.5 3 11.5 6.5-8L33 36z"/>',
          '<circle cx="8.5" cy="13.5" r="2.4"/><circle cx="18" cy="10" r="2.4"/>',
          '<circle cx="27" cy="10" r="2.4"/><circle cx="36.5" cy="13.5" r="2.4"/>',
          '<path d="M13 31h19" fill="none"/>'],
    "k": ['<path d="M10 40h25v-4H10z"/>',
          '<path d="M12 36c-1-6-4.5-9-4.5-13 0-4.5 4.5-6.5 8.5-4.5 2.5 1.2 4.5 3.5 6.5 6.5 2-3 4-5.3 6.5-6.5 4-2 8.5 0 8.5 4.5 0 4-3.5 7-4.5 13z"/>',
          '<path d="M21 4h3v3.5h3.5v3H24V17h-3v-6.5h-3.5v-3H21z"/>',
          '<path d="M13 31h19" fill="none"/>'],
}

MODERN = {
    "p": ['<circle cx="22.5" cy="15" r="6.5"/>', '<path d="M13 38l4-15h11l4 15z"/>'],
    "r": ['<path d="M12 38V11h5.5v4.5h3V11h4v4.5h3V11H33v27z"/>', '<path d="M19 24h7v7h-7z" class="cut"/>'],
    "n": ['<path d="M13 38V24l9-15h5v6l7 7v5h-8l-3-2v13z"/>', '<circle cx="24.5" cy="15" r="1.6" class="cut"/>'],
    "b": ['<path d="M22.5 5L31.5 21 26 29h2.5v9h-12v-9H19l-5.5-8z"/>', '<path d="M22 14l3 4-3 4-3-4z" class="cut"/>'],
    "q": ['<path d="M11 38L9 13l7.5 10L22.5 8l6 15L36 13l-2 25z"/>', '<circle cx="22.5" cy="30" r="2.5" class="cut"/>'],
    "k": ['<path d="M13 38l-1.5-18h22L32 38z"/>', '<path d="M20.5 4h4v5h5v4h-5v5h-4v-5h-5V9h5z"/>'],
}

STYLES = {
    ("classic", "w"): ('<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#fffdf6"/>'
                       '<stop offset="1" stop-color="#e2d8c2"/></linearGradient></defs>',
                       'fill="url(#g)" stroke="#1c1a17" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"',
                       ".eye{fill:#1c1a17;stroke:none}"),
    ("classic", "b"): ('<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3b3a40"/>'
                       '<stop offset="1" stop-color="#121216"/></linearGradient></defs>',
                       'fill="url(#g)" stroke="#d4b26a" stroke-width="1.5" stroke-linejoin="round" stroke-linecap="round"',
                       ".eye{fill:#d4b26a;stroke:none}"),
    ("modern", "w"): ('<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#ffffff"/>'
                      '<stop offset="1" stop-color="#c9d3dc"/></linearGradient></defs>',
                      'fill="url(#g)" stroke="#27303a" stroke-width="1.2" stroke-linejoin="round"',
                      ".cut{fill:#27303a;stroke:none}"),
    ("modern", "b"): ('<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2f3b45"/>'
                      '<stop offset="1" stop-color="#0b1015"/></linearGradient></defs>',
                      'fill="url(#g)" stroke="#34d399" stroke-width="1.2" stroke-linejoin="round"',
                      ".cut{fill:#34d399;stroke:none}"),
}


def write_pieces() -> int:
    count = 0
    for set_name, shapes in (("classic", CLASSIC), ("modern", MODERN)):
        out = STATIC / "pieces" / set_name
        out.mkdir(parents=True, exist_ok=True)
        for color in ("w", "b"):
            defs, attrs, css = STYLES[(set_name, color)]
            for piece, parts in shapes.items():
                svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 45 45" width="45" height="45">'
                       f'<style>{css}</style>{defs}<g {attrs}>{"".join(parts)}</g></svg>\n')
                (out / f"{color}{piece.upper()}.svg").write_text(svg, encoding="utf-8")
                count += 1
    return count


# ----------------------------------------------------------------------------- icons
KNIGHT_POLY = [(14, 36), (14, 31), (20, 25), (21, 20), (13, 23), (11, 19), (16, 12), (25, 7), (27, 4), (29, 8),
               (33, 12), (36, 22), (34, 36)]


def draw_icon(size: int, maskable: bool = False):
    from PIL import Image, ImageDraw, ImageFilter
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    radius = 0 if maskable else size // 5
    # background gradient (black → dark emerald)
    bg = Image.new("RGBA", (size, size))
    for y in range(size):
        t = y / max(1, size - 1)
        bg.paste((int(12 + 8 * t), int(14 + 40 * t), int(16 + 28 * t), 255), (0, y, size, y + 1))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size - 1, size - 1), radius=radius, fill=255)
    img.paste(bg, (0, 0), mask)
    pad = 0.22 if maskable else 0.14
    scale = size * (1 - 2 * pad) / 45
    off = size * pad
    pts = [(off + x * scale, off + y * scale) for x, y in KNIGHT_POLY]
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(glow).polygon(pts, fill=(212, 178, 106, 140))
    glow = glow.filter(ImageFilter.GaussianBlur(size / 40))
    img.alpha_composite(glow)
    draw = ImageDraw.Draw(img)
    draw.polygon(pts, fill=(222, 190, 112, 255))
    base_y = off + 36 * scale
    draw.rounded_rectangle((off + 10 * scale, base_y, off + 38 * scale, off + 41 * scale), radius=max(1, int(scale)),
                           fill=(222, 190, 112, 255))
    eye = (off + 24 * scale, off + 12 * scale)
    r = max(1, scale * 1.4)
    draw.ellipse((eye[0] - r, eye[1] - r, eye[0] + r, eye[1] + r), fill=(18, 30, 26, 255))
    return img


def write_icons() -> list[str]:
    icons = STATIC / "icons"
    icons.mkdir(parents=True, exist_ok=True)
    written = []
    for size in (48, 96, 180, 192, 512):
        draw_icon(size).save(icons / f"icon-{size}.png")
        written.append(f"icon-{size}.png")
    draw_icon(512, maskable=True).save(icons / "icon-maskable-512.png")
    big = draw_icon(256)
    big.save(icons / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)])
    desktop = ROOT / "desktop" / "assets"
    desktop.mkdir(parents=True, exist_ok=True)
    big.save(desktop / "app_icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    big.save(ROOT / "app_icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    written += ["icon-maskable-512.png", "favicon.ico", "desktop/assets/app_icon.ico", "app_icon.ico"]
    return written


# ----------------------------------------------------------------------------- sounds
def _tone(freqs, duration, volume=0.35, rate=22050, decay=8.0, noise=0.0):
    import random
    rnd = random.Random(42)
    frames = []
    n = int(duration * rate)
    for i in range(n):
        t = i / rate
        env = math.exp(-decay * t) * min(1.0, t * 400)
        s = sum(math.sin(2 * math.pi * f * t) for f in freqs) / len(freqs)
        s = s * (1 - noise) + noise * (rnd.random() * 2 - 1)
        frames.append(int(max(-1, min(1, s * env * volume)) * 32767))
    return frames


def write_sounds() -> list[str]:
    out = STATIC / "sounds"
    out.mkdir(parents=True, exist_ok=True)
    sounds = {
        "move.wav": _tone([180, 360], 0.12, 0.5, decay=35, noise=0.35),
        "capture.wav": _tone([140, 280, 520], 0.18, 0.6, decay=25, noise=0.5),
        "check.wav": _tone([660, 880], 0.35, 0.35, decay=7),
        "notify.wav": _tone([880, 1320], 0.3, 0.25, decay=9),
        "game-end.wav": _tone([523, 659, 784], 0.9, 0.3, decay=3),
    }
    for name, frames in sounds.items():
        with wave.open(str(out / name), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(22050)
            w.writeframes(struct.pack(f"<{len(frames)}h", *frames))
    return list(sounds)


if __name__ == "__main__":
    print("pieces:", write_pieces())
    print("icons:", write_icons())
    print("sounds:", write_sounds())
