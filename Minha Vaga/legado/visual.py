"""Base visual do painel: cores, fontes, formas suavizadas e estilos ttk.

O Tk não suaviza cantos arredondados. Por isso as formas e os ícones são
calculados aqui e entregues como PNG com transparência, sem dependências extras.
"""
import base64
import math
import struct
import sys
import tkinter as tk
import zlib
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk

BG, CARD, INK, MUTED, ACCENT = "#f5f3ef", "#ffffff", "#17181c", "#62636b", "#3c4bdc"
BORDER, LINE, TRACK = "#e1e1dd", "#eeeeea", "#efede9"
FIELD, FIELD_BORDER, PLACEHOLDER = "#fafbf8", "#dedfda", "#75767c"
SELECTED, RADIO, ERROR = "#f5f6ff", "#c4c5c0", "#b42318"
ACCENT_HOVER, ACCENT_OFF, INK_HOVER, INK_OFF = "#2f3dc4", "#a5adf0", "#2c2e35", "#bdbdb9"


THEME_KEYS = "BG CARD INK MUTED ACCENT BORDER LINE TRACK FIELD FIELD_BORDER PLACEHOLDER SELECTED RADIO ERROR ACCENT_HOVER ACCENT_OFF INK_HOVER INK_OFF".split()
PALETTES = {
    "Branco": "#f5f3ef #ffffff #17181c #62636b #3c4bdc #e1e1dd #eeeeea #efede9 #fafbf8 #dedfda #75767c #f0f1ff #c4c5c0 #b42318 #303dc4 #979fe3 #2c2e35 #bdbdb9",
    "Preto": "#141414 #222222 #eeeeee #bdbdbd #505dd9 #535353 #393939 #333333 #282828 #626262 #aaaaaa #363636 #888888 #ff9999 #686868 #484848 #686868 #484848",
}

def palette(name):
    globals().update(zip(THEME_KEYS, PALETTES[name].split()))

# --- Formas -----------------------------------------------------------------

def box(x0, y0, x1, y1, radius):
    """Cobertura (0 a 1) de um retângulo arredondado em cada ponto."""
    cx, cy, hw, hh = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    radius = max(0, min(radius, hw, hh))

    def cover(x, y):
        dx, dy = abs(x - cx) - hw + radius, abs(y - cy) - hh + radius
        distance = math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) - radius
        return min(1, max(0, 0.5 - distance))
    return cover


def stroke(paths, width, scale=1, dx=0, dy=0):
    """Cobertura de linhas com pontas redondas."""
    segments = []
    for path in paths:
        points = [(x * scale + dx, y * scale + dy) for x, y in path]
        segments += zip(points, points[1:])

    def cover(x, y):
        nearest = math.inf
        for (ax, ay), (bx, by) in segments:
            vx, vy = bx - ax, by - ay
            length = vx * vx + vy * vy
            t = min(1, max(0, ((x - ax) * vx + (y - ay) * vy) / length)) if length else 0
            nearest = min(nearest, math.hypot(x - ax - t * vx, y - ay - t * vy))
        return min(1, max(0, width / 2 + 0.5 - nearest))
    return cover


def raster(master, width, height, *layers, origin=(0, 0)):
    """Compõe camadas (cor, cobertura) e devolve um PhotoImage com transparência."""
    parsed = [(tuple(int(color[i:i + 2], 16) for i in (1, 3, 5)), cover) for color, cover in layers]
    data = bytearray()
    for row in range(height):
        data.append(0)
        for col in range(width):
            x, y = col + 0.5 + origin[0], row + 0.5 + origin[1]
            red = green = blue = alpha = 0.0
            for (r, g, b), cover in parsed:
                a = cover(x, y)
                if a:
                    keep = 1 - a
                    red, green, blue = r * a + red * keep, g * a + green * keep, b * a + blue * keep
                    alpha = a + alpha * keep
            if alpha:
                data += bytes((round(red / alpha), round(green / alpha), round(blue / alpha), round(alpha * 255)))
            else:
                data += b"\0\0\0\0"

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(data))) + chunk(b"IEND", b"")
    return tk.PhotoImage(master=master, data=base64.b64encode(png))


def arc(cx, cy, radius, start, end, steps=8):
    angles = (math.radians(start + (end - start) * i / steps) for i in range(steps + 1))
    return [(cx + radius * math.cos(a), cy + radius * math.sin(a)) for a in angles]


def outline(x0, y0, x1, y1, r):
    points = (arc(x1 - r, y0 + r, r, -90, 0, 4) + arc(x1 - r, y1 - r, r, 0, 90, 4)
              + arc(x0 + r, y1 - r, r, 90, 180, 4) + arc(x0 + r, y0 + r, r, 180, 270, 4))
    return points + points[:1]


# Ícones em uma grade de 24 x 24.
ICONS = {
    "briefcase": [outline(3, 7.5, 21, 20.5, 2.5),
                  [(8, 7.5)] + arc(10, 5.5, 2, 180, 270, 4) + arc(14, 5.5, 2, 270, 360, 4) + [(16, 7.5)]],
    "search": [arc(11, 11, 7.5, 0, 360, 28), [(16.5, 16.5), (21, 21)]],
    "mail": [outline(2, 4.5, 22, 19.5, 2.5), [(2.8, 7), (12, 13.2), (21.2, 7)]],
    "external": [[(15, 3), (21, 3), (21, 9)], [(21, 3), (11, 13)],
                 [(18, 13.5)] + arc(16, 19, 2, 0, 90, 4) + arc(5, 19, 2, 90, 180, 4)
                 + arc(5, 8, 2, 180, 270, 4) + [(10.5, 6)]],
}


# --- Fontes -----------------------------------------------------------------

def enable_high_dpi():
    """Evita texto borrado em telas com escala no Windows. Chamar antes de criar a janela."""
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass


def load_bundled_fonts(folder: Path):
    """No Windows, usa as fontes da pasta sem precisar instalá-las."""
    if sys.platform == "win32":
        import ctypes
        for path in sorted(folder.glob("*.[ot]tf")):
            ctypes.windll.gdi32.AddFontResourceExW(str(path), 0x10, 0)


def fit_text(text, font, width):
    """Corta o texto com reticências para caber na largura."""
    if font.measure(text) <= width:
        return text
    low, high = 0, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if font.measure(text[:middle].rstrip() + "…") <= width:
            low = middle
        else:
            high = middle - 1
    return text[:low].rstrip() + "…"


# --- Tema -------------------------------------------------------------------

class Theme:
    def __init__(self, root):
        self.root = root
        self.scale = max(1, round(root.winfo_fpixels("1i") / 96 * 4) / 4)
        self.images = []  # o Tk descarta imagens sem referência em Python
        self.style = ttk.Style(root)
        name = "vaga" + BG[1:]
        self.style.theme_create(name, parent="clam")
        self.style.theme_use(name)
        self._fonts()
        self._styles()

    def px(self, value):
        return round(value * self.scale)

    def image(self, width, height, *layers, origin=(0, 0)):
        image = raster(self.root, width, height, *layers, origin=origin)
        self.images.append(image)
        return image

    def panel(self, width, height, radius, fill, border=None, thickness=1):
        if not border:
            return self.image(width, height, (fill, box(0, 0, width, height, radius)))
        t = thickness
        return self.image(width, height, (border, box(0, 0, width, height, radius)),
                          (fill, box(t, t, width - t, height - t, radius - t)))

    def icon(self, name, size, color, weight=2):
        size = self.px(size)
        return self.image(size, size, (color, stroke(ICONS[name], weight * size / 24, size / 24)))

    def logo(self):
        size, glyph = self.px(30), self.px(18)
        shift = (size - glyph) / 2
        return self.image(size, size, (ACCENT, box(0, 0, size, size, self.px(8))),
                          ("#ffffff", stroke(ICONS["briefcase"], glyph / 12, glyph / 24, shift, shift)))

    def radio(self, checked):
        size, t = self.px(18), 1.5 * self.scale
        layers = [(ACCENT if checked else RADIO, box(0, 0, size, size, size)),
                  (CARD, box(t, t, size - t, size - t, size))]
        if checked:
            gap = size / 2 - 4 * self.scale
            layers.append((ACCENT, box(gap, gap, size - gap, size - gap, size)))
        return self.image(size, size, *layers)

    def _fonts(self):
        available = {name.casefold(): name for name in tkfont.families(self.root)}
        default = tkfont.nametofont("TkDefaultFont", self.root).actual("family")

        def pick(*names):
            return next((available[n.casefold()] for n in names if n.casefold() in available), None)

        body = pick("Inter", "Segoe UI", "Adwaita Sans", "Noto Sans", "Liberation Sans") or default
        # No Windows cada peso intermediário é uma família; sem ela, usa o negrito comum.
        semi_by_body = {"inter": ("Inter SemiBold", "Inter Semi Bold"), "segoe ui": ("Segoe UI Semibold",)}
        semi = pick(*semi_by_body.get(body.casefold(), ()))
        medium = pick("Inter Medium") if body.casefold() == "inter" else None
        display = pick("Space Grotesk SemiBold", "Space Grotesk Semibold")
        display_bold = not display
        display = display or pick("Space Grotesk") or semi or body
        if display == semi:
            display_bold = False

        def make(family, size, bold=False):
            return tkfont.Font(self.root, family=family, size=-self.px(size), weight="bold" if bold else "normal")

        self.title = make(display, 44, display_bold)
        self.heading = make(display, 22, display_bold)
        self.brand = make(display, 15, display_bold)
        self.lead = make(body, 16)
        self.input = make(body, 15)
        self.option = make(medium or body, 14)
        self.small = make(body, 13)
        self.tiny = make(body, 12)
        self.strong = make(semi or body, 15, not semi)
        self.action = make(semi or body, 14, not semi)
        self.tag = make(semi or body, 12, not semi)

    def _element(self, name, height, radius, normal, states=()):
        """Cria um fundo esticável; `normal` e `states` usam (preenchimento, borda, espessura)."""
        radius, height = self.px(radius), self.px(height)
        width = 2 * radius + self.px(16)

        def draw(look):
            fill, border, thickness = look
            return self.panel(width, height, radius, fill, border, self.px(thickness))

        self.style.element_create(name, "image", draw(normal), *[(*names, draw(look)) for names, look in states],
                                  border=(radius, min(radius, height // 2)), padding=0, sticky="nsew")

    def _styles(self):
        style, px = self.style, self.px

        def container(name, radius, background, fill, border, states=()):
            self._element(name + ".bg", 2 * radius + 16, radius, (fill, border, 1), states)
            style.layout(name, [(name + ".bg", {"sticky": "nsew"})])
            style.configure(name, background=background, borderwidth=0)

        container("Card.TFrame", 16, BG, CARD, BORDER)
        container("Track.TFrame", 10, CARD, TRACK, None)
        # O campo tem altura fixa de 49 px.
        self._element("Field.bg", 49, 12, (FIELD, FIELD_BORDER, 1), [(("focus",), (FIELD, ACCENT, 2))])
        style.layout("Field.TFrame", [("Field.bg", {"sticky": "nsew"})])
        style.configure("Field.TFrame", background=CARD, borderwidth=0)

        def control(name, kind, height, radius, background, font, padding, normal, states, colors):
            self._element(name + ".bg", height, radius, normal, states)
            style.layout(name, [(name + ".bg", {"sticky": "nsew", "children": [
                (kind + ".padding", {"sticky": "nsew", "children": [(kind + ".label", {"sticky": ""})]})]})])
            style.configure(name, background=background, font=font, padding=(px(padding), 0),
                            foreground=colors[0], anchor="center", borderwidth=0)
            style.map(name, background=[("disabled", background), ("active", background)], foreground=colors[1])

        control("Segment.TRadiobutton", "Radiobutton", 38, 8, TRACK, self.option, 0,
                (TRACK, None, 0),
                [(("selected", "focus"), (INK, ACCENT, 2)), (("focus",), (TRACK, ACCENT, 2)),
                 (("selected",), (INK, None, 0)), (("active",), (FIELD, None, 0))],
                (INK, [("selected", CARD)]))
        control("Pill.TRadiobutton", "Radiobutton", 44, 22, CARD, self.option, 15,
                (CARD, FIELD_BORDER, 1),
                [(("selected", "focus"), (ACCENT, INK, 2)), (("focus",), (CARD, ACCENT, 2)),
                 (("selected",), (ACCENT, None, 0)), (("active",), (FIELD, RADIO, 1))],
                (INK, [("selected", "#ffffff")]))
        control("Primary.TButton", "Button", 48, 12, CARD, self.strong, 22,
                (ACCENT, None, 0),
                [(("disabled",), (ACCENT_OFF, None, 0)), (("focus",), (ACCENT, INK, 2)),
                 (("active",), (ACCENT_HOVER, None, 0))],
                ("#ffffff", [("disabled", "#ffffff")]))
        control("Dark.TButton", "Button", 46, 12, BG, self.action, 20,
                (ACCENT, None, 0),
                [(("disabled",), (INK_OFF, None, 0)), (("focus",), (INK, ACCENT, 2)),
                 (("active",), (INK_HOVER, None, 0))],
                ("#ffffff", [("disabled", "#ffffff")]))

        # Barra de rolagem fina, sem setas.
        thumb = self.panel(px(6), px(30), px(3), RADIO)
        thumb_active = self.panel(px(6), px(30), px(3), "#92938f")
        style.element_create("Slim.thumb", "image", thumb, ("active", thumb_active),
                             border=(0, px(3)), padding=0, sticky="ns")
        style.layout("Slim.Vertical.TScrollbar", [("Slim.thumb", {"expand": 1, "sticky": "ns"})])
        style.configure("Slim.Vertical.TScrollbar", background=CARD, borderwidth=0)
        style.map("Slim.Vertical.TScrollbar", background=[("disabled", CARD), ("active", CARD)])
