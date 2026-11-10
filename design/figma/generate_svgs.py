# -*- coding: utf-8 -*-
"""Generate Figma-ready SVG frames for the PulseNews MVP.

Updated to match the new frontend design system:
Dark Digital Glitch / Web Brutalism (Void #080808, Acid #D5FF32, Moss #A6C92B,
Ink #EDEDE6, sharp corners, brutalist shadows, IBM Plex Mono & Oswald fonts).

Run: python design/figma/generate_svgs.py
"""
import html
import math
import os
import shutil
import textwrap
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUT = BASE_DIR / "svg"
OUT.mkdir(parents=True, exist_ok=True)

# Grid & Layout
W = 1440
M = 120
CW = 1200

# Color Tokens from frontend/tailwind.config.js & frontend/src/index.css
VOID = "#080808"
CANVAS = "#080808"
PANEL = "#0E0E0E"
PANEL2 = "#121212"
TERMINAL = "#0B0B0B"
LINE = "#1F1F1F"
LINE2 = "#2B2B2B"
INK = "#EDEDE6"
FOG = "#9B9B9B"
DIM = "#6A6A6A"
ACID = "#D5FF32"
MOSS = "#A6C92B"
DANGER = "#FF4747"
WARN = "#FFB020"
BLACK = "#000000"
WHITE = "#FFFFFF"

# Fonts
FONT_DISPLAY = "'Oswald', 'Arial Narrow', Arial, sans-serif"
FONT_MONO = "'IBM Plex Mono', Consolas, 'Courier New', monospace"
FONT_PIXEL = "'Press Start 2P', 'IBM Plex Mono', monospace"


def esc(value):
    return html.escape(str(value), quote=False)


def wrap(text, max_width, size, weight=400):
    factor = 0.58 if weight >= 600 else 0.53
    chars = max(8, int(max_width / (size * factor)))
    return textwrap.wrap(text, width=chars, break_long_words=False, break_on_hyphens=False)


class SVG:
    def __init__(self, width, height, bg=VOID):
        self.width = width
        self.height = height
        self.parts = [f'<rect width="{width}" height="{height}" fill="{bg}"/>']
        self.defs = [
            """<defs>
<style>
  @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:wght@400;500;600;700&amp;family=Oswald:wght@500;600;700&amp;family=Press+Start+2P&amp;display=swap');
  text { font-feature-settings: 'cv02', 'cv03', 'cv04', 'cv11'; }
</style>
<pattern id="grid48" width="48" height="48" patternUnits="userSpaceOnUse">
  <path d="M 48 0 L 0 0 0 48" fill="none" stroke="rgba(255,255,255,0.024)" stroke-width="1"/>
</pattern>
<pattern id="dither" width="8" height="8" patternUnits="userSpaceOnUse">
  <circle cx="2" cy="2" r="1" fill="#D5FF32" opacity="0.18"/>
  <circle cx="6" cy="6" r="1" fill="#D5FF32" opacity="0.18"/>
</pattern>
<pattern id="dither-heavy" width="6" height="6" patternUnits="userSpaceOnUse">
  <circle cx="2" cy="2" r="1.3" fill="#D5FF32" opacity="0.35"/>
  <circle cx="5" cy="5" r="1.3" fill="#D5FF32" opacity="0.35"/>
</pattern>
<pattern id="dither-gray" width="8" height="8" patternUnits="userSpaceOnUse">
  <circle cx="2" cy="2" r="1" fill="#FFFFFF" opacity="0.08"/>
</pattern>
<pattern id="scanlines" width="100%" height="4" patternUnits="userSpaceOnUse">
  <line x1="0" y1="0" x2="100%" y2="0" stroke="rgba(0,0,0,0.3)" stroke-width="1"/>
</pattern>
<linearGradient id="brandGrad" x1="0" y1="0" x2="1" y2="1">
  <stop offset="0" stop-color="#D5FF32"/><stop offset="1" stop-color="#A6C92B"/>
</linearGradient>
<linearGradient id="acidGrad" x1="0" y1="0" x2="1" y2="0">
  <stop offset="0" stop-color="#D5FF32"/><stop offset="1" stop-color="#A6C92B"/>
</linearGradient>
</defs>"""
        ]
        # Add background grid
        self.parts.append(f'<rect width="{width}" height="{height}" fill="url(#grid48)"/>')

    def add(self, value):
        self.parts.append(value)

    def define(self, value):
        self.defs.append(value)

    def rect(self, x, y, w, h, fill=PANEL, rx=0, stroke=None, sw=1, opacity=1):
        attrs = f'x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" opacity="{opacity}"'
        if stroke:
            attrs += f' stroke="{stroke}" stroke-width="{sw}"'
        self.add(f"<rect {attrs}/>")

    def circle(self, cx, cy, r, fill=ACID, stroke=None, sw=1, opacity=1):
        attrs = f'cx="{cx}" cy="{cy}" r="{r}" fill="{fill}" opacity="{opacity}"'
        if stroke:
            attrs += f' stroke="{stroke}" stroke-width="{sw}"'
        self.add(f"<circle {attrs}/>")

    def line(self, x1, y1, x2, y2, color=LINE, width=1, dash=None):
        extra = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"{extra}/>')

    def path(self, d, stroke=INK, fill="none", sw=1.6, opacity=1, cap="square"):
        self.add(f'<path d="{d}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" stroke-linecap="{cap}" stroke-linejoin="miter" opacity="{opacity}"/>')

    def text(self, x, y, value, size=13, fill=INK, weight=400, anchor="start", ls=0, opacity=1, font=FONT_MONO):
        escaped = esc(value)
        self.add(
            f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}" letter-spacing="{ls}px" opacity="{opacity}">{escaped}</text>'
        )

    def glitch_heading(self, x, y, value, size=36, fill=INK, font=FONT_DISPLAY, ls=0, anchor="start"):
        # Simulated chromatic glitch: subtle red and acid shadows
        escaped = esc(value)
        self.add(
            f'<text x="{x-2}" y="{y+1}" font-family="{font}" font-size="{size}" font-weight="700" '
            f'fill="{DANGER}" text-anchor="{anchor}" letter-spacing="{ls}px" opacity="0.6">{escaped}</text>'
        )
        self.add(
            f'<text x="{x+2}" y="{y-1}" font-family="{font}" font-size="{size}" font-weight="700" '
            f'fill="{ACID}" text-anchor="{anchor}" letter-spacing="{ls}px" opacity="0.6">{escaped}</text>'
        )
        self.add(
            f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="700" '
            f'fill="{fill}" text-anchor="{anchor}" letter-spacing="{ls}px">{escaped}</text>'
        )

    def lines(self, x, y, values, size=13, lh=None, fill=FOG, weight=400, anchor="start", ls=0, opacity=1, font=FONT_MONO):
        if not values:
            return
        lh = lh or int(size * 1.5)
        for i, val in enumerate(values):
            self.text(x, y + i * lh, val, size, fill, weight, anchor, ls, opacity, font=font)

    def ascii_block(self, x, y, text_block, size=10, fill=ACID, opacity=0.85):
        lines = text_block.strip("\n").split("\n")
        lh = int(size * 1.15)
        for i, l in enumerate(lines):
            self.text(x, y + i * lh, l, size, fill=fill, weight=400, opacity=opacity, font=FONT_MONO)

    def save(self, name):
        defs = "".join(self.defs)
        body = "".join(self.parts)
        svg = (
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}">\n'
            f"{defs}{body}</svg>"
        )
        path = OUT / name
        path.write_text(svg, encoding="utf-8")
        return path


# ---------------------------------------------------------------------------
# Icons (monochrome / brutalist strokes)
# ---------------------------------------------------------------------------
ICONS = {
    "pulse": '<path d="M3 12h4l2.5-6 4 12 2.5-6H21"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "bookmark": '<path d="M6 3.5h12v17.5l-6-3.5-6 3.5V3.5Z"/>',
    "share": '<circle cx="18" cy="5" r="2.5"/><circle cx="6" cy="12" r="2.5"/><circle cx="18" cy="19" r="2.5"/><path d="m8.2 10.8 7.6-4.3M8.2 13.2l7.6 4.3"/>',
    "eye": '<path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z"/><circle cx="12" cy="12" r="2.8"/>',
    "sparkles": '<path d="M12 3v18M3 12h18M5.5 5.5l13 13M18.5 5.5l-13 13"/>',
    "arrow-left": '<path d="M19 12H5M11 18l-6-6 6-6"/>',
    "arrow-right": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "external": '<path d="M14 4h6v6M20 4l-9 9"/><path d="M19 14v5H5V6h5"/>',
    "shield": '<path d="M12 3 5 6v6c0 5 3.5 8 7 9 3.5-1 7-4 7-9V6l-7-3Z"/>',
    "user": '<circle cx="12" cy="8" r="3.5"/><path d="M4.5 20c.9-3.7 3.7-5.5 7.5-5.5s6.6 1.8 7.5 5.5"/>',
    "logout": '<path d="M10 4H5v16h5M15 8l4 4-4 4M19 12H9"/>',
    "menu": '<path d="M4 7h16M4 12h16M4 17h16"/>',
    "close": '<path d="m6 6 12 12M18 6 6 18"/>',
    "check": '<path d="m4.5 12.5 5 5 10-11"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    "refresh": '<path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4v7h-7"/>',
    "trend": '<path d="M3 17 9 11l4 4 7-8"/><path d="M14 7h6v6"/>',
    "lock": '<rect x="5" y="10" width="14" height="10"/><path d="M8 10V7.5a4 4 0 0 1 8 0V10M12 14v2.5"/>',
    "mail": '<rect x="3" y="5" width="18" height="14"/><path d="m4 7 8 6 8-6"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "sliders": '<path d="M4 6h10M18 6h2M4 12h4M12 12h8M4 18h12"/><circle cx="16" cy="6" r="2"/><circle cx="10" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    "download": '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c2.5 2.6 3.8 5.7 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.7-3.8-9S9.5 5.6 12 3Z"/>',
    "building": '<path d="M4 21V5h10v16M14 9h6v12M7 8h4M7 12h4M7 16h4M3 21h18"/>',
    "chart": '<path d="M4 20V4M4 20h16"/><path d="M8 16v-5M12 16V8M16 16v-3M20 16V6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7.5V12l3 2"/>',
    "copy": '<rect x="9" y="9" width="11" height="11"/><path d="M15 9V6H6v7h3"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15"/><path d="M8 3v4M16 3v4M3.5 10h17"/>',
}


def icon(s, name, x, y, size=18, color=INK, sw=1.8):
    inner = ICONS.get(name, "")
    s.add(
        f'<g transform="translate({x} {y}) scale({size / 24})" fill="none" stroke="{color}" '
        f'stroke-width="{sw}" stroke-linecap="square" stroke-linejoin="miter">{inner}</g>'
    )


def icon_filled(s, name, x, y, size=18, color=ACID):
    inner = ICONS.get(name, "")
    s.add(
        f'<g transform="translate({x} {y}) scale({size / 24})" fill="{color}" stroke="{color}" '
        f'stroke-width="1.2" stroke-linecap="square" stroke-linejoin="miter">{inner}</g>'
    )


# ---------------------------------------------------------------------------
# UI Primitives: Brutalist / Sharp
# ---------------------------------------------------------------------------

def logo(s, x, y, size=36, subtitle=True):
    # Acid square with pulse icon
    s.rect(x, y, size, size, ACID)
    icon(s, "pulse", x + size * 0.18, y + size * 0.18, size * 0.64, BLACK, 2.2)
    tx = x + size + 10
    # Pulse//News
    s.add(
        f'<text x="{tx}" y="{y + size * 0.58}" font-family="{FONT_DISPLAY}" font-size="19" font-weight="700" '
        f'letter-spacing="-0.5px" fill="{INK}">PULSE<tspan fill="{ACID}">//</tspan>NEWS</text>'
    )
    if subtitle:
        s.text(tx, y + size * 0.95, "агрегатор_новостей", 8.5, DIM, 600, ls=1.2, font=FONT_MONO)


def badge(s, x, y, label, kind="brand", size=9.5, h=20):
    palette = {
        "brand": (PANEL2, ACID, f"rgba(213,255,50,0.6)"),
        "accent": (PANEL2, MOSS, f"rgba(166,201,43,0.5)"),
        "slate": (PANEL2, FOG, LINE2),
        "amber": (PANEL2, WARN, f"rgba(255,176,32,0.6)"),
        "rose": (PANEL2, DANGER, f"rgba(255,71,71,0.6)"),
    }
    bg, fg, stroke = palette.get(kind, palette["brand"])
    w = len(label) * size * 0.68 + 16
    s.rect(x, y, w, h, bg, stroke=stroke, sw=1)
    s.text(x + w / 2, y + h / 2 + size * 0.35, label.upper(), size, fg, 700, "middle", ls=1.0)
    return w


def button(s, x, y, w, h, label, kind="primary", size=11, icon_name=None, icon_color=None, brutal_shadow=True):
    if kind == "primary":
        # Brutalist offset shadow
        if brutal_shadow:
            s.rect(x + 4, y + 4, w, h, ACID)
        s.rect(x, y, w, h, ACID, stroke=ACID)
        fg = BLACK
    elif kind == "secondary":
        s.rect(x, y, w, h, "transparent", stroke=LINE2)
        fg = INK
    elif kind == "ghost":
        s.rect(x, y, w, h, "transparent")
        fg = FOG
    elif kind == "danger":
        s.rect(x, y, w, h, "transparent", stroke="rgba(255,71,71,0.6)")
        fg = DANGER
    else:
        s.rect(x, y, w, h, PANEL2, stroke=LINE2)
        fg = INK

    content_w = len(label) * size * 0.65
    if icon_name:
        content_w += 18
    start = x + (w - content_w) / 2
    if icon_name:
        icon(s, icon_name, start, y + h / 2 - 8, 16, icon_color or fg, 2.0)
        start += 18
    s.text(start, y + h / 2 + size * 0.35, label.upper(), size, fg, 700, ls=1.2)


def chip(s, x, y, label, active=False, size=10):
    w = len(label) * size * 0.68 + 18
    if active:
        s.rect(x, y, w, 24, ACID, stroke=ACID)
        s.text(x + w / 2, y + 16, label, size, BLACK, 700, "middle")
    else:
        s.rect(x, y, w, 24, "transparent", stroke=LINE2)
        s.text(x + w / 2, y + 16, label, size, FOG, 500, "middle")
    return w


def card(s, x, y, w, h, fill=PANEL, stroke=LINE, brutal_shadow=False):
    if brutal_shadow:
        s.rect(x + 5, y + 5, w, h, ACID)
    s.rect(x, y, w, h, fill, stroke=stroke, sw=1)


def terminal_head(s, x, y, w, title, tech_label=None, h=34):
    s.rect(x, y, w, h, PANEL2, stroke=LINE2)
    s.text(x + 12, y + 21, title.upper(), 10, ACID, 700, ls=1.6)
    if tech_label:
        s.text(x + w - 12, y + 21, tech_label, 9, DIM, 600, "end", ls=1.2)


def ticker_bar(s, y, items, width=W):
    s.rect(0, y, width, 26, PANEL, stroke=LINE)
    x = 16
    for i, item in enumerate(items):
        if x > width - 100:
            break
        color = ACID if i % 2 == 0 else DIM
        s.text(x, y + 17, item, 9.5, color, 600, ls=1.8)
        x += len(item) * 7.5 + 16
        s.text(x, y + 17, "✕", 9, LINE2, 400)
        x += 20


def navbar(s, active="home", role="guest", width=W):
    # Top ticker
    ticker_items = [
        "PULSENEWS//FEED",
        "СИГНАЛ ПОЙМАН",
        "НОВОСТИ БЕЗ ШУМА",
        "DITHER://ON",
        "PARSERS:ACTIVE",
        "ЦИФРОВОЙ ПУЛЬС",
        "RGB_OFFSET:3PX",
        "RECOMMENDATIONS:ACTIVE",
        "NO_LOGO_JUST_TYPE",
    ]
    ticker_bar(s, 0, ticker_items, width)

    # Main navbar
    ny = 26
    nh = 64
    s.rect(0, ny, width, nh, "rgba(8,8,8,0.96)", stroke=LINE2)

    # Logo
    logo(s, M, ny + 14, 36)

    # Search bar (desktop)
    if width >= 900:
        sx = M + 230
        sw = 380
        s.rect(sx, ny + 12, sw, 40, PANEL2, stroke=LINE2)
        icon(s, "search", sx + 12, ny + 23, 16, ACID, 2.0)
        s.text(sx + 36, ny + 36, "поиск по сигналу…", 11.5, DIM)
        # GO button
        s.rect(sx + sw - 44, ny + 17, 36, 30, PANEL, stroke=LINE2)
        s.text(sx + sw - 26, ny + 36, "GO", 9.5, FOG, 700, "middle", ls=1.0)

        # Nav links (fast buttons for Избранное and История)
        nav_x = sx + sw + 40
        links = [("home", "/Лента"), ("bookmarks", "Избранное"), ("history", "История")]
        if role == "admin":
            links.append(("admin", "Админка"))
        for k, lbl in links:
            is_act = active == k
            bg = "rgba(213,255,50,0.1)" if is_act else "transparent"
            border = "rgba(213,255,50,0.5)" if is_act else "transparent"
            fg = ACID if is_act else FOG
            lw = len(lbl) * 8.5 + 18
            s.rect(nav_x, ny + 18, lw, 28, bg, stroke=border)
            s.text(nav_x + lw / 2, ny + 36, lbl, 11, fg, 700 if is_act else 600, "middle", ls=0.8)
            nav_x += lw + 6

        # User profile or Auth button
        if role == "guest":
            button(s, width - M - 110, ny + 14, 110, 36, "Войти →", "primary", 10.5, brutal_shadow=True)
        else:
            role_tags = {"user": "USR", "premium": "PRM", "admin": "ROOT"}
            tag_str = role_tags.get(role, "USR")
            email_str = f"{role}@pulsenews.local"
            pw = 210
            px = width - M - pw
            s.rect(px, ny + 13, pw, 38, PANEL, stroke=LINE2)
            s.rect(px + 5, ny + 18, 28, 28, "rgba(213,255,50,0.1)", stroke="rgba(213,255,50,0.4)")
            icon(s, "shield" if role == "admin" else "user", px + 10, ny + 23, 16, ACID, 2.0)
            s.text(px + 40, ny + 30, email_str, 10.5, INK, 600)
            s.text(px + 40, ny + 43, f"[{tag_str}] {role.upper()}", 8.5, DIM, 700, ls=1.0)
            icon(s, "chevron", px + pw - 20, ny + 25, 12, DIM)


def footer(s, y, width=W):
    # Giant scrolling marquee wordmark
    s.rect(0, y, width, 54, PANEL, stroke=LINE2)
    s.rect(0, y, width, 54, "url(#grid48)")
    wx = 20
    for i in range(7):
        fill = "transparent" if i % 2 == 0 else INK
        stroke = "rgba(213,255,50,0.5)" if i % 2 == 0 else None
        attrs = f'font-family="{FONT_DISPLAY}" font-size="34" font-weight="700" fill="{fill}" letter-spacing="1px"'
        if stroke:
            attrs += f' stroke="{stroke}" stroke-width="1"'
        s.add(f'<text x="{wx}" y="{y + 38}" {attrs}>PULSENEWS</text>')
        wx += 190
        s.text(wx, y + 36, "✕", 20, ACID, 700)
        wx += 35

    # 4 columns content
    fy = y + 54
    fh = 240
    s.rect(0, fy, width, fh, PANEL)

    # Col 1: About
    s.text(M, fy + 38, "SYS://ABOUT", 9.5, ACID, 700, ls=1.8)
    s.add(
        f'<text x="{M}" y="{fy + 72}" font-family="{FONT_DISPLAY}" font-size="28" font-weight="700" '
        f'letter-spacing="-0.5px" fill="{INK}">СОБИРАЕМ <tspan fill="{ACID}">СИГНАЛ</tspan>.<tspan x="{M}" dy="30">УБИРАЕМ ШУМ.</tspan></text>'
    )
    s.lines(M, fy + 128, wrap("Агрегатор новостей: материалы из проверенных источников, без дублей, классификация по темам.", 420, 11), 11, 18, FOG)
    s.text(M, fy + 180, "MVP_версия · 2026 · учебный_проект", 9.5, DIM, ls=1.0)

    # Col 2: ASCII Box
    ascii_box = (
        "+----------------------------+\n"
        "|  PULSE//NEWS  ::  v1.0     |\n"
        "|----------------------------|\n"
        "|  > signal_locked : TRUE    |\n"
        "|  > parsers        : ACTIVE |\n"
        "|  > noise          : KILLED |\n"
        "|  > mode           : GLITCH |\n"
        "+----------------------------+"
    )
    s.ascii_block(M + 460, fy + 48, ascii_box, 9.5, ACID, 0.75)

    # Col 3: Navigation
    s.text(M + 780, fy + 38, "NAV://PRODUCT", 9.5, ACID, 700, ls=1.8)
    links = [(">> Лента новостей", fy + 68), (">> Избранное", fy + 94), (">> История", fy + 120)]
    for txt, ly in links:
        s.text(M + 780, ly, txt, 11.5, FOG, 500)

    # Col 4: Info & Modal triggers (No API docs or Server status)
    s.text(M + 980, fy + 38, "DOC://SYSTEM", 9.5, ACID, 700, ls=1.8)
    docs = [(">> О сервисе [модальное окно]", fy + 68), (">> Манифест [модальное окно]", fy + 94), (">> info/ в репозитории", fy + 120), (">> Playwright QA", fy + 146)]
    for txt, ly in docs:
        s.text(M + 980, ly, txt, 11.5, FOG, 500)

    # Bottom reverse marquee
    by = fy + fh
    s.rect(0, by, width, 26, VOID, stroke=LINE)
    s.text(M, by + 17, "PULSENEWS /// ЦИФРОВОЙ ПУЛЬС /// NO NOISE — ONLY SIGNAL /// DATAMOSH.OK /// TRANSMISSION_2026", 9, DIM, 600, ls=2.2)

    # Bottom credit bar
    cy = by + 26
    s.rect(0, cy, width, 38, VOID, stroke=LINE)
    s.text(M, cy + 24, "ВСЕ МАТЕРИАЛЫ ПРИНАДЛЕЖАТ ИХ ПРАВООБЛАДАТЕЛЯМ", 9, DIM, 500, ls=1.2)
    s.text(width - M, cy + 24, "[EOF] · 传输完成 · TRANSMISSION_COMPLETE", 9, ACID, 600, "end", ls=1.4)


def news_card(s, x, y, w, h, category, source, time_ago_str, title, snippet, tags, views, is_bookmarked=False, is_clickbait=False):
    # Base card
    s.rect(x, y, w, h, PANEL, stroke=LINE)

    # Source badge & meta (Rubric badge removed)
    badge(s, x + 16, y + 16, source.upper(), "brand", size=9, h=20)
    s.text(x + 120, y + 30, "//", 10, DIM)
    s.text(x + 138, y + 30, time_ago_str, 10, DIM)

    # Title
    t_lines = wrap(title.upper(), w - 32, 17, 700)[:2]
    s.lines(x + 16, y + 68, t_lines, 17, 22, INK, 700, font=FONT_DISPLAY)

    # Snippet
    s_lines = wrap(snippet, w - 32, 11, 400)[:3]
    s.lines(x + 16, y + 128, s_lines, 11, 18, FOG, 400)

    # Tags
    tx = x + 16
    for tag_item in tags[:3]:
        tx += chip(s, tx, y + h - 76, f"#{tag_item}", size=9.5) + 6

    # Bottom divider
    s.line(x, y + h - 42, x + w, y + h - 42, LINE)

    # Views & clickbait
    icon(s, "eye", x + 16, y + h - 28, 14, DIM)
    s.text(x + 36, y + h - 17, f"{views}", 10, DIM, 600)
    if is_clickbait:
        badge(s, x + 90, y + h - 30, "кликбейт", "amber", size=8.5, h=18)

    # Bookmark & Share buttons
    bm_bg = ACID if is_bookmarked else "transparent"
    bm_fg = BLACK if is_bookmarked else DIM
    bm_stroke = ACID if is_bookmarked else LINE2
    s.rect(x + w - 66, y + h - 34, 26, 26, bm_bg, stroke=bm_stroke)
    icon(s, "bookmark", x + w - 61, y + h - 29, 15, bm_fg, 1.8)

    s.rect(x + w - 34, y + h - 34, 26, 26, "transparent", stroke=LINE2)
    icon(s, "share", x + w - 29, y + h - 29, 15, DIM, 1.8)


def featured_card(s, x, y, w, h):
    # Featured 2-column card with corner brackets
    s.rect(x, y, w, h, PANEL, stroke=LINE2)
    # Corner brackets (acid)
    s.line(x, y, x + 14, y, ACID, 2)
    s.line(x, y, x, y + 14, ACID, 2)
    s.line(x + w, y, x + w - 14, y, ACID, 2)
    s.line(x + w, y, x + w, y + 14, ACID, 2)

    left_w = int(w * 0.64)
    # Left Content
    badge(s, x + 28, y + 28, "#НЕЙРОСЕТИ", "brand", size=10, h=24)
    s.text(x + 150, y + 44, "КОД ДУРОВА", 11, INK, 700, ls=1.0)
    s.text(x + 250, y + 44, "//", 11, DIM)
    s.text(x + 270, y + 44, "2 ч назад", 11, DIM)
    s.text(x + left_w - 40, y + 44, "▓▓░", 12, ACID, 700, "end")

    # Large glitch title
    s.glitch_heading(
        x + 28,
        y + 98,
        "РОССИЙСКИЕ РАЗРАБОТЧИКИ ПРЕДСТАВИЛИ ОТКРЫТУЮ ПЛАТФОРМУ",
        size=28,
        fill=INK,
    )
    s.glitch_heading(
        x + 28,
        y + 134,
        "ДЛЯ ОБУЧЕНИЯ НЕЙРОСЕТЕЙ НОВОГО ПОКОЛЕНИЯ",
        size=28,
        fill=INK,
    )

    # Snippet
    s.lines(
        x + 28,
        y + 178,
        wrap("Отраслевые эксперты отмечают переход от экспериментов к промышленной эксплуатации. Комплекс объединяет распределённые мощности и открытые библиотеки.", left_w - 60, 12.5),
        12.5,
        22,
        FOG,
    )

    # Tags
    tx = x + 28
    for t in ["ИИ", "Нейросети", "Стартапы", "Оборудование"]:
        tx += chip(s, tx, y + 246, f"#{t}", size=10.5) + 8

    # Actions
    button(s, x + 28, y + 296, 170, 42, "Читать материал →", "primary", 10.5, brutal_shadow=True)
    button(s, x + 210, y + 296, 140, 42, "В закладки", "secondary", 10.5, "bookmark")
    button(s, x + 360, y + 296, 130, 42, "Поделиться", "ghost", 10.5, "share")

    # Right Acid Column
    rx = x + left_w
    rw = w - left_w
    s.rect(rx, y, rw, h, ACID, stroke=ACID)
    s.rect(rx, y, rw, h, "url(#dither-heavy)")

    s.text(rx + 28, y + 38, "■ ГЛАВНОЕ СЕГОДНЯ", 10, BLACK, 800, ls=2.0)
    # Pixel number
    s.text(rx + 28, y + 140, "01", 64, BLACK, 700, font=FONT_PIXEL, opacity=0.25)
    s.text(rx + 28, y + 196, "ТОП ТЕМА", 32, BLACK, 700, font=FONT_DISPLAY)
    s.text(rx + 28, y + 224, "материал_дня // версия_редакции", 10.5, BLACK, 700, ls=1.2)

    # Bottom views
    icon(s, "eye", rx + 28, y + h - 42, 18, BLACK, 2.2)
    s.text(rx + 54, y + h - 28, "1 240 ПРОСМОТРОВ", 11, BLACK, 700, ls=0.8)
    s.text(rx + rw - 28, y + h - 28, "share://signal", 10, BLACK, 700, "end", ls=1.0)


def filter_panel(s, y):
    # Terminal Filter Bar
    s.rect(M, y, CW, 130, TERMINAL, stroke=LINE2)
    terminal_head(s, M, y, CW, "filters:// лента", "фильтрация по тегам, регионам, языкам и источникам")

    # 4 Select boxes (Тег вместо Категории)
    fields = [("Тег", "Все теги"), ("Регион", "Все регионы"), ("Язык", "Все языки"), ("Источник", "Все источники")]
    col_w = (CW - 32 - 36) // 4
    for i, (label, val) in enumerate(fields):
        fx = M + 16 + i * (col_w + 12)
        fy = y + 46
        s.text(fx, fy + 12, label.upper(), 9, DIM, 700, ls=1.2)
        s.rect(fx, fy + 18, col_w, 36, PANEL2, stroke=LINE2)
        s.text(fx + 12, fy + 41, val, 11, INK, 500)
        icon(s, "chevron", fx + col_w - 22, fy + 30, 12, ACID)

    # Active filter chips (вместо квадратов рубрик)
    ty = y + 96
    s.line(M, ty, M + CW, ty, LINE)
    s.text(M + 16, ty + 20, "АКТИВНЫЕ ФИЛЬТРЫ:", 9, DIM, 700, ls=1.2)
    chips_list = ["Тег: #нейросети ×", "Регион: Все регионы", "Сбросить все"]
    tx = M + 160
    for i, ac in enumerate(chips_list):
        is_reset = i == 2
        chip_w = len(ac) * 7.5 + 16
        bg = "rgba(255,71,71,0.1)" if is_reset else ("rgba(213,255,50,0.15)" if i == 0 else PANEL2)
        fg = DANGER if is_reset else (ACID if i == 0 else FOG)
        border = DANGER if is_reset else (ACID if i == 0 else LINE)
        s.rect(tx, ty + 6, chip_w, 22, bg, stroke=border)
        s.text(tx + chip_w / 2, ty + 20, ac, 9.5, fg, 600, "middle")
        tx += chip_w + 8


def tabs_row(s, y, active="all"):
    # TABS: Все новости, Рекомендации (только 2 вкладки, сортировка убрана)
    tabs = [
        ("all", "Все новости", "pulse"),
        ("recommendations", "Рекомендации", "sparkles"),
    ]
    tx = M
    for tid, label, ic in tabs:
        is_act = tid == active
        tw = len(label) * 8.5 + 46
        bg = ACID if is_act else "transparent"
        fg = BLACK if is_act else FOG
        stroke = ACID if is_act else LINE2
        s.rect(tx, y, tw, 38, bg, stroke=stroke)
        icon(s, ic, tx + 12, y + 10, 16, fg, 2.0)
        s.text(tx + 34, y + 24, label.upper(), 10.5, fg, 700, ls=1.0)
        tx += tw + 8


def metric_card(s, x, y, w, index_str, value, label, hint, h=96):
    s.rect(x, y, w, h, PANEL, stroke=LINE)
    # Acid accent bar on left
    s.rect(x, y, 3, h, ACID)
    s.text(x + w - 12, y + 18, index_str, 9, DIM, 700, "end", ls=1.0)
    s.text(x + 16, y + 42, str(value), 32, ACID, 700, font=FONT_DISPLAY)
    s.text(x + 16, y + 62, label.upper(), 9.5, DIM, 700, ls=1.4)
    s.text(x + 16, y + 80, hint, 9.5, FOG, 400)


# ---------------------------------------------------------------------------
# 00 — Cover Frame
# ---------------------------------------------------------------------------
def frame_cover():
    s = SVG(1600, 1100, VOID)
    s.rect(0, 0, 1600, 1100, "url(#grid48)")

    # Top brand header
    logo(s, 96, 70, 48, subtitle=False)
    s.text(96 + 60, 70 + 44, "PULSENEWS // REVISION 2026", 11, DIM, 700, ls=2.0)
    s.rect(1340, 70, 164, 34, PANEL2, stroke="rgba(213,255,50,0.5)")
    s.text(1422, 92, "SYS://ONLINE ●", 10.5, ACID, 700, "middle", ls=1.5)

    # Eyebrow & Big Glitch Heading
    s.text(96, 178, "[ DESIGN_SYSTEM // FIGMA_PROTOTYPES ]", 11.5, ACID, 700, ls=2.2)
    s.glitch_heading(96, 260, "PULSE//NEWS — SVG PROTOTYPES", size=68, fill=INK)
    s.add(
        f'<text x="{96}" y="{320}" font-family="{FONT_DISPLAY}" font-size="36" font-weight="700" '
        f'fill="transparent" stroke="rgba(213,255,50,0.4)" stroke-width="1.2" letter-spacing="1px">DARK DIGITAL GLITCH / WEB BRUTALISM</text>'
    )
    s.lines(
        96,
        370,
        wrap("Полный комплект из 14 SVG-фреймов для импорта в Figma и настройки интерактивного прототипа. Полное соответствие фронтенду на React 18, Vite и Tailwind CSS.", 860, 14),
        14,
        24,
        FOG,
    )

    # 4 Key Metrics
    metrics = [
        ("43 / 43", "ЗАДАЧ MVP"),
        ("14", "SVG-ФРЕЙМОВ"),
        ("7", "E2E-ТЕСТОВ QA"),
        ("37", "BACKEND-ТЕСТОВ"),
    ]
    for i, (val, lbl) in enumerate(metrics):
        mx = 96 + i * 210
        s.rect(mx, 460, 190, 84, PANEL, stroke=LINE2)
        s.rect(mx, 460, 3, 84, ACID)
        s.text(mx + 16, 502, val, 28, ACID, 700, font=FONT_DISPLAY)
        s.text(mx + 16, 526, lbl, 9.5, DIM, 700, ls=1.2)

    # Composition of frames
    s.text(96, 600, "СОСТАВ НАБОРА ФРЕЙМОВ (13 ЭКРАНОВ)", 11, ACID, 700, ls=2.0)
    frames = [
        ("01", "Дизайн-система & токены", "1440×1680", "Foundations"),
        ("02", "Главная страница (Desktop)", "1440×2280", "Core / Feed"),
        ("03", "Страница новости (полный текст)", "1440×1540", "Detail"),
        ("04", "Авторизация & Регистрация", "1440×1060", "Auth Gate"),
        ("05", "Закладки & Экспорт", "1440×1380", "User / Premium"),
        ("06", "Профиль, любимые теги & безопасность", "1440×1380", "Account"),
        ("07", "Панель администратора & парсеры", "1440×1440", "Admin Root"),
        ("09", "Главная страница (Mobile)", "390×2320", "Mobile 390"),
        ("10", "Страница новости (Mobile)", "390×1680", "Mobile 390"),
        ("11", "Состояния (403, 404, Empty, Skeleton)", "1440×1240", "System States"),
        ("12", "Карта прототипа & сценарии", "1600×1140", "Flow Graph"),
        ("13", "Модальное окно Share (Overlay)", "1440×900", "Component Overlay"),
    ]
    for i, (num, name, res, cat) in enumerate(frames):
        col = i % 2
        row = i // 2
        fx = 96 + col * 460
        fy = 636 + row * 40
        s.rect(fx, fy, 440, 32, PANEL2, stroke=LINE)
        s.text(fx + 12, fy + 20, f"[{num}]", 10, ACID, 700)
        s.text(fx + 46, fy + 20, name, 11, INK, 600)
        s.text(fx + 440 - 12, fy + 20, res, 9, DIM, 600, "end")

    # Swatches on the right
    s.text(1070, 600, "АКТУАЛЬНЫЕ ТОКЕНЫ ПАЛИТРЫ", 11, ACID, 700, ls=2.0)
    palette = [
        (VOID, "Void / Canvas", "#080808"),
        (PANEL, "Panel", "#0E0E0E"),
        (PANEL2, "Panel 2", "#121212"),
        (LINE2, "Line 2", "#2B2B2B"),
        (ACID, "Acid Lime", "#D5FF32"),
        (MOSS, "Moss Accent", "#A6C92B"),
        (DANGER, "Danger", "#FF4747"),
        (WARN, "Warn / Amber", "#FFB020"),
        (INK, "Ink Text", "#EDEDE6"),
        (FOG, "Fog Text", "#9B9B9B"),
    ]
    for i, (col, lbl, hex_code) in enumerate(palette):
        row = i // 2
        c_idx = i % 2
        px = 1070 + c_idx * 210
        py = 636 + row * 62
        s.rect(px, py, 196, 52, PANEL, stroke=LINE)
        s.rect(px + 6, py + 6, 40, 40, col, stroke=LINE2)
        s.text(px + 54, py + 24, lbl, 10.5, INK, 700)
        s.text(px + 54, py + 40, hex_code, 9.5, ACID if col == ACID else DIM, 600)

    # Footer note
    s.line(96, 1030, 1504, 1030, LINE)
    s.text(96, 1060, "Импорт в Figma: File → Place Image → Выбрать SVG-файлы из папки design/figma/svg", 10.5, FOG)
    s.text(1504, 1060, "Шрифты: Oswald + IBM Plex Mono + Press Start 2P", 10.5, ACID, 600, "end")

    return s.save("00_cover.svg")


# ---------------------------------------------------------------------------
# 01 — Design System Frame
# ---------------------------------------------------------------------------
def frame_design_system():
    s = SVG(1440, 1680, VOID)

    # Header
    s.text(M, 70, "PULSENEWS // FOUNDATIONS", 11, ACID, 700, ls=2.0)
    s.glitch_heading(M, 114, "ДИЗАЙН-СИСТЕМА (WEB BRUTALISM)", size=40, fill=INK)
    s.lines(
        M,
        146,
        wrap("Токены, типографика, brutalist-компоненты и технические паттерны, полностью соответствующие фронтенду.", 820, 13),
        13,
        21,
        FOG,
    )

    # 01 · Colors
    s.text(M, 210, "01 · ЦВЕТОВЫЕ ТОКЕНЫ", 10.5, ACID, 700, ls=1.8)
    colors = [
        (VOID, "Void / Canvas", "#080808", "Фон приложения"),
        (PANEL, "Panel", "#0E0E0E", "Карточки, блоки"),
        (PANEL2, "Panel 2", "#121212", "Терминалы, инпуты"),
        (LINE, "Line", "#1F1F1F", "Границы первого уровня"),
        (LINE2, "Line 2", "#2B2B2B", "Контрастные границы"),
        (ACID, "Acid Lime", "#D5FF32", "Главный акцент, кнопки"),
        (MOSS, "Moss Accent", "#A6C92B", "Позитив, рейтинг"),
        (DANGER, "Danger Red", "#FF4747", "Ошибки, глитч-сдвиг"),
        (WARN, "Warn / Amber", "#FFB020", "Кликбейт, 18+"),
        (INK, "Ink", "#EDEDE6", "Заголовки, текст"),
        (FOG, "Fog", "#9B9B9B", "Вторичный текст"),
        (DIM, "Dim", "#6A6A6A", "Метаданные, сетка"),
    ]
    for i, (col, name, hex_str, desc) in enumerate(colors):
        col_idx = i % 4
        row_idx = i // 4
        cx = M + col_idx * 306
        cy = 236 + row_idx * 86
        s.rect(cx, cy, 290, 72, PANEL, stroke=LINE)
        s.rect(cx + 8, cy + 8, 56, 56, col, stroke=LINE2)
        s.text(cx + 74, cy + 28, name.upper(), 11, INK, 700)
        s.text(cx + 74, cy + 46, hex_str, 10, ACID if col == ACID else FOG, 600)
        s.text(cx + 74, cy + 62, desc, 9, DIM)

    # 02 · Typography
    s.text(M, 526, "02 · ТИПОГРАФИКА", 10.5, ACID, 700, ls=1.8)
    # Oswald Display
    s.rect(M, 550, 584, 190, PANEL, stroke=LINE)
    s.text(M + 20, 580, "DISPLAY · OSWALD", 10, ACID, 700, ls=1.5)
    s.add(
        f'<text x="{M + 20}" y="{628}" font-family="{FONT_DISPLAY}" font-size="38" font-weight="700" '
        f'fill="{INK}" letter-spacing="-0.5px">НОВОСТИ БЕЗ ШУМА</text>'
    )
    s.add(
        f'<text x="{M + 20}" y="{666}" font-family="{FONT_DISPLAY}" font-size="24" font-weight="700" '
        f'fill="transparent" stroke="rgba(213,255,50,0.5)" stroke-width="1">ТОЛЬКО ТО, ЧТО ВАЖНО ВАМ</text>'
    )
    s.text(M + 20, 712, "Используется для заголовков H1, H2, H3 в UPPERCASE с плотным tracking.", 10.5, FOG)

    # IBM Plex Mono
    s.rect(M + 616, 550, 584, 190, PANEL, stroke=LINE)
    s.text(M + 636, 580, "CODE & UI · IBM PLEX MONO", 10, ACID, 700, ls=1.5)
    s.text(M + 636, 614, "const signal = await parseFeed('rss://tass');", 13, ACID, 600)
    s.lines(
        M + 636,
        646,
        wrap("Моноширинный шрифт для всех интерфейсных контролов, метаданных, списков тегов, бейджей и технических меток.", 540, 11),
        11,
        18,
        FOG,
    )
    s.text(M + 636, 712, "Weights: 400 (Body) / 600 (Meta) / 700 (Controls)", 10, DIM)

    # 03 · Brutalist Shadows & Effects
    s.text(M, 772, "03 · ЭФФЕКТЫ И ПАТТЕРНЫ", 10.5, ACID, 700, ls=1.8)
    effects = [
        ("HARD BRUTAL SHADOW", "5px 5px 0 0 #D5FF32", ACID),
        ("HARD DANGER SHADOW", "5px 5px 0 0 #FF4747", DANGER),
        ("CRT SCANLINES & DITHER", "radial & linear patterns", ACID),
        ("GLITCH HEADINGS", "RGB shift: red/acid offset", DANGER),
    ]
    for i, (title_e, desc_e, c_tint) in enumerate(effects):
        ex = M + i * 306
        ey = 798
        # Shadow sample
        if i == 0:
            s.rect(ex + 4, ey + 4, 286, 78, ACID)
            s.rect(ex, ey, 286, 78, PANEL, stroke=LINE2)
        elif i == 1:
            s.rect(ex + 4, ey + 4, 286, 78, DANGER)
            s.rect(ex, ey, 286, 78, PANEL, stroke=LINE2)
        elif i == 2:
            s.rect(ex, ey, 286, 78, PANEL, stroke=LINE2)
            s.rect(ex, ey, 286, 78, "url(#dither)")
        else:
            s.rect(ex, ey, 286, 78, PANEL, stroke=LINE2)
            s.glitch_heading(ex + 16, ey + 48, "GLITCH_V1", size=24, fill=INK)

        s.text(ex + 14, ey + 26, title_e, 9.5, c_tint, 700, ls=1.2)
        if i != 3:
            s.text(ex + 14, ey + 52, desc_e, 10, FOG)

    # 04 · UI Components
    s.text(M, 916, "04 · КОМПОНЕНТЫ ИНТЕРФЕЙСА", 10.5, ACID, 700, ls=1.8)

    # Buttons
    button(s, M, 942, 170, 42, "Читать материал →", "primary", 10.5, brutal_shadow=True)
    button(s, M + 186, 942, 150, 42, "В закладки", "secondary", 10.5, "bookmark")
    button(s, M + 352, 942, 130, 42, "Поделиться", "ghost", 10.5, "share")
    button(s, M + 498, 942, 120, 42, "Удалить", "danger", 10.5, "trash")

    # Inputs & Select
    ix = M + 648
    s.rect(ix, 942, 260, 42, PANEL2, stroke=LINE2)
    icon(s, "mail", ix + 12, 954, 16, ACID)
    s.text(ix + 38, 968, "user@pulsenews.local", 11, INK)

    s.rect(ix + 276, 942, 276, 42, PANEL2, stroke=LINE2)
    s.text(ix + 290, 968, "Все теги", 11, INK)
    icon(s, "chevron", ix + 276 + 276 - 24, 956, 12, ACID)

    # Badges & Chips
    s.text(M, 1024, "БЕЙДЖИ И ЧИПЫ ТЕГОВ", 10, ACID, 700, ls=1.5)
    badges_row = [("#НЕЙРОСЕТИ", "brand"), ("рейтинг 95%", "accent"), ("кликбейт", "amber"), ("WARN://18+", "rose"), ("[USR] Пользователь", "slate")]
    bx = M
    for lbl_b, kind_b in badges_row:
        bx += badge(s, bx, 1046, lbl_b, kind_b, size=9.5, h=24) + 10

    chips_row = ["#Все", "#ИИ", "#Нейросети", "#Стартапы", "#Космос", "#Экономика"]
    cx = M + 648
    for i, ch in enumerate(chips_row):
        cx += chip(s, cx, 1046, ch, active=(i == 1), size=10) + 8

    # Terminal filter bar sample
    s.text(M, 1108, "ТЕРМИНАЛЬНЫЙ МОДУЛЬ (ФИЛЬТРАЦИЯ ЛЕНТЫ)", 10, ACID, 700, ls=1.5)
    s.rect(M, 1132, 1200, 160, TERMINAL, stroke=LINE2)
    terminal_head(s, M, 1132, 1200, "filters://live_feed", "active_filter:tag=#нейросети")
    s.text(M + 24, 1192, "ПАРАМЕТРЫ ФИЛЬТРАЦИИ И ВЫБОРКА", 14, INK, 700, font=FONT_DISPLAY)
    s.lines(
        M + 24,
        1220,
        [
            "[01] Выборка новостей по тегам: #нейросети, #стартапы, #космос.",
            "[02] Персональные рекомендации ранжируются по любимым тегам пользователя.",
            "[03] Исключены скрытые источники и дублирующие публикации.",
        ],
        11,
        20,
        FOG,
    )
    s.text(M + 24, 1280, "status: filters_applied · 111 материалов доступно", 9.5, DIM)
    button(s, M + 1200 - 180, 1176, 156, 36, "Применить", "primary", 9.5, brutal_shadow=True)

    # NewsCard Preview
    s.text(M, 1324, "КАРТОЧКА НОВОСТИ (FEED CARD)", 10, ACID, 700, ls=1.5)
    news_card(
        s,
        M,
        1348,
        384,
        260,
        "Технологии",
        "КОД ДУРОВА",
        "2 ч назад",
        "РОССИЙСКИЕ РАЗРАБОТЧИКИ ПРЕДСТАВИЛИ ПЛАТФОРМУ",
        "Отраслевые эксперты отмечают переход к промышленной эксплуатации решений.",
        ["ИИ", "Нейросети"],
        "1 240",
    )

    # Stat Card Preview
    s.text(M + 420, 1324, "СТАТИСТИЧЕСКАЯ КАРТОЧКА (STAT CARD)", 10, ACID, 700, ls=1.5)
    metric_card(s, M + 420, 1348, 220, "01", "111", "материалов", "+14 за сегодня", h=110)
    metric_card(s, M + 660, 1348, 220, "02", "8", "источников", "все активны", h=110)

    # ASCII Box preview
    s.text(M + 910, 1324, "ASCII СИСТЕМНЫЙ БЛОК", 10, ACID, 700, ls=1.5)
    ascii_demo = (
        "  ┌────────────────────────┐\n"
        "  │  PULSE//NEWS :: MVP    │\n"
        "  │  mode   : BRUTALISM    │\n"
        "  │  status : ALL_GREEN    │\n"
        "  └────────────────────────┘"
    )
    s.ascii_block(M + 910, 1358, ascii_demo, 11, ACID, 0.8)

    # Footer note
    s.line(M, 1630, W - M, 1630, LINE)
    s.text(M, 1656, "PulseNews Foundations · Ревизия компонентов 2026", 10, DIM)
    s.text(W - M, 1656, "frontend/tailwind.config.js & frontend/src/index.css", 10, ACID, 600, "end")

    return s.save("01_design_system.svg")


# ---------------------------------------------------------------------------
# 02 — Home Desktop Frame
# ---------------------------------------------------------------------------
def frame_home():
    s = SVG(W, 2280, VOID)
    navbar(s, "home", "admin")

    # Hero Section
    hy = 104
    hh = 340
    s.rect(M, hy, CW, hh, PANEL, stroke=LINE2)
    s.rect(M, hy, CW, hh, "url(#dither)")

    # Tech labels in Hero
    s.text(M + 28, hy + 32, "[ ПУЛЬС ДНЯ ]", 10, BLACK, 800)
    s.rect(M + 26, hy + 18, 100, 20, ACID)
    s.text(M + 32, hy + 32, "ПУЛЬС ДНЯ", 9.5, BLACK, 800, ls=1.5)
    s.text(M + 140, hy + 32, "signal://strong ▓▓▓░", 10, DIM, ls=1.0)
    s.text(M + CW - 130, hy + 32, "REC ● LIVE", 10, ACID, 700, ls=1.8, font=FONT_PIXEL)

    # Big Glitch Hero Heading
    s.glitch_heading(M + 28, hy + 98, "НОВОСТИ БЕЗ ШУМА.", size=54, fill=INK)
    s.add(
        f'<text x="{M + 28}" y="{hy + 148}" font-family="{FONT_DISPLAY}" font-size="44" font-weight="700" '
        f'fill="transparent" stroke="rgba(213,255,50,0.5)" stroke-width="1.2">ТОЛЬКО ТО, ЧТО ВАЖНО ВАМ</text>'
    )

    s.lines(
        M + 28,
        hy + 196,
        wrap("Собираем материалы из 8 проверенных источников, убираем дубли и классифицируем по темам. Настройте интересы — и лента подстроится под вас.", 680, 12.5),
        12.5,
        22,
        FOG,
    )

    # Hero CTA Buttons
    button(s, M + 28, hy + 260, 200, 44, "Создать аккаунт →", "primary", 11, brutal_shadow=True)
    button(s, M + 246, hy + 260, 160, 44, "Смотреть ленту ↓", "secondary", 11)

    # 3D Rotating Planet in Hero (no ON/OFF button, no drag/rotate_3d label!)
    gx = M + CW - 500
    gy = hy + 60
    s.rect(gx, gy, 210, 240, TERMINAL, stroke=LINE2)
    terminal_head(s, gx, gy, 210, "globe://earth_3d", "constant_spin")
    cx_g = gx + 105
    cy_g = gy + 115
    s.add(f'<circle cx="{cx_g}" cy="{cy_g}" r="56" fill="#0A0A0A" stroke="#D5FF32" stroke-width="1.8"/>')
    s.add(f'<ellipse cx="{cx_g}" cy="{cy_g}" rx="56" ry="22" fill="none" stroke="rgba(213,255,50,0.45)" stroke-width="1"/>')
    s.add(f'<ellipse cx="{cx_g}" cy="{cy_g}" rx="56" ry="40" fill="none" stroke="rgba(213,255,50,0.3)" stroke-width="1"/>')
    s.add(f'<ellipse cx="{cx_g}" cy="{cy_g}" rx="22" ry="56" fill="none" stroke="rgba(213,255,50,0.45)" stroke-width="1"/>')
    s.add(f'<ellipse cx="{cx_g}" cy="{cy_g}" rx="40" ry="56" fill="none" stroke="rgba(213,255,50,0.3)" stroke-width="1"/>')
    s.add(f'<line x1="{cx_g-56}" y1="{cy_g}" x2="{cx_g+56}" y2="{cy_g}" stroke="#D5FF32" stroke-width="1.2" stroke-dasharray="3 3"/>')
    s.add(f'<ellipse cx="{cx_g}" cy="{cy_g}" rx="72" ry="26" fill="none" stroke="rgba(213,255,50,0.5)" stroke-width="1" stroke-dasharray="4 4" transform="rotate(-15 {cx_g} {cy_g})"/>')
    s.text(cx_g, gy + 195, "EARTH_3D // AUTO-ROTATION", 9, ACID, 700, "middle", ls=1.0)
    s.text(cx_g, gy + 215, "вращение постоянно активно", 8.5, DIM, 500, "middle")

    # Right-side Realtime Stats inside Hero
    sx = M + CW - 260
    s.rect(sx, hy + 60, 230, 240, TERMINAL, stroke=LINE2)
    terminal_head(s, sx, hy + 60, 230, "stats://realtime", "··|··|··")
    stats = [("01", "111", "материалов"), ("02", "15", "тегов"), ("03", "8", "источников")]
    for i, (idx, val, lbl) in enumerate(stats):
        sy = hy + 94 + i * 68
        if i > 0:
            s.line(sx, sy, sx + 230, sy, LINE)
        s.text(sx + 230 - 16, sy + 22, idx, 9, DIM, 700, "end")
        s.text(sx + 16, sy + 38, val, 26, ACID, 700, font=FONT_DISPLAY)
        s.text(sx + 16, sy + 54, lbl.upper(), 9, DIM, 700, ls=1.2)

    # Hero Marquee Banner
    my = hy + hh + 20
    s.rect(0, my, W, 32, PANEL, stroke=LINE2)
    m_items = ["FEED://LIVE", "НОВОСТИ БЕЗ ШУМА", "GLITCH.RU", "ПУЛЬС_ДНЯ", "DITHERED://TRUTH", "NO_NOISE"]
    mx = 16
    for i, item in enumerate(m_items * 3):
        if mx > W - 60:
            break
        col = ACID if i % 2 == 1 else DIM
        s.text(mx, my + 21, item, 9.5, col, 700, ls=2.0)
        mx += len(item) * 8 + 18
        s.text(mx, my + 21, "//", 9.5, LINE2)
        mx += 22

    # Feed Section
    fy = my + 54
    tabs_row(s, fy, active="all")
    filter_panel(s, fy + 54)

    # Featured News Card
    featured_card(s, M, fy + 216, CW, 360)

    # Grid of NewsCards (6 items: 2 rows of 3)
    gy = fy + 596
    cards = [
        ("Общество", "ТАСС", "14 ч назад", "В СТРАНЕ ВЫРОСЛО ЧИСЛО ЗАЯВОК НА СОЦИАЛЬНУЮ ИПОТЕКУ", "Городские службы и общественные организации координируют работу в этом сезоне.", ["Города", "Финансы"], "2 500", False, False),
        ("Экономика", "Ведомости", "5 ч назад", "ЦБ СОХРАНИЛ КЛЮЧЕВУЮ СТАВКУ И ОТМЕТИЛ ЗАМЕДЛЕНИЕ", "Участники рынка связывают динамику с изменением денежно-кредитной политики.", ["Финансы", "Рынки"], "1 780", True, False),
        ("Наука", "Наука и жизнь", "8 ч назад", "УЧЁНЫЕ ОБНАРУЖИЛИ НОВЫЙ ВИД МИКРООРГАНИЗМОВ В АРКТИКЕ", "Результаты исследования прошли проверку и представлены на конференции.", ["Космос", "Климат"], "940", False, False),
        ("Культура", "РБК", "11 ч назад", "В ТРЕТЬЯКОВСКОЙ ГАЛЕРЕЕ ОТКРЫЛАСЬ НОВАЯ ВЫСТАВКА", "Проект привлёк как постоянную аудиторию, так и молодёжную публику.", ["Кино", "Музыка"], "1 120", False, False),
        ("Технологии", "Хабр", "2 ч назад", "СТАРТАП ПРИВЛЁК 300 МЛН РУБЛЕЙ НА КОМПЬЮТЕРНОЕ ЗРЕНИЕ", "Эксперты отмечают переход от экспериментов к промышленной эксплуатации.", ["ИИ", "Стартапы"], "1 079", False, True),
        ("Политика", "Коммерсантъ", "7 ч назад", "УТВЕРЖДЁН НОВЫЙ ПАКЕТ ИНФРАСТРУКТУРНЫХ ПРОЕКТОВ", "Инициатива затрагивает интересы бизнеса, регионов и партнёров.", ["Города", "Транспорт"], "1 430", False, False),
    ]
    card_w = (CW - 32) // 3
    card_h = 280
    for i, c in enumerate(cards):
        col_idx = i % 3
        row_idx = i // 3
        cx = M + col_idx * (card_w + 16)
        cy = gy + row_idx * (card_h + 16)
        news_card(s, cx, cy, card_w, card_h, *c)

    # Pagination Button
    py = gy + 2 * (card_h + 16) + 24
    button(s, (W - 240) // 2, py, 240, 44, "Показать ещё новости", "secondary", 11)
    s.text(W // 2, py + 64, "показано 7 / 111 · buffer_ok", 10, DIM, 600, "middle", ls=1.2)

    # Footer
    footer(s, py + 100)
    return s.save("02_home_desktop.svg")


# ---------------------------------------------------------------------------
# 03 — News Detail Desktop Frame
# ---------------------------------------------------------------------------
def frame_news_detail():
    s = SVG(W, 1540, VOID)
    navbar(s, "home", "admin")

    dy = 104
    # Back button
    s.text(M, dy + 18, "<< НАЗАД В ЛЕНТУ", 10.5, ACID, 700, ls=1.2)

    # Main column (left) + Sidebar (right)
    main_w = 820
    side_x = M + main_w + 40
    side_w = CW - main_w - 40

    # Meta row (rubric badge removed -> tag / source)
    badge(s, M, dy + 42, "#НЕЙРОСЕТИ", "brand", size=9.5, h=22)
    s.text(M + 110, dy + 57, "КОД ДУРОВА", 10.5, INK, 700, ls=1.0)
    s.text(M + 204, dy + 57, "//", 10.5, DIM)
    s.text(M + 222, dy + 57, "26 октября 2026 г. в 16:41", 10.5, DIM)
    s.text(M + main_w, dy + 57, "doc_id:42", 9.5, ACID, 600, "end")

    # Big Glitch Title
    s.glitch_heading(
        M,
        dy + 116,
        "РОССИЙСКИЕ РАЗРАБОТЧИКИ ПРЕДСТАВИЛИ ОТКРЫТУЮ ПЛАТФОРМУ",
        size=32,
        fill=INK,
    )
    s.glitch_heading(
        M,
        dy + 154,
        "ДЛЯ ОБУЧЕНИЯ НЕЙРОСЕТЕЙ",
        size=32,
        fill=INK,
    )

    # Reading Stats bar
    s.line(M, dy + 182, M + main_w, dy + 182, LINE2)
    icon(s, "eye", M, dy + 196, 15, ACID)
    s.text(M + 24, dy + 208, "128 просмотров", 10.5, FOG)
    icon(s, "clock", M + 150, dy + 196, 15, ACID)
    s.text(M + 174, dy + 208, "2 мин чтения", 10.5, FOG)
    icon(s, "globe", M + 290, dy + 196, 15, ACID)
    s.text(M + 314, dy + 208, "RU", 10.5, FOG)
    badge(s, M + 360, dy + 194, "Европа", "slate", size=8.5, h=18)
    s.line(M, dy + 224, M + main_w, dy + 224, LINE2)

    # Action buttons
    button(s, M, dy + 242, 180, 40, "В закладках", "primary", 10, "bookmark", brutal_shadow=True)
    button(s, M + 196, dy + 242, 140, 40, "Поделиться", "secondary", 10, "share")
    s.text(M + main_w - 24, dy + 266, "Первоисточник", 11, ACID, 600, "end")
    icon(s, "external", M + main_w - 18, dy + 254, 15, ACID)

    # Article prose (AI Summary Terminal removed per requirements)
    py = dy + 306
    paragraphs = [
        "Отраслевые эксперты отмечают, что рынок переходит от экспериментальных внедрений к промышленной эксплуатации решений. Новая платформа позволяет гибко масштабировать вычислительные ресурсы и объединять разрозненные серверные узлы в единый логический кластер.",
        "Как сообщили разработчики, проект реализуется в несколько этапов. На первом этапе запущены пилотные площадки в четырёх технологических хабах. Опрошенные эксперты не исключают, что часть заявленных показателей будет скорректирована по итогам первого полугодия промышленной эксплуатации.",
        "Ключевое значение имеет поддержка открытых стандартов и совместимость с популярными ML-библиотеками. В ближайшие месяцы команда планирует представить расширенный SDK для внешних разработчиков и интеграторов.",
    ]
    for p in paragraphs:
        p_lines = wrap(p, main_w, 13, 400)
        s.lines(M, py, p_lines, 13, 24, INK, 400)
        py += len(p_lines) * 24 + 18

    # Sensitive content warning (18+)
    s.rect(M, py, main_w, 40, PANEL2, stroke="rgba(255,176,32,0.6)")
    s.text(M + 16, py + 25, "WARN://18+ — материал содержит упоминания чувствительных тематик.", 10.5, WARN, 600)
    py += 56

    # Tags row
    s.line(M, py, M + main_w, py, LINE2)
    s.text(M, py + 24, "TAGS:", 9.5, DIM, 700, ls=1.5)
    tx = M + 54
    for tg in ["ИИ", "Нейросети", "Инвестиции", "Промышленность"]:
        tx += chip(s, tx, py + 8, f"#{tg}", size=10) + 8
    py += 54

    # Direct source banner (Acid)
    s.rect(M, py, main_w, 86, ACID, stroke=ACID)
    s.rect(M, py, main_w, 86, "url(#dither-heavy)")
    s.text(M + 24, py + 34, "ЧИТАТЬ ПОЛНОСТЬЮ НА КОД ДУРОВА", 16, BLACK, 700, font=FONT_DISPLAY)
    s.text(M + 24, py + 56, "переход к первоисточнику по прямой ссылке", 10.5, BLACK, 700, ls=1.0)
    button(s, M + main_w - 170, py + 22, 146, 42, "Перейти →", "secondary", 11, brutal_shadow=False)

    # Sidebar
    # 1. Source info
    s.rect(side_x, dy + 42, side_w, 180, PANEL, stroke=LINE)
    s.text(side_x + 20, dy + 70, "SOURCE://INFO", 9.5, ACID, 700, ls=1.5)
    s.text(side_x + 20, dy + 104, "КОД ДУРОВА", 20, INK, 700, font=FONT_DISPLAY)
    s.text(side_x + 20, dy + 126, "Telegram-канал · Россия", 11, FOG)
    badge(s, side_x + 20, dy + 138, "рейтинг 78%", "accent", size=9, h=20)
    button(s, side_x + 20, dy + 168, side_w - 40, 36, "Открыть источник", "secondary", 10, "external")

    # 2. Cluster / Story
    s.rect(side_x, dy + 242, side_w, 220, PANEL, stroke=LINE)
    s.text(side_x + 20, dy + 270, "CLUSTER://10", 9.5, ACID, 700, ls=1.5)
    s.text(side_x + 20, dy + 296, "СЮЖЕТ", 16, INK, 700, font=FONT_DISPLAY)
    s.text(side_x + 20, dy + 314, "другие материалы о событии", 10, DIM)

    cluster_news = [
        ("Как устроен вычислительный комплекс и кто получит гранты", "ТАСС · 3 ч назад"),
        ("Архитектура интерконнекта нового суперкомпьютера", "Хабр · 5 ч назад"),
    ]
    for i, (ct, cm) in enumerate(cluster_news):
        cy = dy + 334 + i * 50
        s.rect(side_x + 20, cy, side_w - 40, 44, PANEL2, stroke=LINE)
        s.text(side_x + 28, cy + 20, ct[:34] + "…", 10.5, INK, 600)
        s.text(side_x + 28, cy + 35, cm, 9, DIM)

    # 3. Related news
    s.rect(side_x, dy + 482, side_w, 240, PANEL, stroke=LINE)
    s.text(side_x + 20, dy + 510, "RELATED://FEED", 9.5, ACID, 700, ls=1.5)
    s.text(side_x + 20, dy + 536, "ПОХОЖИЕ МАТЕРИАЛЫ", 16, INK, 700, font=FONT_DISPLAY)

    related = [
        ("В стране выросло число заявок на социальную ипотеку", "ТАСС · 14 ч назад"),
        ("Художники представили проект о городской среде", "РБК · 15 ч назад"),
        ("ЦБ сохранил ключевую ставку и указал на замедление", "Ведомости · 5 ч назад"),
    ]
    for i, (rt, rm) in enumerate(related):
        ry = dy + 556 + i * 56
        s.text(side_x + 20, ry + 18, rt[:34] + "…", 11, INK, 600)
        s.text(side_x + 20, ry + 36, rm, 9.5, DIM)
        if i < 2:
            s.line(side_x + 20, ry + 46, side_x + side_w - 20, ry + 46, LINE)

    footer(s, 1260)
    return s.save("03_news_detail.svg")


# ---------------------------------------------------------------------------
# 04 — Auth Frame
# ---------------------------------------------------------------------------
def frame_auth():
    s = SVG(W, 1060, VOID)
    navbar(s, "home", "guest")

    ay = 110
    aw = 1000
    ax = (W - aw) // 2
    ah = 760

    # 2-column container
    s.rect(ax, ay, aw, ah, PANEL, stroke=LINE2)

    # Left Column: Brand & Security
    lw = 460
    s.rect(ax, ay, lw, ah, "#0A0A0A", stroke=LINE2)
    s.rect(ax, ay, lw, ah, "url(#dither)")

    logo(s, ax + 36, ay + 40, 36)
    s.text(ax + 36, ay + 120, "AUTH://GATEWAY", 10.5, ACID, 700, ls=2.0, font=FONT_PIXEL)
    s.glitch_heading(ax + 36, ay + 172, "ВОЙДИТЕ В СИСТЕМУ", size=36, fill=INK)

    s.lines(
        ax + 36,
        ay + 214,
        wrap("Персональная лента, синхронизация закладок, история чтения и доступ к ИИ-саммари.", lw - 72, 12),
        12,
        20,
        FOG,
    )

    perks = [
        "Лента без дублей и информационного шума",
        "Гибкие фильтры по темам, регионам и языкам",
        "Синхронизация закладок между устройствами",
        "ИИ-саммари и экспорт данных на Premium",
    ]
    for i, p in enumerate(perks):
        py = ay + 290 + i * 34
        s.rect(ax + 36, py - 12, 18, 18, "rgba(213,255,50,0.1)", stroke="rgba(213,255,50,0.4)")
        icon(s, "check", ax + 38, py - 10, 14, ACID)
        s.text(ax + 64, py + 2, p, 11, INK, 500)

    # ASCII Face
    ascii_face = (
        "        ▄▄▄▄▄▄▄▄▄▄▄\n"
        "      ▄█▀          ▀█▄\n"
        "     ██   ◢██    ██◣   ██\n"
        "     ██   ◢██    ██◣   ██\n"
        "      ▀█▄    ▀▀▀▀    ▄█▀\n"
        "        ▀▀█▄▄    ▄▄█▀▀\n"
        "           ▀▀▀▀▀▀▀▀\n"
        "       identity://required"
    )
    s.ascii_block(ax + 80, ay + 450, ascii_face, 10, ACID, 0.6)

    s.text(ax + 36, ay + ah - 36, "● ПАРОЛИ ХРАНЯТСЯ В ВИДЕ PBKDF2-ХЭША", 9.5, DIM, 700, ls=1.0)

    # Right Column: Login & Register Form
    rw = aw - lw
    rx = ax + lw

    # Mode tabs: Вход / Регистрация
    s.rect(rx + 36, ay + 36, rw - 72, 40, PANEL2, stroke=LINE2)
    s.rect(rx + 36, ay + 36, (rw - 72) // 2, 40, ACID)
    s.text(rx + 36 + (rw - 72) // 4, ay + 61, "■ ВХОД В АККАУНТ", 10.5, BLACK, 700, "middle", ls=1.2)
    s.text(rx + 36 + (rw - 72) * 3 // 4, ay + 61, "□ РЕГИСТРАЦИЯ", 10.5, FOG, 600, "middle", ls=1.2)

    s.text(rx + 36, ay + 116, "С ВОЗВРАЩЕНИЕМ", 26, INK, 700, font=FONT_DISPLAY)
    s.text(rx + 36, ay + 138, "login:_ войдите, чтобы продолжить чтение с персональной лентой.", 10.5, FOG)

    # Email field
    s.text(rx + 36, ay + 176, "EMAIL", 9.5, DIM, 700, ls=1.5)
    s.rect(rx + 36, ay + 188, rw - 72, 42, PANEL2, stroke=LINE2)
    icon(s, "mail", rx + 48, ay + 200, 16, ACID)
    s.text(rx + 76, ay + 214, "user@pulsenews.local", 11.5, INK)

    # Password field
    s.text(rx + 36, ay + 252, "ПАРОЛЬ", 9.5, DIM, 700, ls=1.5)
    s.rect(rx + 36, ay + 264, rw - 72, 42, PANEL2, stroke=LINE2)
    icon(s, "lock", rx + 48, ay + 276, 16, ACID)
    s.text(rx + 76, ay + 290, "••••••••••••", 11.5, INK)

    # Submit button
    button(s, rx + 36, ay + 330, rw - 72, 44, "Войти в аккаунт →", "primary", 11, brutal_shadow=True)

    # Demo accounts section
    s.line(rx + 36, ay + 410, rx + rw - 36, ay + 410, LINE2)
    s.text(rx + rw // 2, ay + 406, "DEMO_ACCESS", 9.5, DIM, 700, "middle", ls=1.5)

    demo_accs = [
        ("Пользователь", "user@pulsenews.local"),
        ("Premium", "premium@pulsenews.local"),
        ("Админ", "admin@pulsenews.local"),
    ]
    for i, (dl, de) in enumerate(demo_accs):
        col_d = i % 2
        row_d = i // 2
        bx = rx + 36 + col_d * ((rw - 72 - 12) // 2 + 12)
        by = ay + 434 + row_d * 48
        bw = (rw - 72 - 12) // 2
        s.rect(bx, by, bw, 40, PANEL2, stroke=LINE2)
        s.text(bx + 12, by + 24, f"> {dl}", 11, INK, 600)
        s.text(bx + bw - 12, by + 24, "LOGIN", 9, ACID, 700, "end")

    s.text(rx + rw // 2, ay + 550, "демо-пароли: Demo123! и Admin123! для администратора", 9.5, DIM, 500, "middle")

    footer(s, 920)
    return s.save("04_auth.svg")


# ---------------------------------------------------------------------------
# 05 — Bookmarks Frame
# ---------------------------------------------------------------------------
def frame_bookmarks():
    s = SVG(W, 1380, VOID)
    navbar(s, "bookmarks", "user")

    by = 104
    # PageHeader
    s.text(M, by + 22, "[ ЛИЧНАЯ КОЛЛЕКЦИЯ ]", 10.5, ACID, 700, ls=2.0)
    s.glitch_heading(M, by + 64, "ИЗБРАННОЕ", size=42, fill=INK)
    s.lines(M, by + 94, wrap("6 материалов сохранено. Закладки синхронизируются между устройствами в вашем профиле.", 720, 12), 12, 18, FOG)

    # Export buttons on right
    button(s, M + CW - 210, by + 40, 100, 38, "CSV", "secondary", 10, "download")
    button(s, M + CW - 100, by + 40, 100, 38, "JSON", "secondary", 10, "download")

    # Premium notice
    s.rect(M, by + 128, CW, 42, PANEL2, stroke="rgba(213,255,50,0.5)")
    icon(s, "sparkles", M + 16, by + 140, 18, ACID)
    s.text(M + 44, by + 154, "экспорт закладок в CSV/JSON доступен на тарифах Premium и Admin.", 11, INK)
    badge(s, M + CW - 120, by + 138, "тариф: user", "brand", size=9, h=20)

    # Bookmarked cards grid
    gy = by + 196
    cards = [
        ("Технологии", "Код Дурова", "2 ч назад", "РОССИЙСКИЕ РАЗРАБОТЧИКИ ПРЕДСТАВИЛИ ПЛАТФОРМУ ОБУЧЕНИЯ", "Отраслевые эксперты отмечают переход к промышленной эксплуатации решений.", ["ИИ", "Нейросети"], "1 240", True),
        ("Экономика", "Ведомости", "5 ч назад", "ЦБ СОХРАНИЛ КЛЮЧЕВУЮ СТАВКУ И ОТМЕТИЛ ЗАМЕДЛЕНИЕ ИНФЛЯЦИИ", "Участники рынка связывают динамику с изменением денежно-кредитной политики.", ["Финансы", "Рынки"], "1 780", True),
        ("Наука", "Наука и жизнь", "8 ч назад", "УЧЁНЫЕ ОБНАРУЖИЛИ НОВЫЙ ВИД МИКРООРГАНИЗМОВ В АРКТИКЕ", "Результаты исследования прошли проверку и будут представлены на профильной конференции.", ["Космос", "Климат"], "940", True),
        ("Культура", "РБК", "11 ч назад", "В ТРЕТЬЯКОВСКОЙ ГАЛЕРЕЕ ОТКРЫЛАСЬ ВЫСТАВКА ИСКУССТВА", "Организаторы рассчитывают, что проект привлечёт как постоянную аудиторию.", ["Кино", "Музыка"], "1 120", True),
        ("Общество", "ТАСС", "14 ч назад", "В СТРАНЕ ВЫРОСЛО ЧИСЛО ЗАЯВОК НА СОЦИАЛЬНУЮ ИПОТЕКУ", "Городские службы и общественные организации координируют работу.", ["Города", "Финансы"], "2 500", True),
        ("Политика", "Коммерсантъ", "7 ч назад", "ПРАВИТЕЛЬСТВО УТВЕРДИЛО НОВЫЙ ПАКЕТ ПРОЕКТОВ", "Инициатива затрагивает интересы бизнеса, регионов и партнёров.", ["Города", "Транспорт"], "1 430", True),
    ]
    card_w = (CW - 32) // 3
    card_h = 280
    for i, c in enumerate(cards):
        col_idx = i % 3
        row_idx = i // 3
        cx = M + col_idx * (card_w + 16)
        cy = gy + row_idx * (card_h + 16)
        news_card(s, cx, cy, card_w, card_h, *c)

    # Footer note
    fy = gy + 2 * (card_h + 16) + 30
    s.text(W // 2, fy, "● ВСЕГО СОХРАНЕНО: 6 / 1000 · STORAGE_OK", 10.5, DIM, 600, "middle", ls=1.5)

    footer(s, fy + 50)
    return s.save("05_bookmarks.svg")


# ---------------------------------------------------------------------------
# 06 — Profile Frame
# ---------------------------------------------------------------------------
def frame_profile():
    s = SVG(W, 1560, VOID)
    navbar(s, "profile", "user")

    py = 104
    # PageHeader
    s.text(M, py + 22, "[ ЛИЧНЫЙ КАБИНЕТ ]", 10.5, ACID, 700, ls=2.0)
    s.glitch_heading(M, py + 64, "ПРОФИЛЬ И ИНТЕРЕСЫ", size=40, fill=INK)
    s.lines(M, py + 94, wrap("Настройте любимые теги и скрытые источники — персональная лента и рекомендации подстроятся автоматически.", 700, 12), 12, 18, FOG)
    badge(s, M + CW - 170, py + 40, "[USR] Пользователь", "brand", size=9.5, h=24)

    # 2 columns layout
    left_w = 760
    right_x = M + left_w + 32
    right_w = CW - left_w - 32

    # Left Column: Interests
    ly = py + 130

    # 1. Tags
    s.rect(M, ly, left_w, 200, PANEL, stroke=LINE)
    s.text(M + 24, ly + 28, "PREFS://TAGS", 10, ACID, 700, ls=1.8)
    s.text(M + 24, ly + 52, "ЛЮБИМЫЕ ТЕГИ", 18, INK, 700, font=FONT_DISPLAY)
    s.text(M + 24, ly + 70, "До 50 активных тегов для персонального ранжирования.", 10.5, FOG)
    s.text(M + left_w - 24, ly + 52, "4 / 50", 11, ACID, 700, "end")

    tags_list = [("ИИ", True), ("Нейросети", True), ("Стартапы", True), ("Космос", True), ("Экономика", False), ("Политика", False), ("Кино", False), ("Музыка", False), ("Финансы", False), ("Авто", False), ("Наука", False), ("Биотех", False)]
    tx = M + 24
    ty = ly + 96
    for t_name, is_sel in tags_list:
        if tx > M + left_w - 110:
            tx = M + 24
            ty += 34
        tx += chip(s, tx, ty, f"#{t_name}", active=is_sel, size=10.5) + 8

    # 2. Muted Sources (Categories section removed)
    my = ly + 234
    s.rect(M, my, left_w, 180, PANEL, stroke=LINE)
    s.text(M + 24, my + 28, "PREFS://MUTE_SOURCES", 10, ACID, 700, ls=1.8)
    s.text(M + 24, my + 52, "СКРЫТЫЕ ИСТОЧНИКИ", 18, INK, 700, font=FONT_DISPLAY)
    s.text(M + 24, my + 70, "Материалы этих источников не будут появляться в ленте.", 10.5, FOG)

    sources = [("РБК", "онлайн-издание", False), ("Код Дурова", "telegram", False), ("ТАСС", "информагентство", False), ("ЖёлтаяПресса.ру", "сайт", True)]
    for i, (sn, st, sm) in enumerate(sources):
        col_s = i % 2
        row_s = i // 2
        sx = M + 24 + col_s * ((left_w - 48 - 12) // 2 + 12)
        sy = my + 92 + row_s * 42
        sw = (left_w - 48 - 12) // 2
        bg = "rgba(255,71,71,0.1)" if sm else PANEL2
        border = "rgba(255,71,71,0.6)" if sm else LINE2
        s.rect(sx, sy, sw, 34, bg, stroke=border)
        s.text(sx + 14, sy + 21, sn, 11, INK, 600)
        s.text(sx + 130, sy + 21, st, 9, DIM)
        s.text(sx + sw - 14, sy + 21, "[СКРЫТ]" if sm else "[АКТИВЕН]", 9.5, DANGER if sm else DIM, 700, "end")

    # Save button
    button(s, M + left_w - 220, my + 214, 220, 44, "Сохранить настройки →", "primary", 11, brutal_shadow=True)

    # Right Column: Account & Security
    # 1. Account info
    s.rect(right_x, ly, right_w, 200, PANEL, stroke=LINE)
    s.text(right_x + 20, ly + 28, "USER://ACCOUNT", 10, ACID, 700, ls=1.8)
    s.text(right_x + 20, ly + 52, "УЧЁТНАЯ ЗАПИСЬ", 18, INK, 700, font=FONT_DISPLAY)
    acc_rows = [("EMAIL", "user@pulsenews.local"), ("РОЛЬ", "Пользователь [USR]"), ("ТАРИФ", "Базовый"), ("РЕГИСТРАЦИЯ", "05.10.2026")]
    for i, (k, v) in enumerate(acc_rows):
        ry = ly + 82 + i * 28
        s.text(right_x + 20, ry + 14, k, 9.5, DIM, 700, ls=1.0)
        s.text(right_x + right_w - 20, ry + 14, v, 10.5, INK, 600, "end")

    # 2. Change password
    s.rect(right_x, ly + 224, right_w, 220, PANEL, stroke=LINE)
    s.text(right_x + 20, ly + 252, "SEC://PASSWORD", 10, ACID, 700, ls=1.8)
    s.text(right_x + 20, ly + 276, "БЕЗОПАСНОСТЬ", 18, INK, 700, font=FONT_DISPLAY)
    s.rect(right_x + 20, ly + 296, right_w - 40, 36, PANEL2, stroke=LINE2)
    s.text(right_x + 32, ly + 319, "Текущий пароль", 10.5, DIM)
    s.rect(right_x + 20, ly + 340, right_w - 40, 36, PANEL2, stroke=LINE2)
    s.text(right_x + 32, ly + 363, "Новый пароль (8+ символов)", 10.5, DIM)
    button(s, right_x + 20, ly + 386, right_w - 40, 38, "Изменить пароль", "secondary", 10.5, "lock")

    # 3. Active sessions
    s.rect(right_x, ly + 468, right_w, 200, PANEL, stroke=LINE)
    s.text(right_x + 20, ly + 496, "SEC://SESSIONS", 10, ACID, 700, ls=1.8)
    s.text(right_x + 20, ly + 520, "АКТИВНЫЕ СЕССИИ", 18, INK, 700, font=FONT_DISPLAY)

    sessions = [("Chrome on Windows 11", "сегодня в 20:46 · ТЕКУЩАЯ"), ("Edge on Windows 11", "вчера в 17:22")]
    for i, (dev, dt) in enumerate(sessions):
        sy = ly + 544 + i * 54
        s.rect(right_x + 20, sy, right_w - 40, 46, PANEL2, stroke=LINE)
        s.text(right_x + 32, sy + 20, dev, 11, INK, 600)
        s.text(right_x + 32, sy + 36, dt, 9, DIM)
        icon(s, "trash", right_x + right_w - 48, sy + 14, 15, DANGER if i > 0 else DIM)

    footer(s, 1100)
    return s.save("06_profile.svg")


# ---------------------------------------------------------------------------
# 07 — Admin Frame
# ---------------------------------------------------------------------------
def frame_admin():
    s = SVG(W, 1440, VOID)
    navbar(s, "admin", "admin")

    ay = 104
    # PageHeader
    s.text(M, ay + 22, "[ СЛУЖЕБНЫЙ РАЗДЕЛ ]", 10.5, ACID, 700, ls=2.0)
    s.glitch_heading(M, ay + 64, "ПАНЕЛЬ УПРАВЛЕНИЯ", size=40, fill=INK)
    s.lines(M, ay + 94, wrap("Управление источниками, запуск парсеров, состояние системы и учетные записи. Доступ root/admin.", 760, 12), 12, 18, FOG)
    button(s, M + CW - 210, ay + 42, 210, 42, "Запустить парсинг", "primary", 10.5, "refresh", brutal_shadow=True)

    # 6 Stat Cards
    metrics = [
        ("01", "111", "Новостей", "+14 за сегодня"),
        ("02", "8", "Источников", "все активны"),
        ("03", "4", "Пользователя", "все роли"),
        ("04", "14 200", "Просмотров", "суммарно"),
        ("05", "24", "Тега", "популярные темы"),
        ("06", "18", "Закладок", "в базе данных"),
    ]
    card_w = (CW - 5 * 12) // 6
    for i, m in enumerate(metrics):
        metric_card(s, M + i * (card_w + 12), ay + 130, card_w, *m, h=96)

    # Tabs: Источники / Пользователи / Состояние системы
    ty = ay + 246
    tabs = [("sources", "Источники (8)"), ("users", "Пользователи (4)"), ("tags", "Теги (24)"), ("health", "Состояние парсеров")]
    tx = M
    for i, (tid, tlabel) in enumerate(tabs):
        is_act = i == 0
        tw = len(tlabel) * 8 + 40
        s.rect(tx, ty, tw, 36, ACID if is_act else PANEL2, stroke=ACID if is_act else LINE2)
        s.text(tx + tw // 2, ty + 23, tlabel.upper(), 10.5, BLACK if is_act else FOG, 700, "middle", ls=1.0)
        tx += tw + 8

    # Main Sources Table
    table_y = ty + 52
    table_w = 840
    s.rect(M, table_y, table_w, 420, TERMINAL, stroke=LINE2)
    terminal_head(s, M, table_y, table_w, "sources://registry", "8 источников в работе")

    # Table Header
    th_y = table_y + 34
    s.rect(M, th_y, table_w, 32, PANEL2, stroke=LINE)
    cols = [("ИСТОЧНИК", 16), ("ТИП", 220), ("ЧАСТОТА", 320), ("СТАТУС", 430), ("ПОСЛЕДНИЙ ПАРСИНГ", 550), ("ДЕЙСТВИЯ", table_w - 30)]
    for c_title, c_pos in cols:
        align = "end" if c_title == "ДЕЙСТВИЯ" else "start"
        s.text(M + c_pos, th_y + 20, c_title, 9, DIM, 700, align, ls=1.2)

    # Table rows
    sources_data = [
        ("РБК", "web", "60 мин", "active", "5 мин назад (новых: 4)"),
        ("Код Дурова", "telegram", "30 мин", "active", "12 мин назад (новых: 2)"),
        ("ТАСС", "web", "30 мин", "active", "18 мин назад (новых: 6)"),
        ("Ведомости", "web", "60 мин", "active", "25 мин назад (новых: 1)"),
        ("Хабр", "web", "120 мин", "active", "40 мин назад (новых: 3)"),
        ("Коммерсантъ", "web", "60 мин", "active", "50 мин назад (новых: 0)"),
    ]
    for i, (s_name, s_type, s_freq, s_status, s_last) in enumerate(sources_data):
        ry = th_y + 32 + i * 56
        s.line(M, ry, M + table_w, ry, LINE)
        s.text(M + 16, ry + 24, s_name, 11.5, INK, 700)
        s.text(M + 16, ry + 42, f"scope: federal · rating: 85%", 9, DIM)
        badge(s, M + 220, ry + 16, s_type, "slate", size=8.5, h=20)
        s.text(M + 320, ry + 30, s_freq, 10.5, FOG)
        badge(s, M + 430, ry + 16, "АКТИВЕН", "brand", size=8.5, h=20)
        s.text(M + 550, ry + 30, s_last, 10, FOG)

        # Action icons
        icon(s, "refresh", M + table_w - 74, ry + 18, 16, ACID)
        icon(s, "pause", M + table_w - 46, ry + 18, 16, WARN)
        icon(s, "trash", M + table_w - 18, ry + 18, 16, DANGER)

    # Right side: Add Source Form
    form_x = M + table_w + 24
    form_w = CW - table_w - 24
    s.rect(form_x, table_y, form_w, 420, PANEL, stroke=LINE2)
    terminal_head(s, form_x, table_y, form_w, "source://create", "+ new")
    s.text(form_x + 20, table_y + 64, "ДОБАВИТЬ ИСТОЧНИК", 16, INK, 700, font=FONT_DISPLAY)

    f_inputs = [("НАЗВАНИЕ", "Например: Интерфакс"), ("URL ЛЕНТЫ / RSS", "https://example.com/rss"), ("ТИП", "web / telegram"), ("ЧАСТОТА (МИНУТЫ)", "60")]
    for i, (fl, fp) in enumerate(f_inputs):
        fiy = table_y + 88 + i * 62
        s.text(form_x + 20, fiy + 12, fl, 9, DIM, 700, ls=1.2)
        s.rect(form_x + 20, fiy + 18, form_w - 40, 34, PANEL2, stroke=LINE2)
        s.text(form_x + 30, fiy + 40, fp, 10.5, DIM)

    button(s, form_x + 20, table_y + 350, form_w - 40, 42, "Добавить источник", "primary", 10.5, "plus", brutal_shadow=True)

    footer(s, 1140)
    return s.save("07_admin.svg")


# ---------------------------------------------------------------------------
# 09 — Mobile Home Frame (390 px)
# ---------------------------------------------------------------------------
def frame_mobile_home():
    MW = 390
    s = SVG(MW, 2320, VOID)

    # Top Ticker
    ticker_bar(s, 0, ["PULSENEWS//FEED", "LIVE", "SIGNAL_OK"], MW)

    # Mobile Header
    s.rect(0, 26, MW, 54, PANEL, stroke=LINE2)
    logo(s, 16, 35, 34, subtitle=False)
    icon(s, "search", MW - 84, 43, 20, ACID)
    icon(s, "menu", MW - 44, 43, 22, INK)

    # Mobile Hero
    hy = 92
    hh = 320
    s.rect(12, hy, MW - 24, hh, PANEL, stroke=LINE2)
    s.rect(12, hy, MW - 24, hh, "url(#dither)")

    s.rect(24, hy + 18, 90, 20, ACID)
    s.text(28, hy + 32, "ПУЛЬС ДНЯ", 9, BLACK, 800, ls=1.2)
    s.text(MW - 32, hy + 32, "REC ●", 9.5, ACID, 700, "end", font=FONT_PIXEL)

    s.glitch_heading(24, hy + 86, "НОВОСТИ БЕЗ ШУМА.", size=28, fill=INK)
    s.add(
        f'<text x="{24}" y="{hy + 118}" font-family="{FONT_DISPLAY}" font-size="20" font-weight="700" '
        f'fill="transparent" stroke="rgba(213,255,50,0.5)" stroke-width="1">ТОЛЬКО ТО, ЧТО ВАЖНО ВАМ</text>'
    )
    s.lines(
        24,
        hy + 152,
        wrap("Собираем материалы из 8 источников, убираем дубли и классифицируем по темам.", MW - 48, 11),
        11,
        18,
        FOG,
    )

    button(s, 24, hy + 208, MW - 48, 40, "Создать аккаунт →", "primary", 10.5, brutal_shadow=True)

    # 3 mini stats in hero
    s.line(12, hy + 264, MW - 12, hy + 264, LINE2)
    stats_m = [("111", "МАТЕРИАЛОВ"), ("15", "ТЕГОВ"), ("8", "ИСТОЧНИКОВ")]
    for i, (mv, ml) in enumerate(stats_m):
        mx = 24 + i * 116
        s.text(mx, hy + 288, mv, 18, ACID, 700, font=FONT_DISPLAY)
        s.text(mx, hy + 304, ml, 8, DIM, 700, ls=1.0)

    # Mobile tabs
    ty = hy + hh + 16
    tabs_m = ["Все", "Рекомендации"]
    tx = 12
    for i, tm in enumerate(tabs_m):
        tw = len(tm) * 8 + 22
        is_act = i == 0
        s.rect(tx, ty, tw, 30, ACID if is_act else PANEL2, stroke=ACID if is_act else LINE2)
        s.text(tx + tw // 2, ty + 19, tm.upper(), 9.5, BLACK if is_act else FOG, 700, "middle")
        tx += tw + 6

    # Mobile Filter Bar toggle
    fy = ty + 42
    s.rect(12, fy, MW - 24, 38, TERMINAL, stroke=LINE2)
    icon(s, "sliders", 24, fy + 11, 16, ACID)
    s.text(48, fy + 24, "ФИЛЬТРЫ ЛЕНТЫ", 10, INK, 700, ls=1.0)
    badge(s, MW - 76, fy + 10, "filter:0", "brand", size=8, h=18)

    # Stacked News Cards on Mobile
    cy = fy + 50
    m_cards = [
        ("Технологии", "Код Дурова", "2 ч", "РОССИЙСКИЕ РАЗРАБОТЧИКИ ПРЕДСТАВИЛИ ПЛАТФОРМУ НЕЙРОСЕТЕЙ", "Отраслевые эксперты отмечают переход к промышленной эксплуатации решений.", ["ИИ", "Нейросети"], "1.2k"),
        ("Экономика", "Ведомости", "5 ч", "ЦБ СОХРАНИЛ КЛЮЧЕВУЮ СТАВКУ И ОТМЕТИЛ ЗАМЕДЛЕНИЕ", "Динамика связана с изменением денежно-кредитной политики и спроса.", ["Финансы", "Рынки"], "1.7k"),
        ("Наука", "Наука и жизнь", "8 ч", "УЧЁНЫЕ ОБНАРУЖИЛИ НОВЫЙ ВИД МИКРООРГАНИЗМОВ В АРКТИКЕ", "Результаты исследования прошли первичную проверку.", ["Космос", "Климат"], "940"),
        ("Общество", "ТАСС", "14 ч", "В СТРАНЕ ВЫРОСЛО ЧИСЛО ЗАЯВОК НА СОЦИАЛЬНУЮ ИПОТЕКУ", "Городские службы координируют работу с общественными организациями.", ["Города", "Финансы"], "2.5k"),
        ("Культура", "РБК", "11 ч назад", "В ТРЕТЬЯКОВСКОЙ ГАЛЕРЕЕ ОТКРЫЛАСЬ ВЫСТАВКА ИСКУССТВА", "Организаторы рассчитывают привлечь как молодёжную, так и взрослую публику.", ["Кино", "Музыка"], "1.1k"),
    ]
    card_h = 270
    for i, mc in enumerate(m_cards):
        news_card(s, 12, cy + i * (card_h + 12), MW - 24, card_h, *mc)

    # Pagination
    py = cy + len(m_cards) * (card_h + 12) + 16
    button(s, 24, py, MW - 48, 42, "Показать ещё новости", "secondary", 10.5)

    # Mobile Footer
    my_foot = py + 64
    s.rect(0, my_foot, MW, 240, PANEL, stroke=LINE2)
    logo(s, 20, my_foot + 24, 32, subtitle=False)
    s.text(20, my_foot + 74, "PULSENEWS // MOBILE", 12, ACID, 700, font=FONT_DISPLAY)
    s.lines(20, my_foot + 96, wrap("Агрегатор новостей. Собираем сигнал, убираем шум.", MW - 40, 11), 11, 16, FOG)

    ascii_mobile = "+------------------+\n| PULSE//MOBILE    |\n| status : OK      |\n+------------------+"
    s.ascii_block(20, my_foot + 140, ascii_mobile, 9, ACID, 0.7)
    s.text(20, my_foot + 214, "MVP_ВЕРСИЯ · 2026 · УЧЕБНЫЙ_ПРОЕКТ", 8.5, DIM, 600, ls=1.0)

    return s.save("09_mobile_home.svg")


# ---------------------------------------------------------------------------
# 10 — Mobile News Frame (390 px)
# ---------------------------------------------------------------------------
def frame_mobile_news():
    MW = 390
    s = SVG(MW, 1680, VOID)

    ticker_bar(s, 0, ["PULSENEWS//FEED", "NEWS_DETAIL", "DOC:42"], MW)

    # Header
    s.rect(0, 26, MW, 54, PANEL, stroke=LINE2)
    logo(s, 16, 35, 34, subtitle=False)
    icon(s, "share", MW - 84, 43, 20, ACID)
    icon(s, "menu", MW - 44, 43, 22, INK)

    dy = 96
    # Back
    s.text(16, dy + 16, "<< НАЗАД", 10, ACID, 700, ls=1.2)

    # Meta
    badge(s, 16, dy + 34, "#НЕЙРОСЕТИ", "brand", size=9, h=20)
    s.text(120, dy + 48, "КОД ДУРОВА", 10, INK, 700)
    s.text(MW - 16, dy + 48, "2 ч назад", 9.5, DIM, 500, "end")

    # Title
    s.glitch_heading(16, dy + 92, "РОССИЙСКИЕ РАЗРАБОТЧИКИ", size=24, fill=INK)
    s.glitch_heading(16, dy + 122, "ПРЕДСТАВИЛИ ПЛАТФОРМУ НЕЙРОСЕТЕЙ", size=24, fill=INK)

    # Stats
    s.line(16, dy + 146, MW - 16, dy + 146, LINE2)
    s.text(16, dy + 164, "128 просмотров · 2 мин чтения · RU", 10, DIM)
    s.line(16, dy + 176, MW - 16, dy + 176, LINE2)

    # Action buttons
    button(s, 16, dy + 190, (MW - 40) // 2, 38, "В закладки", "primary", 10, "bookmark", brutal_shadow=True)
    button(s, 16 + (MW - 40) // 2 + 8, dy + 190, (MW - 40) // 2, 38, "Поделиться", "secondary", 10, "share")

    # Article prose (AI Summary removed)
    py = dy + 246
    paragraphs = [
        "Отраслевые эксперты отмечают, что рынок переходит от экспериментов к промышленной эксплуатации решений. Новая платформа позволяет гибко масштабировать ресурсы.",
        "Проект реализуется в несколько этапов. На первом этапе запущены пилотные площадки в четырёх хабах. Объём инвестиций оценивается в несколько миллиардов рублей.",
        "Ключевое значение имеет поддержка открытых стандартов и совместимость с популярными библиотеками. В ближайшие месяцы команда откроет SDK.",
    ]
    for p in paragraphs:
        p_lines = wrap(p, MW - 32, 12, 400)
        s.lines(16, py, p_lines, 12, 20, INK, 400)
        py += len(p_lines) * 20 + 16

    # Direct source banner
    s.rect(16, py, MW - 32, 74, ACID, stroke=ACID)
    s.text(28, py + 28, "ЧИТАТЬ НА КОД ДУРОВА", 14, BLACK, 700, font=FONT_DISPLAY)
    s.text(28, py + 46, "прямая ссылка на первоисточник", 9.5, BLACK, 700)
    button(s, MW - 130, py + 18, 100, 38, "Перейти →", "secondary", 10, brutal_shadow=False)

    # Similar
    sy = py + 92
    s.text(16, sy + 18, "ПОХОЖИЕ МАТЕРИАЛЫ", 12, ACID, 700, font=FONT_DISPLAY)
    news_card(
        s,
        16,
        sy + 30,
        MW - 32,
        250,
        "Общество",
        "ТАСС",
        "14 ч назад",
        "В СТРАНЕ ВЫРОСЛО ЧИСЛО ЗАЯВОК НА СОЦИАЛЬНУЮ ИПОТЕКУ",
        "Городские службы координируют работу с организациями.",
        ["Города", "Финансы"],
        "2 500",
    )

    # Mobile Footer
    my_foot = sy + 300
    s.rect(0, my_foot, MW, 180, PANEL, stroke=LINE2)
    logo(s, 20, my_foot + 24, 30, subtitle=False)
    s.text(20, my_foot + 74, "PULSENEWS // TRANSMISSION_COMPLETE", 10, ACID, 700, font=FONT_DISPLAY)
    s.text(20, my_foot + 104, "все материалы принадлежат их правообладателям", 9, DIM)
    s.text(20, my_foot + 130, "[EOF] · 传输完成", 9.5, ACID, 700)

    return s.save("10_mobile_news.svg")


# ---------------------------------------------------------------------------
# 11 — States Frame
# ---------------------------------------------------------------------------
def frame_states():
    s = SVG(W, 1240, VOID)

    # Header
    s.text(M, 70, "PULSENEWS // SYSTEM STATES", 10.5, ACID, 700, ls=2.0)
    s.glitch_heading(M, 114, "СИСТЕМНЫЕ СОСТОЯНИЯ И ИСКЛЮЧЕНИЯ", size=40, fill=INK)
    s.lines(M, 146, wrap("Четыре обязательных состояния: 403 Forbidden, 404 Route Not Found, Empty Response и Brutalist Skeleton Loading.", 820, 13), 13, 21, FOG)

    # 2x2 Panels Grid
    pw = 580
    ph = 430

    # Panel 1: 403 Forbidden (Top Left)
    p1_x = M
    p1_y = 190
    s.rect(p1_x, p1_y, pw, ph, PANEL, stroke=LINE2)
    terminal_head(s, p1_x, p1_y, pw, "err://permission_denied", "status:403")

    ascii_skull = (
        "          ▄▄▄▄▄▄▄▄▄▄\n"
        "       ▄██▀        ▀██▄\n"
        "      ██   ◢██  ██◣   ██\n"
        "      ██   ◢██  ██◣   ██\n"
        "      ██       ██       ██\n"
        "       ▀██▄  ▀▀▀▀▀▀  ▄██▀\n"
        "         ▀▀█▄▄▄▄▄▄▄█▀▀\n"
        "           ██▀▀▀▀██\n"
        "         access_denied"
    )
    s.ascii_block(p1_x + 200, p1_y + 48, ascii_skull, 9.5, DANGER, 0.8)

    s.add(
        f'<text x="{p1_x + pw // 2}" y="{p1_y + 224}" font-family="{FONT_DISPLAY}" font-size="64" font-weight="700" '
        f'fill="transparent" stroke="rgba(255,71,71,0.6)" stroke-width="2" text-anchor="middle">403</text>'
    )
    s.text(p1_x + pw // 2, p1_y + 264, "ДОСТУП ЗАПРЕЩЁН", 22, INK, 700, "middle", font=FONT_DISPLAY)
    s.lines(
        p1_x + 40,
        p1_y + 296,
        wrap("Для этого раздела нужны права администратора. Вернитесь в ленту или войдите под другой учётной записью.", pw - 80, 11),
        11,
        18,
        FOG,
        anchor="start",
    )
    button(s, p1_x + 120, p1_y + 356, 160, 42, "В ленту новостей", "primary", 10.5, "lock", brutal_shadow=True)
    button(s, p1_x + 300, p1_y + 356, 160, 42, "Мой профиль", "secondary", 10.5)

    # Panel 2: 404 Route Not Found (Top Right)
    p2_x = M + pw + 40
    p2_y = 190
    s.rect(p2_x, p2_y, pw, ph, PANEL, stroke=LINE2)
    terminal_head(s, p2_x, p2_y, pw, "err://route_not_found", "status:404")

    ascii_ghost = (
        "          ▄▄▄▄▄▄▄▄▄▄▄\n"
        "        ▄█▀          ▀█▄\n"
        "       ██  ◢██    ██◣  ██\n"
        "       ██   ▀▀      ▀▀  ██\n"
        "      ▄██    ▀▄▄▄▄▄▀    ██▄\n"
        "      ██▄▄▄▄▄▄▄▄▄▄▄▄▄▄██\n"
        "      ██ ▀ ▀ ▀ ▀ ▀ ▀ ▀ ██\n"
        "       ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀\n"
        "       page_not_found_404"
    )
    s.ascii_block(p2_x + 190, p2_y + 48, ascii_ghost, 9.5, ACID, 0.8)

    s.add(
        f'<text x="{p2_x + pw // 2}" y="{p2_y + 224}" font-family="{FONT_DISPLAY}" font-size="64" font-weight="700" '
        f'fill="transparent" stroke="rgba(213,255,50,0.5)" stroke-width="2" text-anchor="middle">404</text>'
    )
    s.text(p2_x + pw // 2, p2_y + 264, "СТРАНИЦА НЕ НАЙДЕНА", 22, INK, 700, "middle", font=FONT_DISPLAY)
    s.lines(
        p2_x + 40,
        p2_y + 296,
        wrap("Возможно, ссылка устарела или материал был удалён из первоисточника. Попробуйте вернуться в ленту новостей.", pw - 80, 11),
        11,
        18,
        FOG,
        anchor="start",
    )
    button(s, p2_x + (pw - 220) // 2, p2_y + 356, 220, 42, "Вернуться на главную →", "primary", 10.5, brutal_shadow=True)

    # Panel 3: Empty State (Bottom Left)
    p3_x = M
    p3_y = 190 + ph + 30
    s.rect(p3_x, p3_y, pw, ph, PANEL, stroke=LINE2)
    terminal_head(s, p3_x, p3_y, pw, "err://empty_response", "count:0")

    ascii_null = (
        "  ┌────────────────────────┐\n"
        "  │  ░▒▓ NO DATA FOUND ▓▒░ │\n"
        "  │                        │\n"
        "  │       ▄▄▄▄▄▄▄▄         │\n"
        "  │       █        █       │\n"
        "  │       █  ▄  ▄  █       │\n"
        "  │       █          █     │\n"
        "  │       █  ▀▀▀▀▀  █      │\n"
        "  │                        │\n"
        "  └────────────────────────┘"
    )
    s.ascii_block(p3_x + 160, p3_y + 48, ascii_null, 9.5, ACID, 0.8)

    s.text(p3_x + pw // 2, p3_y + 234, "ПОКА НИЧЕГО НЕ НАЙДЕНО", 22, INK, 700, "middle", font=FONT_DISPLAY)
    s.lines(
        p3_x + 40,
        p3_y + 266,
        wrap("По вашим фильтрам или запросу нет публикаций. Попробуйте сбросить параметры поиска или выбрать другой тег.", pw - 80, 11),
        11,
        18,
        FOG,
        anchor="start",
    )
    button(s, p3_x + (pw - 200) // 2, p3_y + 336, 200, 42, "Сбросить фильтры", "secondary", 10.5)

    # Panel 4: Skeleton Loading (Bottom Right)
    p4_x = M + pw + 40
    p4_y = 190 + ph + 30
    s.rect(p4_x, p4_y, pw, ph, PANEL, stroke=LINE2)
    terminal_head(s, p4_x, p4_y, pw, "stream://loading", "fetch_in_progress…")

    s.text(p4_x + 30, p4_y + 60, "ЗАГРУЗКА ЛЕНТЫ СИГНАЛА", 14, ACID, 700, font=FONT_DISPLAY)
    # Skeleton items with pinstripes
    for i in range(3):
        sy_sk = p4_y + 86 + i * 92
        s.rect(p4_x + 30, sy_sk, pw - 60, 80, PANEL2, stroke=LINE)
        s.rect(p4_x + 46, sy_sk + 16, 120, 14, "#1C1C1C")
        s.rect(p4_x + 46, sy_sk + 38, pw - 120, 14, "#1C1C1C")
        s.rect(p4_x + 46, sy_sk + 58, 200, 10, "#141414")

    s.text(p4_x + pw // 2, p4_y + 390, "● BUFFERING TRANSMISSION · RENDERING SHADOWS", 9.5, DIM, 600, "middle", ls=1.2)

    footer(s, 1120)
    return s.save("11_states.svg")


# ---------------------------------------------------------------------------
# 12 — Prototype Map Frame
# ---------------------------------------------------------------------------
def frame_prototype_map():
    s = SVG(1600, 1140, VOID)
    s.define(
        '<marker id="arrowAcid" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 0 L 10 5 L 0 10 z" fill="#D5FF32"/></marker>'
    )
    s.define(
        '<marker id="arrowDim" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">'
        '<path d="M 0 0 L 10 5 L 0 10 z" fill="#6A6A6A"/></marker>'
    )

    s.text(80, 70, "PULSENEWS // FLOW GRAPH", 10.5, ACID, 700, ls=2.0)
    s.glitch_heading(80, 114, "КАРТА ПРОТОТИПА (FIGMA FLOWS)", size=38, fill=INK)
    s.lines(
        80,
        146,
        wrap("Схема переходов интерактивного прототипа. В Figma настраивается через вкладку Prototype → Interactions → Navigate to.", 860, 12),
        12,
        19,
        FOG,
    )

    def node(x, y, w, h, title, subtitle, border_color=LINE2, accent_badge=None):
        s.rect(x, y, w, h, PANEL, stroke=border_color, sw=1.5)
        s.rect(x, y, 3, h, border_color if border_color != LINE2 else ACID)
        s.text(x + 16, y + 28, title.upper(), 13, INK, 700, font=FONT_DISPLAY)
        s.text(x + 16, y + 48, subtitle, 9.5, FOG)
        if accent_badge:
            badge(s, x + w - 90, y + 12, accent_badge, "brand", size=8, h=18)

    # Nodes
    home = (380, 310, 270, 94)
    auth = (80, 310, 230, 94)
    detail = (780, 180, 260, 94)
    bookmarks = (780, 500, 260, 94)
    profile = (380, 580, 250, 94)
    admin = (1200, 140, 240, 94)
    errors = (80, 720, 230, 94)
    modal = (780, 340, 260, 94)

    node(*home, "02 · Главная / Лента", "вкладки, фильтры, карточки", ACID, "START")
    node(*auth, "04 · Авторизация", "вход / регистрация / демо", "rgba(213,255,50,0.5)")
    node(*detail, "03 · Страница новости", "чтение, оригинал, шаринг", LINE2)
    node(*bookmarks, "05 · Закладки", "коллекция, экспорт CSV/JSON", LINE2)
    node(*profile, "06 · Профиль", "интересы, источники, пароль", LINE2)
    node(*admin, "07 · Админ-панель", "парсеры, источники, статистика", DANGER)
    node(*errors, "11 · Системные ошибки", "403, 404, empty, loading", DANGER)
    node(*modal, "13 · Share Modal", "overlay 85%, соцсети, копирование", "rgba(213,255,50,0.7)")

    def route(points, label=None, mx=None, my=None, is_acid=True):
        d = "M " + " L ".join(f"{x} {y}" for x, y in points)
        color = ACID if is_acid else DIM
        marker = "url(#arrowAcid)" if is_acid else "url(#arrowDim)"
        s.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="1.6" marker-end="{marker}"/>')
        if label:
            x_mid = mx if mx is not None else points[len(points) // 2][0]
            y_mid = my if my is not None else points[len(points) // 2][1]
            bw = len(label) * 6 + 18
            s.rect(x_mid - bw // 2, y_mid - 11, bw, 22, PANEL2, stroke=color)
            s.text(x_mid, y_mid + 4, label, 8.5, INK, 700, "middle")

    # 1 Auth -> Home
    route([(310, 357), (380, 357)], "1 Войти", 345, 345)
    # 2 Home -> News Detail
    route([(580, 310), (580, 227), (780, 227)], "2 Читать", 680, 217)
    # 3 Home -> Bookmarks
    route([(610, 404), (610, 547), (780, 547)], "3 Закладки", 680, 537)
    # 4 Home -> Profile
    route([(480, 404), (480, 580)], "4 Профиль", 510, 490)
    # 5 Home -> Admin
    route([(515, 310), (515, 187), (1200, 187)], "5 Админка", 1120, 177)
    # 6 Home -> Errors
    route([(380, 390), (330, 390), (330, 767), (310, 767)], "6 403/404", 350, 720, is_acid=False)
    # 7 News -> Modal
    route([(910, 274), (910, 340)], "7 Поделиться", 955, 307)
    # 8 News -> Bookmarks
    route([(1040, 227), (1080, 227), (1080, 547), (1040, 547)], "8 В закладки", 1125, 420)
    # 9 Bookmarks -> Profile
    route([(780, 580), (700, 580), (700, 627), (630, 627)], "9 Интересы", 710, 640)

    # Legend Table
    ly = 870
    s.rect(80, ly, 1440, 160, PANEL, stroke=LINE2)
    s.text(104, ly + 30, "ЛЕГЕНДА И ПАРАМЕТРЫ ПРОТОТИПА", 10.5, ACID, 700, ls=1.5)

    legend_items = [
        ("Стартовый экран", ACID, "Home / Desktop (1440)"),
        ("Авторизация", "rgba(213,255,50,0.5)", "Auth (Gateway)"),
        ("Админ-роут", DANGER, "Admin Panel (Root)"),
        ("Ошибки & 404", DANGER, "System States"),
    ]
    for i, (lt, lc, ld) in enumerate(legend_items):
        lx = 104 + i * 360
        s.rect(lx, ly + 52, 24, 18, PANEL2, stroke=lc, sw=1.5)
        s.text(lx + 34, ly + 65, lt, 10.5, INK, 700)
        s.text(lx + 34, ly + 82, ld, 9, DIM)

    s.text(104, ly + 130, "Всего переходов: 9 · Экранов: 13 · Desktop 1440 / Mobile 390", 10, FOG)
    s.text(1520 - 104, ly + 130, "Figma Prototype → Interactions → Smart Animate 200ms", 10, ACID, 600, "end")

    footer(s, 1060)
    return s.save("12_prototype_map.svg")


# ---------------------------------------------------------------------------
# 13 — Share Modal Frame (Overlay)
# ---------------------------------------------------------------------------
def frame_share_modal():
    s = SVG(W, 900, VOID)

    # Simplified background news page behind the overlay
    navbar(s, "home", "user")
    s.rect(M, 110, CW, 140, PANEL, stroke=LINE)
    s.glitch_heading(M + 24, 160, "РОССИЙСКИЕ РАЗРАБОТЧИКИ ПРЕДСТАВИЛИ ПЛАТФОРМУ НЕЙРОСЕТЕЙ", size=26, fill=INK)
    s.lines(M + 24, 196, wrap("Отраслевые эксперты отмечают переход от экспериментов к промышленной эксплуатации решений.", CW - 48, 12), 12, 18, FOG)

    # Dark backdrop (black/85)
    s.rect(0, 0, W, 900, BLACK, opacity=0.85)

    # Terminal modal
    mw = 480
    mh = 420
    mx = (W - mw) // 2
    my = (900 - mh) // 2

    # Brutalist shadow behind modal
    s.rect(mx + 6, my + 6, mw, mh, ACID)
    s.rect(mx, my, mw, mh, TERMINAL, stroke=LINE2)
    terminal_head(s, mx, my, mw, "share://module", "[x] ESC")

    # News Title
    s.text(mx + 24, my + 64, "PAYLOAD:", 9.5, DIM, 700, ls=1.5)
    s.text(mx + 24, my + 92, "РОССИЙСКИЕ РАЗРАБОТЧИКИ ПРЕДСТАВИЛИ", 14, INK, 700, font=FONT_DISPLAY)
    s.text(mx + 24, my + 112, "ОТКРЫТУЮ ПЛАТФОРМУ НЕЙРОСЕТЕЙ", 14, INK, 700, font=FONT_DISPLAY)

    # 4 Social Buttons
    socials = ["Telegram", "ВКонтакте", "WhatsApp", "X (Twitter)"]
    for i, sn in enumerate(socials):
        col_s = i % 2
        row_s = i // 2
        bx = mx + 24 + col_s * ((mw - 48 - 12) // 2 + 12)
        by = my + 138 + row_s * 52
        bw = (mw - 48 - 12) // 2
        s.rect(bx, by, bw, 42, PANEL2, stroke=LINE2)
        s.text(bx + bw // 2, by + 26, f"[ {sn} ]", 11, FOG, 700, "middle", ls=1.0)

    # Direct Link Input
    s.text(mx + 24, my + 266, "DIRECT_LINK:", 9.5, DIM, 700, ls=1.5)
    s.rect(mx + 24, my + 278, mw - 48, 42, PANEL2, stroke=LINE2)
    s.rect(mx + 24, my + 278, 32, 42, PANEL, stroke=LINE2)
    s.text(mx + 40, my + 304, "▚", 14, ACID, 700, "middle")
    s.text(mx + 64, my + 304, "http://localhost:5173/news/42", 10.5, FOG)

    button(s, mx + mw - 146, my + 278, 122, 42, "Копировать", "secondary", 9.5, "copy", brutal_shadow=False)

    # Status / instructions
    s.line(mx + 24, my + 348, mx + mw - 24, my + 348, LINE)
    s.text(mx + 24, my + 372, "● ссылка открывается в новой вкладке с заголовком новости", 9.5, DIM)
    s.text(mx + 24, my + 392, "ShareModal · overlay 85% · close on ESC or outside click", 8.5, DIM)

    return s.save("13_share_modal.svg")


# ---------------------------------------------------------------------------
# Package ZIP Archive
# ---------------------------------------------------------------------------
def package_zip(svg_paths):
    zip_path = BASE_DIR / "PulseNews_Figma_SVG.zip"
    extra_files = ["README.md", "prototype_flow.md", "tasks.csv", "preview.html", "handoff.md", "generate_svgs.py"]

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in svg_paths:
            zf.write(p, arcname=p.name)
        for ef in extra_files:
            file_path = BASE_DIR / ef
            if file_path.exists():
                zf.write(file_path, arcname=ef)
    print(f"packaged {zip_path.name} ({zip_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    frames_generators = [
        frame_cover,
        frame_design_system,
        frame_home,
        frame_news_detail,
        frame_auth,
        frame_bookmarks,
        frame_profile,
        frame_admin,
        frame_mobile_home,
        frame_mobile_news,
        frame_states,
        frame_prototype_map,
        frame_share_modal,
    ]
    generated = []
    info_figma = Path(__file__).resolve().parent.parent.parent / "info" / "figma"
    info_figma.mkdir(parents=True, exist_ok=True)

    for gen in frames_generators:
        path = gen()
        generated.append(path)
        print(f"created {path.name} ({path.stat().st_size // 1024} KB)")
        shutil.copy(path, info_figma / path.name)

    print(f"Copied {len(generated)} SVG files to {info_figma}")
    package_zip(generated)
