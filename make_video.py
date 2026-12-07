#!/usr/bin/env python3
"""ASTRAL AGE - pilot fantasi 80s New Age space magic.

Program prosedural murni: menggambar 8 shot animasi vertikal 720x1280
(24 fps, 48 detik) dengan PIL + numpy, mensintesis audio dreamy 80s
dengan numpy, lalu meng-encode semuanya menjadi video.mp4 (H.264 + AAC)
lewat ffmpeg. Deterministik: seed tetap, tanpa aset eksternal.

Jalankan:  python3 make_video.py   ->  menghasilkan video.mp4
"""

import math
import os
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---------------------------------------------------------------- konstanta
W, H = 720, 1280
FPS = 24
SHOT_LEN = 6.0
N_SHOTS = 8
DURATION = SHOT_LEN * N_SHOTS          # 48 detik
FADE = 0.5                              # crossfade antar-shot (detik)
SEED = 19860707
BG_W, BG_H = 900, 1600                  # kanvas latar lebih besar untuk gerak kamera
ROOT = os.path.dirname(os.path.abspath(__file__))
OUT_MP4 = os.path.join(ROOT, "video.mp4")
TMP_WAV = os.path.join(ROOT, "_astral_audio.wav")

rng_global = np.random.default_rng(SEED)

# palet 80s New Age: violet dalam, magenta, cyan, emas, chrome perak-biru
DEEP = (16, 8, 44)
VIOLET = (62, 24, 120)
MAGENTA = (196, 52, 168)
PINK = (255, 110, 199)
CYAN = (64, 224, 255)
ICE = (190, 240, 255)
GOLD = (255, 199, 84)
AMBER = (255, 176, 66)
TEAL = (18, 122, 128)
INDIGO = (38, 28, 96)
ORANGE = (255, 122, 40)
CHROME_HI = (240, 248, 255)
CHROME_MID = (150, 180, 220)
CHROME_LO = (70, 90, 140)

FONT_SERIF = "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


# ---------------------------------------------------------------- util numpy
def fbm(w, h, rng, octaves=5, base=4):
    """Fractal Brownian motion sederhana dari grid acak yang di-upscale."""
    total = np.zeros((h, w), dtype=np.float32)
    amp, norm = 1.0, 0.0
    cells = base
    for _ in range(octaves):
        grid = rng.random((cells + 1, cells + 1)).astype(np.float32)
        img = Image.fromarray((grid * 255).astype(np.uint8)).resize(
            (w, h), Image.BICUBIC)
        total += np.asarray(img, dtype=np.float32) / 255.0 * amp
        norm += amp
        amp *= 0.55
        cells *= 2
    total /= norm
    # regangkan kontras lebih tegas supaya mood nebula tetap terasa di 248px
    total = np.clip((total - 0.27) * 2.35, 0.0, 1.0)
    return total


def ramp(t, stops):
    """Color ramp: t array 0..1 -> RGB float array lewat daftar (pos, rgb)."""
    out = np.zeros(t.shape + (3,), dtype=np.float32)
    pos = [s[0] for s in stops]
    for i in range(len(stops) - 1):
        a, b = stops[i], stops[i + 1]
        m = (t >= a[0]) & (t <= b[0])
        if not m.any():
            continue
        f = ((t[m] - a[0]) / max(b[0] - a[0], 1e-6))[..., None]
        ca = np.array(a[1], dtype=np.float32)
        cb = np.array(b[1], dtype=np.float32)
        out[m] = ca * (1 - f) + cb * f
    out[t < pos[0]] = np.array(stops[0][1], dtype=np.float32)
    out[t > pos[-1]] = np.array(stops[-1][1], dtype=np.float32)
    return out


def nebula(w, h, seed, palette, core_xy=(0.5, 0.35), core_r=0.55, bright=1.0):
    """Latar nebula fraktal + inti cahaya lembut."""
    rng = np.random.default_rng(seed)
    n = fbm(w, h, rng)
    n2 = fbm(w, h, rng, base=3)
    t = np.clip(n * 0.75 + n2 * 0.45, 0, 1)
    rgb = ramp(t, palette)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    cx, cy = core_xy[0] * w, core_xy[1] * h
    d = np.sqrt(((xx - cx) / (core_r * w)) ** 2 + ((yy - cy) / (core_r * h)) ** 2)
    glow = np.clip(1.0 - d, 0, 1) ** 2.0
    core_col = np.array(ICE, dtype=np.float32)
    rgb += glow[..., None] * core_col * 0.78 * bright
    # semburat magenta airbrush di inti supaya nebula tidak pucat
    rgb += (glow[..., None] ** 2) * np.array((255, 130, 215), dtype=np.float32) * 0.30 * bright
    # vignette bawaan latar: tepi lebih gelap supaya subjek tengah menonjol
    edge = np.clip(1.15 - np.sqrt(((xx / w - 0.5) * 1.5) ** 2 +
                                  ((yy / h - 0.5) * 1.25) ** 2), 0.35, 1.0)
    rgb *= edge[..., None]
    return Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).convert("RGBA")


def add_stars(img, seed, count=260, bright_max=255):
    """Taburkan bintang berlapis + beberapa sparkle salib."""
    rng = np.random.default_rng(seed)
    d = ImageDraw.Draw(img, "RGBA")
    w, h = img.size
    for _ in range(count):
        x, y = rng.random() * w, rng.random() * h
        r = rng.choice([0.7, 1.0, 1.0, 1.5, 2.2], p=[.3, .3, .2, .12, .08])
        b = int(rng.integers(90, bright_max))
        tints = [(255, 255, 255), ICE, (255, 230, 190), PINK]
        tint = tints[int(rng.integers(0, len(tints)))]
        d.ellipse([x - r, y - r, x + r, y + r], fill=tint + (b,))
    for _ in range(14):
        x, y = rng.random() * w, rng.random() * h
        s = rng.uniform(5, 11)
        b = int(rng.integers(140, 255))
        d.line([x - s, y, x + s, y], fill=(255, 255, 255, b), width=1)
        d.line([x, y - s, x, y + s], fill=(255, 255, 255, b), width=1)
        d.ellipse([x - 1.6, y - 1.6, x + 1.6, y + 1.6], fill=(255, 255, 255, 255))
    return img


_glow_cache = {}


def glow_sprite(color, r):
    key = (color, r)
    if key in _glow_cache:
        return _glow_cache[key]
    size = r * 2
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    d = np.sqrt((xx - r) ** 2 + (yy - r) ** 2) / r
    a = np.clip(1 - d, 0, 1) ** 2.4
    arr = np.zeros((size, size, 4), dtype=np.uint8)
    arr[..., 0], arr[..., 1], arr[..., 2] = color
    arr[..., 3] = (a * 255).astype(np.uint8)
    spr = Image.fromarray(arr)
    _glow_cache[key] = spr
    return spr


def paste_glow(img, cx, cy, r, color, alpha=160):
    spr = glow_sprite(color, int(r))
    if alpha != 255:
        spr = spr.copy()
        a = spr.getchannel("A").point(lambda v: v * alpha // 255)
        spr.putalpha(a)
    img.alpha_composite(spr, (int(cx - r), int(cy - r)))


def vgrad(w, h, stops):
    """Gradien vertikal dari daftar (pos, rgb)."""
    t = np.linspace(0, 1, h, dtype=np.float32)
    col = ramp(t, stops)
    arr = np.repeat(col[:, None, :], w, axis=1)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))


# ---------------------------------------------------------------- sigil
def sigil_layer(r, color, angle_deg=0.0, rings=3, spokes=12, inner="star"):
    """Lingkaran sigil bercahaya: cincin, takik rune, poligon bintang dalam.

    Digambar di layer kecil lalu di-blur tipis untuk glow; pemanggil
    memutar layer ini tiap frame agar sigil terasa hidup.
    """
    size = int(r * 2 + 24)
    lay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = size / 2
    col = color + (255,)
    dim = color + (170,)
    for i in range(rings):
        rr = r - i * (r * 0.16)
        wdt = 3 if i == 0 else 2
        d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=col if i == 0 else dim, width=wdt)
    # takik rune di cincin terluar: pola panjang-pendek deterministik
    rng = np.random.default_rng(int(r) * 7 + spokes)
    for k in range(spokes * 2):
        a = 2 * math.pi * k / (spokes * 2)
        ln = r * (0.10 if rng.random() < 0.5 else 0.05)
        x1, y1 = c + math.cos(a) * (r - ln), c + math.sin(a) * (r - ln)
        x2, y2 = c + math.cos(a) * r, c + math.sin(a) * r
        d.line([x1, y1, x2, y2], fill=col, width=2)
    # poligon bintang / segi enam dalam
    ri = r * 0.52
    pts = []
    n = 6
    for k in range(n * 2):
        a = math.pi * k / n - math.pi / 2
        rad = ri if k % 2 == 0 else ri * 0.55
        pts.append((c + math.cos(a) * rad, c + math.sin(a) * rad))
    d.line(pts + [pts[0]], fill=dim, width=2)
    d.ellipse([c - 4, c - 4, c + 4, c + 4], fill=col)
    # glow airbrush dua lapis: halo lebar lembut + inti tajam
    halo = lay.filter(ImageFilter.GaussianBlur(9))
    glow = lay.filter(ImageFilter.GaussianBlur(3))
    out = Image.alpha_composite(halo, glow)
    out = Image.alpha_composite(out, lay)
    if angle_deg:
        out = out.rotate(angle_deg, resample=Image.BICUBIC)
    return out


def paste_sigil(img, cx, cy, r, color, angle=0.0, alpha=255, rings=3):
    lay = sigil_layer(int(r), color, angle, rings=rings)
    if alpha != 255:
        lay = lay.copy()
        lay.putalpha(lay.getchannel("A").point(lambda v: v * alpha // 255))
    img.alpha_composite(lay, (int(cx - lay.size[0] / 2), int(cy - lay.size[1] / 2)))


# ---------------------------------------------------------------- karakter
def _poly(d, pts, fill, outline=None, width=3):
    d.polygon(pts, fill=fill)
    if outline:
        d.line(pts + [pts[0]], fill=outline, width=width, joint="curve")


def draw_wanderer(img, cx, base_y, height, facing="front", arm="hold",
                  phase=0.0, tilt=0.0, staff_glow=1.0, back=False):
    """Pengembara berhoodung orisinal: hood indigo trim emas, jubah teal,
    mata amber, syal oranye, tongkat sabit kristal cyan, tas kecil.

    Digambar pada layer transparan setinggi `height`, lalu ditempel dengan
    alas di (cx, base_y). Siluet besar dan kontras agar terbaca di 248px.
    """
    h = float(height)
    w = h * 0.62
    lay = Image.new("RGBA", (int(w * 2.2), int(h * 1.25)), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    ox, oy = w * 1.1, h * 0.06          # titik acuan: tengah atas karakter
    u = h / 100.0                        # satuan: 100u = tinggi badan
    bob = math.sin(phase * 2 * math.pi) * 1.2 * u
    oy += bob
    OUT = (10, 6, 30, 255)

    def P(x, y):
        return (ox + x * u, oy + y * u)

    # --- tongkat sabit di sisi kanan (di belakang badan sebagian)
    sx = 26 * u
    staff_top = P(26, 30)
    staff_bot = P(30, 96)
    d.line([staff_top, staff_bot], fill=(46, 30, 18, 255), width=max(2, int(3.2 * u)))
    d.line([staff_top, staff_bot], fill=(120, 84, 44, 255), width=max(1, int(1.4 * u)))
    # sabit: busur ganda
    cr = 11 * u
    ccx, ccy = P(26, 24)
    d.arc([ccx - cr, ccy - cr, ccx + cr, ccy + cr], start=300, end=140,
          fill=GOLD + (255,), width=max(2, int(2.6 * u)))
    d.arc([ccx - cr * 0.72, ccy - cr * 0.72, ccx + cr * 0.72, ccy + cr * 0.72],
          start=300, end=140, fill=(255, 226, 150, 255), width=max(1, int(1.2 * u)))
    # kristal cyan di tengah sabit: faset berlapis agar berkilau di ukuran kecil
    kx, ky = P(26, 24)
    kr = 5.2 * u * (1 + 0.08 * math.sin(phase * 4 * math.pi))
    _poly(d, [(kx, ky - kr * 1.5), (kx + kr, ky), (kx, ky + kr * 1.5), (kx - kr, ky)],
          fill=(150, 245, 255, 255), outline=(230, 255, 255, 255), width=2)
    _poly(d, [(kx, ky - kr * 1.5), (kx + kr * 0.55, ky - kr * 0.2), (kx, ky + kr * 0.3),
              (kx - kr * 0.55, ky - kr * 0.2)], fill=(255, 255, 255, 235))
    _poly(d, [(kx, ky + kr * 0.3), (kx + kr * 0.55, ky - kr * 0.2), (kx + kr, ky),
              (kx, ky + kr * 1.5)], fill=(70, 200, 240, 255))
    d.line([(kx, ky - kr * 1.5), (kx, ky + kr * 1.5)], fill=(255, 255, 255, 255), width=1)
    d.line([(kx - kr, ky), (kx + kr, ky)], fill=(220, 255, 255, 220), width=1)
    # kilau bintang kecil di ujung atas kristal
    sp = 2.6 * u
    d.line([(kx - sp, ky - kr * 1.5), (kx + sp, ky - kr * 1.5)], fill=(255, 255, 255, 255), width=max(1, int(0.9 * u)))
    d.line([(kx, ky - kr * 1.5 - sp), (kx, ky - kr * 1.5 + sp)], fill=(255, 255, 255, 255), width=max(1, int(0.9 * u)))

    # --- jubah teal: trapesium melebar ke bawah dengan lipatan
    hem_wave = math.sin(phase * 2 * math.pi) * 1.6 * u
    robe = [P(-13, 34), P(13, 34), P(19, 92), P(10, 97 + hem_wave / u),
            P(0, 95), P(-10, 97 - hem_wave / u), P(-19, 92)]
    _poly(d, robe, fill=TEAL + (255,), outline=OUT, width=max(2, int(2.2 * u)))
    # bayangan bergradasi: pita gelap kiri, pita terang kanan, highlight tengah
    _poly(d, [P(-13, 34), P(-4, 34), P(-6, 95), P(-19, 92)], fill=(10, 84, 92, 255))
    _poly(d, [P(-8, 34), P(-2, 34), P(-4, 95), P(-11, 93)], fill=(13, 100, 110, 255))
    _poly(d, [P(6, 34), P(13, 34), P(19, 92), P(11, 96)], fill=(26, 150, 156, 255))
    _poly(d, [P(1, 34), P(6, 34), P(10, 96), P(3, 95)], fill=(34, 168, 172, 255))
    # lipatan kain: garis gelap + garis terang bersebelahan supaya terasa berdimensi
    for fx in (-10, -3, 4, 9):
        d.line([P(fx, 44), P(fx * 1.5, 90)], fill=(8, 66, 74, 210), width=max(1, int(1.2 * u)))
        d.line([P(fx + 1.6, 44), P(fx * 1.5 + 2.2, 90)], fill=(52, 196, 198, 170), width=max(1, int(0.9 * u)))
    # bayangan sangat lembut di bawah sabuk
    _poly(d, [P(-14.5, 60), P(14.5, 60), P(15.5, 67), P(-15.5, 67)], fill=(10, 80, 88, 72))
    # trim emas di keliman + sabuk
    d.line([P(-18, 90), P(18, 90)], fill=GOLD + (255,), width=max(2, int(1.8 * u)))
    d.line([P(-18, 87.5), P(18, 87.5)], fill=(255, 226, 150, 200), width=max(1, int(0.8 * u)))
    d.line([P(-14.5, 58), P(14.5, 58)], fill=(90, 56, 24, 255), width=max(2, int(3 * u)))
    bx, by = P(0, 58)
    d.rectangle([bx - 3 * u, by - 2 * u, bx + 3 * u, by + 2 * u],
                fill=GOLD + (255,), outline=OUT, width=1)
    # rim light magenta di tepi kiri, cyan di kanan (airbrush 80s)
    d.line([P(-13, 34), P(-19, 92)], fill=PINK + (220,), width=max(2, int(1.6 * u)))
    d.line([P(13, 34), P(19, 92)], fill=CYAN + (220,), width=max(2, int(1.6 * u)))

    # --- tas kecil di pinggul kiri
    tx, ty = P(-17, 64)
    d.rounded_rectangle([tx - 5 * u, ty - 4 * u, tx + 5 * u, ty + 6 * u],
                        radius=int(2 * u), fill=(122, 74, 36, 255), outline=OUT, width=2)
    d.line([tx - 5 * u, ty - 1 * u, tx + 5 * u, ty - 1 * u], fill=GOLD + (255,), width=2)
    d.ellipse([tx - 1.2 * u, ty - 1.2 * u, tx + 1.2 * u, ty + 1.2 * u], fill=GOLD + (255,))

    # --- lengan
    if arm == "reach":
        _poly(d, [P(10, 40), P(30, 30), P(33, 35), P(13, 47)], fill=TEAL + (255,), outline=OUT, width=2)
        hx, hy = P(33, 33)
        d.ellipse([hx - 3 * u, hy - 3 * u, hx + 3 * u, hy + 3 * u],
                  fill=(40, 26, 60, 255), outline=GOLD + (255,), width=2)
    elif arm == "up":
        _poly(d, [P(-10, 40), P(-26, 18), P(-21, 14), P(-6, 34)], fill=TEAL + (255,), outline=OUT, width=2)
        _poly(d, [P(10, 40), P(24, 16), P(29, 20), P(13, 46)], fill=TEAL + (255,), outline=OUT, width=2)
        for hx, hy in (P(-24, 15), P(27, 17)):
            d.ellipse([hx - 3 * u, hy - 3 * u, hx + 3 * u, hy + 3 * u],
                      fill=(40, 26, 60, 255), outline=GOLD + (255,), width=2)
    elif arm == "fly":
        _poly(d, [P(-10, 40), P(-30, 44), P(-29, 49), P(-9, 47)], fill=TEAL + (255,), outline=OUT, width=2)
    else:  # hold: tangan kanan memegang tongkat
        _poly(d, [P(11, 40), P(24, 52), P(21, 57), P(9, 47)], fill=TEAL + (255,), outline=OUT, width=2)
        hx, hy = P(24, 55)
        d.ellipse([hx - 3 * u, hy - 3 * u, hx + 3 * u, hy + 3 * u],
                  fill=(40, 26, 60, 255), outline=GOLD + (255,), width=2)
        _poly(d, [P(-11, 40), P(-18, 58), P(-14, 61), P(-8, 46)], fill=TEAL + (255,), outline=OUT, width=2)

    # --- syal oranye melambai ke kiri: dua pita bergelombang agar terasa mengalir
    sway = math.sin(phase * 2 * math.pi + 1.2) * 3 * u
    sway2 = math.sin(phase * 2 * math.pi + 2.6) * 4.5 * u
    scarf = [P(-8, 33), P(-26, 30 + sway / u * 0.4), P(-38, 36 + sway / u),
             P(-30, 42 + sway / u), P(-12, 40)]
    _poly(d, scarf, fill=ORANGE + (255,), outline=(140, 52, 8, 255), width=2)
    _poly(d, [P(-10, 38), P(-24, 40 + sway2 / u * 0.5), P(-36, 47 + sway2 / u),
              P(-27, 51 + sway2 / u), P(-11, 44)], fill=(232, 96, 24, 255), outline=(140, 52, 8, 255), width=2)
    d.line([P(-12, 37), P(-30, 38 + sway / u)], fill=(255, 176, 92, 255), width=max(1, int(1.2 * u)))
    d.line([P(-13, 43), P(-28, 47 + sway2 / u)], fill=(255, 160, 80, 220), width=max(1, int(1.0 * u)))
    # rumbai ujung syal
    for k in range(3):
        d.line([P(-37 + k * 1.5, 37 + sway / u), P(-40 + k * 1.5, 41 + sway / u)],
               fill=(255, 176, 92, 255), width=max(1, int(0.9 * u)))
    # lilitan syal di leher
    d.rounded_rectangle([ox - 10 * u, oy + 30 * u, ox + 10 * u, oy + 38 * u],
                        radius=int(3 * u), fill=(240, 104, 28, 255), outline=(140, 52, 8, 255), width=2)

    # --- hood indigo besar dengan trim emas
    hood = [P(-16, 36), P(-17, 18), P(-10, 4), P(0, 0), P(10, 4), P(17, 18), P(16, 36)]
    _poly(d, hood, fill=INDIGO + (255,), outline=OUT, width=max(2, int(2.4 * u)))
    _poly(d, [P(-16, 36), P(-17, 18), P(-10, 4), P(-2, 1), P(-6, 36)], fill=(26, 18, 72, 255))
    _poly(d, [P(2, 1), P(10, 4), P(17, 18), P(16, 36), P(7, 36)], fill=(58, 42, 128, 255))
    # rim light berlapis di tepi hood: cyan kanan, emas atas, magenta kiri
    d.line([P(10, 4), P(17, 18), P(16, 36)], fill=CYAN + (230,), width=max(2, int(1.6 * u)))
    d.line([P(11.5, 5), P(18, 18), P(17.2, 35)], fill=CYAN + (110,), width=max(2, int(2.6 * u)))
    d.line([P(-10, 4), P(-17, 18), P(-16, 36)], fill=PINK + (200,), width=max(2, int(1.4 * u)))
    d.line([P(-11.5, 5), P(-18, 18), P(-17.2, 35)], fill=PINK + (90,), width=max(2, int(2.4 * u)))
    d.line([P(-10, 4), P(0, 0), P(10, 4)], fill=GOLD + (255,), width=max(2, int(1.8 * u)))
    d.line([P(-8, 3), P(0, -0.5), P(8, 3)], fill=(255, 226, 150, 160), width=max(1, int(1.0 * u)))
    # lipatan hood
    d.line([P(-12, 12), P(-13, 30)], fill=(20, 14, 58, 200), width=max(1, int(1.1 * u)))
    d.line([P(12, 12), P(13, 30)], fill=(84, 62, 156, 200), width=max(1, int(1.1 * u)))
    # bukaan wajah: bayangan dalam + mata amber
    if not back:
        fx0, fy0 = P(-9.5, 9)
        fx1, fy1 = P(9.5, 32)
        d.ellipse([fx0, fy0, fx1, fy1], fill=(8, 5, 24, 255))
        d.arc([fx0, fy0, fx1, fy1], start=200, end=340, fill=GOLD + (255,),
              width=max(2, int(2 * u)))
        blink = 0.25 if (phase % 1.0) > 0.96 else 1.0
        for ex in (-4.2, 4.2):
            exx, eyy = P(ex, 20)
            er = 2.05 * u
            # glow mata amber yang halus: halo kecil tembus cahaya saja,
            # supaya mata tetap titik amber bercahaya, bukan cakram besar
            for gr, ga in [(3.1, 34), (2.5, 58)]:
                d.ellipse([exx - gr * u, eyy - gr * u * blink, exx + gr * u, eyy + gr * u * blink],
                          fill=(255, 176, 66, ga))
            d.ellipse([exx - er, eyy - er * blink, exx + er, eyy + er * blink],
                      fill=(255, 214, 120, 255))
            d.ellipse([exx - er * 0.45, eyy - er * 0.45 * blink,
                       exx + er * 0.45, eyy + er * 0.45 * blink], fill=(255, 244, 200, 255))
    else:
        d.arc([ox - 10 * u, oy + 6 * u, ox + 10 * u, oy + 30 * u], start=200, end=340,
              fill=GOLD + (255,), width=max(2, int(2 * u)))
        d.line([P(0, 2), P(0, 30)], fill=(20, 14, 58, 255), width=max(1, int(1.4 * u)))
    # permata kecil di dahi hood
    gx, gy = P(0, 6.5)
    _poly(d, [(gx, gy - 2.4 * u), (gx + 1.7 * u, gy), (gx, gy + 2.4 * u), (gx - 1.7 * u, gy)],
          fill=CYAN + (255,), outline=(230, 255, 255, 255), width=1)

    if tilt:
        lay = lay.rotate(tilt, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(lay, (int(cx - lay.size[0] / 2), int(base_y - h * 1.06)))
    # glow kristal tongkat (setelah komposit agar menyatu dengan latar)
    if staff_glow > 0:
        gx2 = cx + 26 * u * (1 if not tilt else 1)
        gy2 = base_y - h * 1.06 + oy + 24 * u
        paste_glow(img, gx2, gy2, int(26 * u), CYAN, alpha=int(120 * staff_glow))


def draw_crystal(img, cx, cy, size, angle=0.0, hue=CYAN, alpha=255):
    """Kristal melayang berfaset dengan glow."""
    s = size
    lay = Image.new("RGBA", (int(s * 2.4), int(s * 2.4)), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = s * 1.2
    top, bot = (c, c - s), (c, c + s)
    left, right = (c - s * 0.55, c - s * 0.1), (c + s * 0.55, c - s * 0.1)
    mid = (c, c - s * 0.1)
    _poly(d, [top, right, bot, left], fill=hue + (alpha,), outline=(255, 255, 255, alpha), width=2)
    _poly(d, [top, mid, left], fill=(255, 255, 255, int(alpha * 0.75)))
    _poly(d, [top, right, mid], fill=(200, 250, 255, int(alpha * 0.9)))
    _poly(d, [left, mid, bot], fill=(40, 160, 220, int(alpha * 0.9)))
    _poly(d, [mid, right, bot], fill=(110, 220, 255, int(alpha * 0.9)))
    d.line([top, bot], fill=(255, 255, 255, alpha), width=1)
    if angle:
        lay = lay.rotate(angle, resample=Image.BICUBIC)
    img.alpha_composite(lay, (int(cx - lay.size[0] / 2), int(cy - lay.size[1] / 2)))
    paste_glow(img, cx, cy, int(s * 1.7), hue, alpha=120)
    paste_glow(img, cx, cy, int(s * 0.8), (255, 255, 255), alpha=80)


def draw_planet(img, cx, cy, r, seed=5, ring=True):
    """Planet bercincin bergaya airbrush 80s."""
    lay = Image.new("RGBA", (int(r * 4.4), int(r * 3.2)), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c = (lay.size[0] / 2, lay.size[1] / 2)
    # badan planet: gradien pita terang khas airbrush
    body = vgrad(int(r * 2), int(r * 2), [
        (0.0, (255, 214, 170)), (0.25, (252, 152, 198)), (0.45, (196, 132, 238)),
        (0.6, (138, 188, 255)), (0.78, (252, 182, 216)), (1.0, (120, 104, 220))])
    mask = Image.new("L", body.size, 0)
    ImageDraw.Draw(mask).ellipse([0, 0, r * 2, r * 2], fill=255)
    # bayangan terminator lembut: hanya sisi kanan bawah yang meredup
    shade = Image.new("RGBA", body.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shade)
    sd.ellipse([r * 0.55, r * 0.35, r * 2.3, r * 2.3], fill=(10, 6, 44, 105))
    shade = shade.filter(ImageFilter.GaussianBlur(r * 0.22))
    body_rgba = body.convert("RGBA")
    body_rgba.alpha_composite(shade)
    lay.paste(body_rgba, (int(c[0] - r), int(c[1] - r)), mask)
    d.ellipse([c[0] - r, c[1] - r, c[0] + r, c[1] + r], outline=(255, 230, 250, 160), width=2)
    if ring:
        for i, (rr, col, wd) in enumerate([
                (1.85, (255, 220, 160, 200), 5), (1.68, (255, 170, 220, 170), 8),
                (1.5, (170, 230, 255, 190), 4), (1.36, (255, 240, 210, 220), 3)]):
            bbox = [c[0] - r * rr, c[1] - r * rr * 0.30, c[0] + r * rr, c[1] + r * rr * 0.30]
            d.arc(bbox, start=8, end=172, fill=col, width=wd)      # belakang
        # gambar ulang separuh depan cincin di atas planet
        for rr, col, wd in [(1.85, (255, 220, 160, 230), 5), (1.68, (255, 170, 220, 210), 8),
                            (1.5, (170, 230, 255, 230), 4), (1.36, (255, 240, 210, 255), 3)]:
            bbox = [c[0] - r * rr, c[1] - r * rr * 0.30, c[0] + r * rr, c[1] + r * rr * 0.30]
            d.arc(bbox, start=188, end=352, fill=col, width=wd)
    img.alpha_composite(lay, (int(cx - lay.size[0] / 2), int(cy - lay.size[1] / 2)))
    paste_glow(img, cx, cy, int(r * 1.9), (255, 170, 220), alpha=80)
    paste_glow(img, cx, cy, int(r * 1.1), (255, 220, 240), alpha=50)


def draw_monolith(img, cx, cy, w, hgt, tilt=0.0):
    """Monolit chrome mengambang dengan gradien perak-biru dan rim neon."""
    lay = Image.new("RGBA", (int(w * 1.6), int(hgt * 1.3)), (0, 0, 0, 0))
    grad = vgrad(int(w), int(hgt), [(0.0, CHROME_HI), (0.35, CHROME_MID),
                                     (0.55, (210, 235, 255)), (0.75, CHROME_LO),
                                     (1.0, (40, 50, 100))])
    x0, y0 = int(w * 0.3), int(hgt * 0.15)
    mask = Image.new("L", grad.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w, hgt], radius=int(w * 0.16), fill=255)
    lay.paste(grad.convert("RGBA"), (x0, y0), mask)
    d = ImageDraw.Draw(lay)
    d.rounded_rectangle([x0, y0, x0 + w, y0 + hgt], radius=int(w * 0.16),
                        outline=(230, 250, 255, 220), width=2)
    d.line([x0 + w * 0.2, y0 + 6, x0 + w * 0.2, y0 + hgt - 6], fill=(255, 255, 255, 160), width=3)
    d.line([x0 + w - 3, y0 + 8, x0 + w - 3, y0 + hgt - 8], fill=PINK + (200,), width=3)
    # garis sigil kecil di permukaan
    d.ellipse([x0 + w * 0.3, y0 + hgt * 0.32, x0 + w * 0.7, y0 + hgt * 0.32 + w * 0.4],
              outline=GOLD + (220,), width=2)
    if tilt:
        lay = lay.rotate(tilt, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(lay, (int(cx - lay.size[0] / 2), int(cy - lay.size[1] / 2)))


# ---------------------------------------------------------------- partikel
class Particles:
    def __init__(self, seed, n=90, area=(W, H), speed=(6, 26), colors=(ICE, GOLD, PINK, CYAN)):
        rng = np.random.default_rng(seed)
        self.n = n
        self.x = rng.random(n) * area[0]
        self.y = rng.random(n) * area[1]
        self.vx = rng.uniform(-6, 6, n)
        self.vy = rng.uniform(-speed[1], -speed[0], n)
        self.r = rng.uniform(1.2, 3.4, n)
        self.col = [colors[i] for i in rng.integers(0, len(colors), n)]
        self.tw = rng.uniform(0, 6.28, n)
        self.area = area

    def draw(self, img, t):
        d = ImageDraw.Draw(img, "RGBA")
        w, h = self.area
        for i in range(self.n):
            x = (self.x[i] + self.vx[i] * t + math.sin(t * 0.7 + self.tw[i]) * 8) % w
            y = (self.y[i] + self.vy[i] * t) % h
            a = int(120 + 110 * math.sin(t * 2.2 + self.tw[i]))
            r = self.r[i]
            d.ellipse([x - r, y - r, x + r, y + r], fill=self.col[i] + (a,))
            if r > 2.6:
                d.line([x - r * 2.2, y, x + r * 2.2, y], fill=self.col[i] + (a // 2,), width=1)
                d.line([x, y - r * 2.2, x, y + r * 2.2], fill=self.col[i] + (a // 2,), width=1)


# ---------------------------------------------------------------- kamera
def camera_frame(bg, zoom0, zoom1, pan_x, pan_y, t01):
    """Potong jendela kamera dari kanvas latar besar lalu skala ke 720x1280."""
    zoom = zoom0 + (zoom1 - zoom0) * t01
    cw, ch = W / zoom * (BG_W / W) / (BG_W / W), H / zoom  # jendela dalam koordinat bg
    cw = BG_W / zoom
    ch = BG_H / zoom
    cx = BG_W / 2 + pan_x * t01
    cy = BG_H / 2 + pan_y * t01
    x0 = min(max(cx - cw / 2, 0), BG_W - cw)
    y0 = min(max(cy - ch / 2, 0), BG_H - ch)
    crop = bg.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch)))
    return crop.resize((W, H), Image.LANCZOS).convert("RGBA")


# ---------------------------------------------------------------- shot-shot
PAL_MAGENTA = [(0.0, (10, 4, 36)), (0.35, (52, 16, 110)), (0.58, (140, 40, 160)),
               (0.76, (230, 90, 190)), (0.9, (120, 200, 255)), (1.0, (255, 240, 220))]
PAL_CYAN = [(0.0, (6, 6, 34)), (0.35, (24, 30, 110)), (0.58, (40, 110, 190)),
            (0.76, (90, 220, 240)), (0.9, (190, 160, 255)), (1.0, (255, 250, 230))]
PAL_GOLD = [(0.0, (14, 6, 40)), (0.35, (70, 26, 120)), (0.58, (170, 70, 150)),
            (0.76, (250, 160, 110)), (0.9, (255, 220, 150)), (1.0, (255, 250, 235))]


def shot1_bg():
    img = nebula(BG_W, BG_H, SEED + 1, PAL_MAGENTA, core_xy=(0.5, 0.30))
    add_stars(img, SEED + 11, 320)
    # planet dinaikkan dan sedikit dikecilkan supaya cincinnya tidak
    # bertabrakan dengan lingkaran sigil halo di belakang hood
    draw_planet(img, BG_W * 0.5, BG_H * 0.215, 185)
    draw_monolith(img, BG_W * 0.14, BG_H * 0.42, 74, 300, tilt=6)
    draw_monolith(img, BG_W * 0.87, BG_H * 0.36, 58, 230, tilt=-8)
    draw_monolith(img, BG_W * 0.78, BG_H * 0.58, 40, 150, tilt=4)
    # tanah kristal gelap di bawah
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, BG_H * 0.86), (BG_W * 0.3, BG_H * 0.80), (BG_W * 0.62, BG_H * 0.845),
               (BG_W, BG_H * 0.80), (BG_W, BG_H), (0, BG_H)], fill=(14, 8, 44, 255))
    d.line([(0, BG_H * 0.86), (BG_W * 0.3, BG_H * 0.80), (BG_W * 0.62, BG_H * 0.845),
            (BG_W, BG_H * 0.80)], fill=CYAN + (160,), width=3)
    return img


def shot1(t, bg, parts):
    f = camera_frame(bg, 1.06, 1.16, -14, 10, t / SHOT_LEN)
    # halo sigil emas di belakang hood: pusat diturunkan ke garis mata
    # karakter dan radius dirapikan agar bersih dari cincin planet
    paste_sigil(f, W * 0.5, H * 0.435, 205, GOLD, angle=t * 7, alpha=255, rings=3)
    paste_glow(f, W * 0.5, H * 0.435, 240, GOLD, alpha=85)
    paste_glow(f, W * 0.5, H * 0.435, 120, (255, 240, 200), alpha=55)
    draw_wanderer(f, W * 0.5, H * 0.94, 640, arm="hold", phase=t / SHOT_LEN, staff_glow=1.0)
    parts.draw(f, t)
    return f


def shot2_bg():
    img = nebula(BG_W, BG_H, SEED + 2, PAL_CYAN, core_xy=(0.5, 0.30))
    add_stars(img, SEED + 12, 300)
    d = ImageDraw.Draw(img, "RGBA")
    horizon = BG_H * 0.52
    # lautan bintang: titik-titik di bawah horizon
    rng = np.random.default_rng(SEED + 22)
    for _ in range(500):
        x = rng.random() * BG_W
        y = horizon + rng.random() ** 1.6 * (BG_H - horizon)
        b = int(rng.integers(60, 200))
        d.point((x, y), fill=(200, 235, 255, b))
    # grid horizon neon 80s
    for i in range(1, 9):
        y = horizon + (i ** 1.7) * 9
        d.line([(0, y), (BG_W, y)], fill=(255, 80, 200, 70), width=2)
    vx = BG_W * 0.5
    for i in range(-8, 9):
        d.line([(vx + i * 14, horizon), (vx + i * 130, BG_H)], fill=(255, 80, 200, 60), width=2)
    # causeway chrome reflektif
    cw_top, cw_bot = 60, 330
    d.polygon([(vx - cw_top, horizon), (vx + cw_top, horizon),
               (vx + cw_bot, BG_H), (vx - cw_bot, BG_H)], fill=(120, 150, 200, 255))
    for i in range(14):
        f0 = i / 14
        y = horizon + f0 ** 1.5 * (BG_H - horizon)
        half = cw_top + (cw_bot - cw_top) * f0 ** 1.5
        d.line([(vx - half, y), (vx + half, y)], fill=(235, 248, 255, 170), width=2)
    d.line([(vx - cw_top, horizon), (vx - cw_bot, BG_H)], fill=CYAN + (255,), width=4)
    d.line([(vx + cw_top, horizon), (vx + cw_bot, BG_H)], fill=PINK + (255,), width=4)
    d.line([(vx, horizon), (vx, BG_H)], fill=(255, 255, 255, 120), width=3)
    # gerbang kristal di ujung: kristal lebih besar, glow diturunkan
    # supaya fasetnya tetap terbaca sebagai gerbang, bukan gumpalan cahaya
    draw_crystal(img, vx - 115, horizon - 70, 115, angle=-8)
    draw_crystal(img, vx + 115, horizon - 70, 115, angle=8)
    draw_crystal(img, vx, horizon - 175, 70, angle=0, hue=(255, 190, 240))
    paste_glow(img, vx, horizon - 100, 160, CYAN, alpha=50)
    draw_planet(img, BG_W * 0.16, BG_H * 0.16, 70, ring=True)
    return img


def shot2(t, bg, parts):
    f = camera_frame(bg, 1.05, 1.22, 0, 26, t / SHOT_LEN)
    # pengembara berjalan menjauh di causeway, membesar perlahan (kamera maju)
    s = 0.62 + 0.30 * (t / SHOT_LEN)
    draw_wanderer(f, W * 0.5, H * (0.66 + 0.16 * (t / SHOT_LEN)), 520 * s,
                  arm="hold", phase=t * 0.9, back=True, staff_glow=0.8)
    parts.draw(f, t)
    return f


def shot3_bg():
    img = nebula(BG_W, BG_H, SEED + 3, PAL_MAGENTA, core_xy=(0.62, 0.42))
    add_stars(img, SEED + 13, 240)
    return img


def shot3(t, bg, parts):
    f = camera_frame(bg, 1.08, 1.18, 12, -8, t / SHOT_LEN)
    cx, cy = W * 0.62, H * 0.40
    pulse = 0.5 + 0.5 * math.sin(t * 2.4)
    # cincin sigil berlapis menyala mengelilingi kristal
    paste_sigil(f, cx, cy, 215, GOLD, angle=t * 16, alpha=int(190 + 60 * pulse), rings=3)
    paste_sigil(f, cx, cy, 150, CYAN, angle=-t * 24, alpha=200, rings=2)
    paste_glow(f, cx, cy, 190, CYAN, alpha=int(80 + 70 * pulse))
    draw_crystal(f, cx, cy, 120, angle=math.sin(t * 0.8) * 6)
    # percikan bintang dari kristal
    rng = np.random.default_rng(SEED + 33)
    d = ImageDraw.Draw(f, "RGBA")
    for i in range(26):
        a = rng.random() * 6.28
        rr = (t * 60 + rng.random() * 160) % 200
        x, y = cx + math.cos(a) * rr, cy + math.sin(a) * rr * 0.9
        al = int(230 * (1 - rr / 200))
        d.ellipse([x - 2.4, y - 2.4, x + 2.4, y + 2.4], fill=(255, 240, 190, al))
    # pengembara besar di sisi kiri, tangan meraih kristal
    draw_wanderer(f, W * 0.20, H * 0.97, 700, arm="reach", phase=t / SHOT_LEN, staff_glow=0.7)
    parts.draw(f, t)
    return f


def shot4_bg():
    img = nebula(BG_W, BG_H, SEED + 4, PAL_CYAN, core_xy=(0.5, 0.38))
    add_stars(img, SEED + 14, 340)
    # berkas cahaya volumetrik: digambar di layer terpisah lalu diblur lebar
    # supaya tepinya meleleh tembus cahaya, bukan pita keras
    beam = Image.new("RGBA", (BG_W, BG_H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(beam)
    for (x0, col) in [(0.0, CYAN), (0.88, PINK)]:
        bd.polygon([(BG_W * x0, 0), (BG_W * (x0 + 0.17), 0),
                    (BG_W * 0.62, BG_H * 0.46), (BG_W * 0.42, BG_H * 0.46)],
                   fill=col + (52,))
        bd.polygon([(BG_W * (x0 + 0.045), 0), (BG_W * (x0 + 0.11), 0),
                    (BG_W * 0.56, BG_H * 0.46), (BG_W * 0.48, BG_H * 0.46)],
                   fill=(255, 255, 255, 58))
    beam = beam.filter(ImageFilter.GaussianBlur(38))
    img.alpha_composite(beam)
    # inti berkas kedua yang lebih sempit dan lebih lembut untuk kedalaman
    beam2 = Image.new("RGBA", (BG_W, BG_H), (0, 0, 0, 0))
    bd2 = ImageDraw.Draw(beam2)
    for (x0, col) in [(0.06, ICE), (0.92, (255, 210, 240))]:
        bd2.polygon([(BG_W * x0, 0), (BG_W * (x0 + 0.05), 0),
                     (BG_W * 0.53, BG_H * 0.46), (BG_W * 0.49, BG_H * 0.46)],
                    fill=col + (70,))
    beam2 = beam2.filter(ImageFilter.GaussianBlur(16))
    img.alpha_composite(beam2)
    d = ImageDraw.Draw(img, "RGBA")
    # platform kristal bawah
    d.polygon([(BG_W * 0.18, BG_H * 0.84), (BG_W * 0.82, BG_H * 0.84),
               (BG_W * 0.7, BG_H * 0.92), (BG_W * 0.3, BG_H * 0.92)], fill=(30, 40, 90, 255))
    d.line([(BG_W * 0.18, BG_H * 0.84), (BG_W * 0.82, BG_H * 0.84)], fill=CYAN + (220,), width=4)
    draw_crystal(img, BG_W * 0.2, BG_H * 0.80, 46, angle=-12)
    draw_crystal(img, BG_W * 0.8, BG_H * 0.80, 46, angle=12)
    return img


def shot4(t, bg, parts):
    f = camera_frame(bg, 1.05, 1.14, 0, -14, t / SHOT_LEN)
    cx, cy = W * 0.5, H * 0.36
    # oktahedron chrome raksasa berputar perlahan
    ang = t * 0.35
    rx, ry = 215, 265
    top, bot = (cx, cy - ry), (cx, cy + ry)
    left, right = (cx - rx, cy), (cx + rx, cy)
    midx = cx + math.sin(ang) * rx * 0.35
    mid = (midx, cy)
    d = ImageDraw.Draw(f, "RGBA")
    _poly(d, [top, left, mid], fill=(210, 232, 255, 255), outline=(255, 255, 255, 255), width=2)
    _poly(d, [top, mid, right], fill=(140, 175, 225, 255), outline=(255, 255, 255, 255), width=2)
    _poly(d, [left, bot, mid], fill=(90, 115, 180, 255), outline=(255, 255, 255, 255), width=2)
    _poly(d, [mid, bot, right], fill=(60, 80, 145, 255), outline=(255, 255, 255, 255), width=2)
    d.line([top, bot], fill=(255, 255, 255, 200), width=2)
    d.line([left, right], fill=(255, 255, 255, 160), width=2)
    # kilau bergerak di faset
    gx = cx + math.sin(ang * 1.7) * rx * 0.4
    paste_glow(f, gx, cy - ry * 0.4, 90, (255, 255, 255), alpha=90)
    paste_glow(f, cx, cy + ry * 0.85, 150, CYAN, alpha=110)
    paste_sigil(f, cx, cy, 290, GOLD, angle=t * 5, alpha=120, rings=2)
    # pecahan chrome kecil mengorbit oktahedron
    for i in range(10):
        a = t * (0.45 + i * 0.05) + i * 0.63
        orx, ory = rx + 62 + math.sin(t * 0.9 + i * 1.7) * 16, ry * 0.72 + 40
        x, y = cx + math.cos(a) * orx, cy + math.sin(a) * ory
        s = 10 + (i % 3) * 6
        _poly(d, [(x, y - s), (x + s * 0.7, y), (x, y + s), (x - s * 0.7, y)],
              fill=CHROME_MID + (255,), outline=(255, 255, 255, 255), width=1)
        d.line([(x, y - s), (x, y + s)], fill=(255, 255, 255, 200), width=1)
    # pengembara di platform diperbesar supaya siluetnya terbaca di 248px,
    # tetap terasa kecil di hadapan oktahedron raksasa
    paste_glow(f, W * 0.5, H * 0.70, 120, CYAN, alpha=55)
    draw_wanderer(f, W * 0.5, H * 0.85, 330, arm="hold", phase=t / SHOT_LEN, back=True, staff_glow=1.3)
    parts.draw(f, t)
    return f


def shot5_bg():
    img = nebula(BG_W, BG_H, SEED + 5, PAL_MAGENTA, core_xy=(0.45, 0.35))
    add_stars(img, SEED + 15, 300)
    draw_planet(img, BG_W * 0.82, BG_H * 0.15, 80)
    # platform kristal tempat pengembara menonton
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, BG_H * 0.88), (BG_W * 0.42, BG_H * 0.84), (BG_W * 0.36, BG_H),
               (0, BG_H)], fill=(22, 16, 64, 255))
    d.line([(0, BG_H * 0.88), (BG_W * 0.42, BG_H * 0.84)], fill=CYAN + (200,), width=3)
    draw_crystal(img, BG_W * 0.10, BG_H * 0.83, 55, angle=-10)
    draw_crystal(img, BG_W * 0.34, BG_H * 0.815, 40, angle=14, hue=(255, 190, 240))
    return img


def shot5(t, bg, parts):
    f = camera_frame(bg, 1.06, 1.13, -16, 0, t / SHOT_LEN)
    # ular pita aurora: badan gelombang sine tembus cahaya. Badan dibuat
    # jauh lebih tebal dan kepala ditahan di dalam frame supaya makhluk
    # ini terbaca sebagai karakter kedua, bukan garis tipis.
    d = ImageDraw.Draw(f, "RGBA")
    n = 60
    pts = []
    for i in range(n + 1):
        s = i / n
        x = W * (0.03 + 0.74 * s)
        y = H * 0.36 + math.sin(s * 4.6 - t * 1.6) * 135 + math.sin(s * 2.0 + t * 0.7) * 45
        pts.append((x, y, s))
    # sirip cahaya besar berlapis di sepanjang badan: punggung + perut
    for i in range(3, n, 4):
        x, y, s = pts[i]
        fin = 105 * (1 - abs(s - 0.5)) + 26
        d.polygon([(x, y - 16), (x - 30, y - fin), (x + 32, y - 10)], fill=(120, 255, 220, 115))
        d.polygon([(x, y - 16), (x - 14, y - fin * 0.62), (x + 18, y - 10)], fill=(190, 255, 240, 130))
        d.polygon([(x, y + 16), (x - 24, y + fin * 0.85), (x + 26, y + 10)], fill=(255, 140, 230, 105))
        d.polygon([(x, y + 16), (x - 10, y + fin * 0.55), (x + 14, y + 10)], fill=(255, 200, 245, 120))
    # badan: pita jauh lebih tebal bergradasi aurora berlapis (glow, badan, perut terang)
    cols = [(90, 255, 210), (110, 220, 255), (200, 140, 255), (255, 140, 220)]
    for i in range(n):
        x1, y1, s1 = pts[i]
        x2, y2, s2 = pts[i + 1]
        wd = int(80 * (1 - abs(s1 - 0.45) * 0.8) + 16)
        cidx = min(3, int(s1 * 4))
        d.line([(x1, y1), (x2, y2)], fill=cols[cidx] + (66,), width=wd + 34)
    for i in range(n):
        x1, y1, s1 = pts[i]
        x2, y2, s2 = pts[i + 1]
        wd = int(80 * (1 - abs(s1 - 0.45) * 0.8) + 16)
        cidx = min(3, int(s1 * 4))
        d.line([(x1, y1), (x2, y2)], fill=cols[cidx] + (232,), width=wd)
    # pita sisik: garis melintang sangat lembut memberi volume tanpa kesan bersegmen kasar
    for i in range(2, n, 4):
        x, y, s = pts[i]
        wd = int(80 * (1 - abs(s - 0.45) * 0.8) + 16)
        d.line([(x, y - wd * 0.40), (x, y + wd * 0.40)], fill=(255, 255, 255, 34), width=2)
    for i in range(n):
        x1, y1, s1 = pts[i]
        x2, y2, s2 = pts[i + 1]
        d.line([(x1, y1 - 14), (x2, y2 - 14)], fill=(255, 255, 255, 185), width=10)
        d.line([(x1, y1 + 15), (x2, y2 + 15)], fill=(255, 240, 255, 110), width=8)
    # kepala jauh lebih besar: moncong, tanduk kristal ganda, mata amber terbaca
    hx, hy, _ = pts[-1]
    d.ellipse([hx - 58, hy - 42, hx + 66, hy + 42], fill=(170, 242, 255, 245))
    d.ellipse([hx - 58, hy - 42, hx + 66, hy + 42], outline=(255, 255, 255, 255), width=3)
    d.ellipse([hx + 22, hy - 8, hx + 68, hy + 30], fill=(205, 250, 255, 245))
    d.line([(hx + 40, hy + 22), (hx + 62, hy + 18)], fill=(90, 160, 210, 255), width=3)
    # sirip pipi cahaya
    d.polygon([(hx - 30, hy + 6), (hx - 66, hy + 44), (hx - 16, hy + 30)], fill=(255, 140, 230, 150))
    d.polygon([(hx - 34, hy - 8), (hx - 70, hy - 30), (hx - 18, hy - 24)], fill=(120, 255, 220, 150))
    # tanduk kristal besar berfaset
    _poly(d, [(hx + 14, hy - 32), (hx + 52, hy - 108), (hx + 38, hy - 24)], fill=CYAN + (255,), outline=(255, 255, 255, 255), width=2)
    _poly(d, [(hx + 14, hy - 32), (hx + 52, hy - 108), (hx + 30, hy - 30)], fill=(230, 255, 255, 255))
    _poly(d, [(hx - 18, hy - 32), (hx - 10, hy - 94), (hx + 8, hy - 24)], fill=(255, 190, 240, 255), outline=(255, 255, 255, 255), width=2)
    _poly(d, [(hx - 18, hy - 32), (hx - 10, hy - 94), (hx - 4, hy - 28)], fill=(255, 240, 252, 255))
    # mata amber besar dengan glow
    d.ellipse([hx + 14, hy - 20, hx + 44, hy + 10], fill=(255, 176, 66, 110))
    d.ellipse([hx + 20, hy - 14, hx + 42, hy + 8], fill=(255, 220, 130, 255))
    d.ellipse([hx + 27, hy - 7, hx + 37, hy + 3], fill=(40, 20, 60, 255))
    d.ellipse([hx + 29, hy - 6, hx + 33, hy - 2], fill=(255, 255, 255, 255))
    paste_glow(f, hx, hy, 140, CYAN, alpha=100)
    # ekor bercahaya
    tx, ty, _ = pts[0]
    paste_glow(f, tx, ty, 60, (120, 255, 210), alpha=100)
    # pengembara menonton dari platform, diperbesar agar terbaca
    paste_glow(f, W * 0.24, H * 0.72, 110, (255, 140, 220), alpha=45)
    draw_wanderer(f, W * 0.24, H * 0.885, 385, arm="hold", phase=t / SHOT_LEN, back=True, staff_glow=1.0)
    parts.draw(f, t)
    return f


def shot6_bg():
    img = nebula(BG_W, BG_H, SEED + 6, PAL_GOLD, core_xy=(0.5, 0.40))
    add_stars(img, SEED + 16, 280)
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, BG_H * 0.88), (BG_W * 0.5, BG_H * 0.83), (BG_W, BG_H * 0.88),
               (BG_W, BG_H), (0, BG_H)], fill=(16, 10, 48, 255))
    d.line([(0, BG_H * 0.88), (BG_W * 0.5, BG_H * 0.83), (BG_W, BG_H * 0.88)],
           fill=GOLD + (170,), width=3)
    return img


def shot6(t, bg, parts):
    f = camera_frame(bg, 1.07, 1.17, 0, 8, t / SHOT_LEN)
    cx, cy = W * 0.5, H * 0.44
    open_f = min(1.0, 0.25 + t / SHOT_LEN * 0.95)     # portal membuka
    # cincin sigil konsentris
    paste_sigil(f, cx, cy, 255, GOLD, angle=t * 20, alpha=240, rings=3)
    paste_sigil(f, cx, cy, 185, CYAN, angle=-t * 30, alpha=220, rings=2)
    paste_sigil(f, cx, cy, 120, PINK, angle=t * 42, alpha=200, rings=2)
    # portal spiral di tengah: diperbesar supaya payoff rapalan terasa
    d = ImageDraw.Draw(f, "RGBA")
    pr = 125 * open_f
    for arm_i in range(3):
        pts = []
        for k in range(40):
            s = k / 40
            a = arm_i * 2.09 + s * 5.5 - t * 2.6
            rr = pr * s
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
        d.line(pts, fill=CYAN + (150,), width=12)
        d.line(pts, fill=(255, 240, 200, 240), width=5)
    paste_glow(f, cx, cy, int(155 * open_f + 30), (255, 230, 170), alpha=int(100 + 95 * open_f))
    paste_glow(f, cx, cy, int(70 * open_f + 16), (255, 255, 255), alpha=int(120 * open_f))
    # pecahan chrome mengorbit
    for i in range(9):
        a = t * (0.7 + i * 0.06) + i * 0.7
        rr = 215 + math.sin(t * 1.3 + i) * 22
        x, y = cx + math.cos(a) * rr, cy + math.sin(a) * rr * 0.92
        s = 13 + (i % 3) * 5
        _poly(d, [(x, y - s), (x + s * 0.7, y), (x, y + s), (x - s * 0.7, y)],
              fill=CHROME_MID + (255,), outline=(255, 255, 255, 255), width=1)
    draw_wanderer(f, W * 0.5, H * 0.96, 600, arm="up", phase=t / SHOT_LEN, staff_glow=1.4)
    parts.draw(f, t)
    return f


def shot7_bg():
    img = nebula(BG_W, BG_H, SEED + 7, PAL_CYAN, core_xy=(0.5, 0.5), core_r=0.4)
    add_stars(img, SEED + 17, 200)
    return img


def shot7(t, bg, parts):
    f = camera_frame(bg, 1.15, 1.05, 0, 0, t / SHOT_LEN)
    cx, cy = W * 0.5, H * 0.44
    d = ImageDraw.Draw(f, "RGBA")
    # pusaran nebula di pusat terowongan: spiral magenta-cyan berputar
    for arm_i in range(3):
        pts = []
        for k in range(46):
            s = k / 46
            a = arm_i * 2.09 + s * 6.2 - t * 1.9
            rr = 12 + s * 190
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr * 1.12))
        d.line(pts, fill=(255, 120, 210, 120), width=16)
        d.line(pts, fill=CYAN + (150,), width=9)
        d.line(pts, fill=(255, 246, 220, 230), width=4)
    paste_glow(f, cx, cy, 190, (255, 150, 225), alpha=90)
    paste_glow(f, cx, cy, 110, CYAN, alpha=110)
    # terowongan cincin chrome mendekat dengan highlight gradasi:
    # badan chrome, garis putih tipis di sisi terang, bayangan biru di sisi gelap
    for i in range(9):
        s = ((i / 9) + t * 0.22) % 1.0
        r = 30 + s * s * 620
        a = int(255 * (1 - s * 0.5))
        wd = max(3, int(4 + s * 18))
        col = CHROME_MID if i % 2 == 0 else (255, 190, 230)
        bbox = [cx - r, cy - r * 1.18, cx + r, cy + r * 1.18]
        d.ellipse(bbox, outline=col + (a,), width=wd)
        d.arc(bbox, start=200, end=330, fill=(255, 255, 255, a), width=max(2, wd // 3))
        d.arc(bbox, start=20, end=150, fill=(70, 90, 160, a), width=max(2, wd // 3))
        d.arc(bbox, start=240, end=300, fill=(255, 255, 255, 255), width=2)
    # streak bintang radial: lebih rapat, terutama menumpuk di tepi frame
    rng = np.random.default_rng(SEED + 77)
    for i in range(90):
        a = rng.random() * 6.28
        s = (rng.random() + t * 0.5) % 1.0
        r1 = 40 + s * 560
        r2 = r1 + 26 + s * 80
        x1, y1 = cx + math.cos(a) * r1, cy + math.sin(a) * r1 * 1.18
        x2, y2 = cx + math.cos(a) * r2, cy + math.sin(a) * r2 * 1.18
        edge_boost = 1.0 if (x2 < W * 0.18 or x2 > W * 0.82 or y2 < H * 0.14 or y2 > H * 0.86) else 0.55
        d.line([(x1, y1), (x2, y2)], fill=(255, 255, 255, int(215 * (1 - s * 0.7) * edge_boost)), width=2)
    paste_glow(f, cx, cy, 150, CYAN, alpha=80)
    # pengembara meluncur miring, diperbesar dengan rim light kuat dari portal:
    # halo cyan-magenta di belakang tubuh + jejak cahaya tongkat
    bob = math.sin(t * 2.0) * 12
    paste_glow(f, W * 0.5, H * 0.56 + bob, 230, CYAN, alpha=95)
    paste_glow(f, W * 0.44, H * 0.58 + bob, 170, (255, 130, 215), alpha=60)
    d.line([(W * 0.60, H * 0.52 + bob), (W * 0.72, H * 0.72 + bob)], fill=CYAN + (150,), width=7)
    d.line([(W * 0.60, H * 0.52 + bob), (W * 0.72, H * 0.72 + bob)], fill=(255, 255, 255, 190), width=3)
    draw_wanderer(f, W * 0.5, H * 0.74 + bob, 540, arm="fly", phase=t / SHOT_LEN,
                  tilt=-14, staff_glow=1.5)
    parts.draw(f, t)
    return f


def title_text(img, t):
    """Judul chrome 'ASTRAL AGE' + subjudul, muncul memudar masuk."""
    a_in = min(1.0, max(0.0, (t - 0.8) / 1.2))
    if a_in <= 0:
        return
    lay = Image.new("RGBA", (W, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    text = "ASTRAL AGE"
    # ukur lebar dengan letterspacing manual, lalu kecilkan font bila
    # judul melewati 90% lebar frame supaya tidak pernah terpotong tepi
    spacing = 10
    size = 92
    while size > 40:
        fnt = font(FONT_SERIF, size)
        widths = [d.textlength(ch, font=fnt) for ch in text]
        total = sum(widths) + spacing * (len(text) - 1)
        if total <= W * 0.90:
            break
        size -= 6
    x = (W - total) / 2
    # mask teks -> isi gradien chrome
    mask = Image.new("L", (W, 300), 0)
    md = ImageDraw.Draw(mask)
    xx = x
    for ch, wd in zip(text, widths):
        md.text((xx, 30), ch, font=fnt, fill=255)
        xx += wd + spacing
    grad = vgrad(W, 300, [(0.0, (255, 255, 255)), (0.3, (170, 220, 255)),
                          (0.52, (90, 140, 220)), (0.62, (240, 250, 255)),
                          (0.8, (255, 210, 140)), (1.0, (200, 120, 60))])
    lay.paste(grad.convert("RGBA"), (0, 0), mask)
    # garis bawah emas + subjudul
    d = ImageDraw.Draw(lay)
    d.line([(W * 0.22, 168), (W * 0.78, 168)], fill=GOLD + (255,), width=3)
    for sx in (W * 0.22, W * 0.78):
        d.ellipse([sx - 5, 163, sx + 5, 173], fill=GOLD + (255,))
    sub = font(FONT_SANS, 34)
    stext = "t h e   s t a r - m a g i c   p i l o t"
    sw = d.textlength(stext, font=sub)
    d.text(((W - sw) / 2 + 2, 188), stext, font=sub, fill=(10, 6, 30, 255))
    d.text(((W - sw) / 2, 186), stext, font=sub, fill=(230, 244, 255, 255))
    glow = lay.filter(ImageFilter.GaussianBlur(6))
    out = Image.alpha_composite(glow, lay)
    out.putalpha(out.getchannel("A").point(lambda v: int(v * a_in)))
    img.alpha_composite(out, (0, H - 330))


def shot8_bg():
    img = nebula(BG_W, BG_H, SEED + 8, PAL_GOLD, core_xy=(0.5, 0.34))
    add_stars(img, SEED + 18, 340)
    draw_planet(img, BG_W * 0.5, BG_H * 0.30, 170)
    draw_monolith(img, BG_W * 0.10, BG_H * 0.52, 52, 200, tilt=5)
    draw_monolith(img, BG_W * 0.90, BG_H * 0.50, 52, 200, tilt=-5)
    d = ImageDraw.Draw(img, "RGBA")
    d.polygon([(0, BG_H * 0.90), (BG_W * 0.5, BG_H * 0.86), (BG_W, BG_H * 0.90),
               (BG_W, BG_H), (0, BG_H)], fill=(14, 8, 44, 255))
    d.line([(0, BG_H * 0.90), (BG_W * 0.5, BG_H * 0.86), (BG_W, BG_H * 0.90)],
           fill=GOLD + (180,), width=3)
    return img


def shot8(t, bg, parts):
    f = camera_frame(bg, 1.10, 1.18, 0, 6, t / SHOT_LEN)
    # mandala sigil raksasa di belakang pengembara
    paste_sigil(f, W * 0.5, H * 0.40, 270, GOLD, angle=t * 6, alpha=255, rings=3)
    paste_sigil(f, W * 0.5, H * 0.40, 195, CYAN, angle=-t * 9, alpha=190, rings=2)
    paste_glow(f, W * 0.5, H * 0.40, 290, GOLD, alpha=80)
    paste_glow(f, W * 0.5, H * 0.40, 140, (255, 240, 200), alpha=50)
    draw_wanderer(f, W * 0.5, H * 0.90, 590, arm="hold", phase=t / SHOT_LEN, staff_glow=1.5)
    parts.draw(f, t)
    title_text(f, t)
    return f


SHOTS = [
    (shot1_bg, shot1), (shot2_bg, shot2), (shot3_bg, shot3), (shot4_bg, shot4),
    (shot5_bg, shot5), (shot6_bg, shot6), (shot7_bg, shot7), (shot8_bg, shot8),
]

# vignette + grain halus (dihitung sekali)
_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
_vig = np.clip(1.12 - np.sqrt(((_xx / W - 0.5) * 1.45) ** 2 +
                              ((_yy / H - 0.5) * 1.2) ** 2), 0.55, 1.0).astype(np.float32)
_grain_rng = np.random.default_rng(SEED + 99)
# grain diperhalus supaya still bersih dan sheet JPEG tetap ringan
_grains = [(_grain_rng.normal(0, 1.5, (H, W)).astype(np.float32)) for _ in range(6)]


def post(frame_img, frame_idx):
    arr = np.asarray(frame_img.convert("RGB"), dtype=np.float32)
    arr *= _vig[..., None]
    arr += _grains[frame_idx % 6][..., None]
    return np.clip(arr, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------- audio
def synth_audio(path):
    """Pads dreamy 80s + arpeggio bell + pulse sub, stereo 44,1 kHz."""
    sr = 44100
    n = int(sr * DURATION)
    t = np.arange(n) / sr
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)
    # progresi akor 9: C maj9, A min9, F maj9, E min9, D min9, C maj9, F maj9, G9->C
    chords = [
        [130.81, 196.00, 246.94, 329.63, 587.33],
        [110.00, 164.81, 261.63, 329.63, 493.88],
        [87.31, 130.81, 220.00, 329.63, 392.00],
        [82.41, 123.47, 196.00, 293.66, 370.00],
        [73.42, 110.00, 174.61, 261.63, 329.63],
        [130.81, 196.00, 246.94, 329.63, 587.33],
        [87.31, 130.81, 220.00, 329.63, 392.00],
        [98.00, 146.83, 246.94, 349.23, 440.00],
    ]
    chord_len = DURATION / len(chords)
    for ci, chord in enumerate(chords):
        start = int(ci * chord_len * sr)
        end = int((ci + 1) * chord_len * sr)
        seg_t = t[start:end] - t[start]
        env = np.minimum(1.0, seg_t / 1.6) * np.minimum(1.0, (chord_len - seg_t) / 1.2 + 0.25)
        env = np.clip(env, 0, 1)
        for fi, fr in enumerate(chord):
            for det, gain, pan in [(0.0, 0.16, 0.0), (0.6, 0.08, -0.4), (-0.6, 0.08, 0.4)]:
                ph = 2 * np.pi * (fr + det) * seg_t + fi * 0.7
                wave_ = np.sin(ph) + 0.35 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)
                lfo = 0.85 + 0.15 * np.sin(2 * np.pi * 0.07 * seg_t + fi)
                sig = wave_ * gain * env * lfo
                left[start:end] += sig * (1 - max(pan, 0) * 0.6)
                right[start:end] += sig * (1 + min(pan, 0) * 0.6)
        # pulse sub halus di root
        root = chord[0] / 2
        pulse = np.sin(2 * np.pi * root * seg_t) * 0.10 * env * (0.6 + 0.4 * np.sin(2 * np.pi * 0.5 * seg_t))
        left[start:end] += pulse
        right[start:end] += pulse
    # arpeggio bell pentatonik
    rng = np.random.default_rng(SEED + 55)
    scale = [523.25, 587.33, 659.25, 783.99, 880.00, 1046.50, 1174.66]
    step = 0.375
    idx = 2
    tt = 0.4
    while tt < DURATION - 1.0:
        idx = int(np.clip(idx + rng.integers(-2, 3), 0, len(scale) - 1))
        fr = scale[idx]
        s0 = int(tt * sr)
        ln = int(1.4 * sr)
        seg = np.arange(min(ln, n - s0)) / sr
        bell = (np.sin(2 * np.pi * fr * seg) + 0.4 * np.sin(2 * np.pi * fr * 2.76 * seg)) * np.exp(-seg * 3.2) * 0.11
        pan = rng.uniform(-0.5, 0.5)
        left[s0:s0 + len(seg)] += bell * (1 - max(pan, 0) * 0.5)
        right[s0:s0 + len(seg)] += bell * (1 + min(pan, 0) * 0.5)
        tt += step * rng.choice([1, 1, 1, 2])
    # shimmer tinggi sesekali
    for _ in range(26):
        s0 = int(rng.uniform(0.5, DURATION - 2) * sr)
        fr = rng.choice([1567.98, 2093.0, 2637.0])
        seg = np.arange(int(1.8 * sr)) / sr
        sh = np.sin(2 * np.pi * fr * seg) * np.exp(-seg * 2.0) * 0.03
        left[s0:s0 + len(seg)] += sh
        right[s0:s0 + len(seg)] += sh
    # fade ujung + normalisasi puncak -3 dB
    fade = int(0.4 * sr)
    ramp_f = np.linspace(0, 1, fade)
    left[:fade] *= ramp_f
    right[:fade] *= ramp_f
    left[-fade:] *= ramp_f[::-1]
    right[-fade:] *= ramp_f[::-1]
    peak = max(np.max(np.abs(left)), np.max(np.abs(right)), 1e-6)
    g = 10 ** (-3 / 20) / peak
    stereo = np.stack([left * g, right * g], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- render
def render():
    print("mensintesis audio ...", flush=True)
    synth_audio(TMP_WAV)
    print("menyiapkan latar 8 shot ...", flush=True)
    bgs = [prep() for prep, _ in SHOTS]
    parts = [Particles(SEED + 200 + i, n=80) for i in range(N_SHOTS)]

    cmd = [
        "ffmpeg", "-v", "error", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
        "-i", "-",
        "-i", TMP_WAV,
        "-c:v", "libx264", "-preset", "medium", "-crf", "20",
        "-maxrate", "3800k", "-bufsize", "7600k",
        "-pix_fmt", "yuv420p", "-profile:v", "high",
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100",
        "-t", str(DURATION), "-movflags", "+faststart",
        OUT_MP4,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(DURATION * FPS)
    try:
        for fi in range(total):
            t = fi / FPS
            k = min(int(t // SHOT_LEN), N_SHOTS - 1)
            lt = t - k * SHOT_LEN
            frame = SHOTS[k][1](lt, bgs[k], parts[k])
            if lt > SHOT_LEN - FADE and k < N_SHOTS - 1:
                nxt = SHOTS[k + 1][1](lt - (SHOT_LEN - FADE), bgs[k + 1], parts[k + 1])
                a = (lt - (SHOT_LEN - FADE)) / FADE
                frame = Image.blend(frame, nxt, a)
            proc.stdin.write(post(frame, fi).tobytes())
            if fi % 120 == 0:
                print(f"frame {fi}/{total}", flush=True)
    finally:
        proc.stdin.close()
        proc.wait()
    if proc.returncode != 0:
        sys.exit(f"ffmpeg gagal: kode {proc.returncode}")
    os.remove(TMP_WAV)
    print(f"selesai: {OUT_MP4} ({os.path.getsize(OUT_MP4) / 1e6:.1f} MB)")


if __name__ == "__main__":
    render()
