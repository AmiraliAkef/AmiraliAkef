"""Renders the ART part of the profile banner (no text): full orbit in real colors -> zoom into the tiny
walker -> walker turns into Amirali in green -> holds -> dissolves back to the orbit.

Run this locally, once, whenever the art changes. It needs the two source images, which are NOT committed:
    python3 banner/make_base.py path/to/rings.jpg path/to/me_cut.png

Writes (committed): banner/base/{desktop,mobile}{,-light}.mp4, banner/base/still_{desktop,mobile}{,-light}.png
and banner/base/timeline.json (dark = GitHub dark page #0d1117, -light = white page).  banner/compose.py then adds the live terminal text.
"""
import json
import os
import subprocess
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

COLS, ROWS = 240, 68          # character grid
CW, CH = 8, 14                # cell size in px (frame = 1920 x 952)
FW, FH = COLS * CW, ROWS * CH
FPS = 12
RAMP = " .,:;-=+*cox%#&@"
EXTRA = "_/|\\*+x"              # edge glyphs (_ / | \) and morph sparks (* + x)
E_H, E_SLASH, E_BAR, E_BACK = (len(RAMP) + i for i in range(4))
SPARKS = np.array([len(RAMP) + i for i in range(1, 7)])   # / | \ * + x
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_BOLD = os.path.join(HERE, "fonts", "DejaVuSansMono-Bold.ttf")
DESKTOP_W, DESKTOP_H = 1000, 496                 # output sizes
MOBILE_CROP = (40, 1080)                         # x range (in 1920-wide frame) kept for phones
MOBILE_W, MOBILE_H = 560, 512
STILL_T = 13.0                                   # moment used for the still image
rng = np.random.default_rng(3)

# timeline (seconds)
T_HOLD, T_ZOOM, T_MORPH, T_TYPE, T_OUT, T_END = 1.5, 6.0, 7.8, 8.0, 15.5, 16.7

WALKER = (205.0, 559.0)       # walker centre in the rings photo
WALKER_H = 15.0               # walker height in photo pixels


def ease(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def glyph_atlas():
    font = ImageFont.truetype(FONT_BOLD, 13)
    chars = RAMP + EXTRA
    atlas = np.zeros((len(chars), CH, CW), dtype=np.float32)
    for i, ch in enumerate(chars):
        im = Image.new("L", (CW, CH))
        ImageDraw.Draw(im).text((0, -1), ch, fill=255, font=font)
        atlas[i] = np.asarray(im, dtype=np.float32) / 255.0
    return np.clip(atlas * 1.35, 0, 1)          # bolder strokes read better when the banner is scaled down


ATLAS = glyph_atlas()


def compose(idx, color):
    """idx: (ROWS, COLS) ramp indices, color: (ROWS, COLS, 3) 0..1 -> (glyph coverage, per-pixel colour)."""
    g = ATLAS[idx]                                   # R, C, CH, CW
    g = g.transpose(0, 2, 1, 3).reshape(FH, FW)
    col = np.repeat(np.repeat(color, CH, axis=0), CW, axis=1)
    return g, col


# Exact GitHub page colours, so the banner has no visible edge on the profile
THEME_HEX = {"dark": "#0d1117", "light": "#ffffff"}
THEMES = {
    "dark": np.array([13, 17, 23], dtype=np.float32) / 255.0,      # #0d1117
    "light": np.array([255, 255, 255], dtype=np.float32) / 255.0,  # #ffffff
}


# ---------- orbit ----------
rings = cv2.cvtColor(cv2.imread(sys.argv[1]), cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
lum_all = rings @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
LO, HI = np.percentile(lum_all, [5, 99.5])


def sample(img, cx, cy, w, h, out_w, out_h):
    """Sample the box (centre cx,cy size w,h) of img onto out_w x out_h, anti-aliased."""
    scale = w / out_w
    src = img
    if scale > 1.2:
        k = scale / 2.2
        src = cv2.GaussianBlur(img, (0, 0), k)
    m = np.array([[scale, 0, cx - w / 2 + scale / 2 - 0.5], [0, h / out_h, cy - h / 2 + h / out_h / 2 - 0.5]],
                 dtype=np.float32)
    return cv2.warpAffine(src, m, (out_w, out_h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
                          borderMode=cv2.BORDER_CONSTANT)


def orbit_cells(cx, cy, w):
    h = w * (FH / FW)
    rgb = sample(rings, cx, cy, w, h, COLS, ROWS)
    lum = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    v = np.clip((lum - LO) / (HI - LO), 0, 1) ** 0.8
    hsv = cv2.cvtColor(np.clip(rgb, 0, 1), cv2.COLOR_RGB2HSV)       # H 0..360, S, V 0..1
    sat, val = hsv[..., 1], hsv[..., 2]
    sat = np.where(val < 0.22, sat * val / 0.22, sat)                # dark JPEG noise -> neutral
    hsv[..., 1] = np.clip(sat * 1.25, 0, 1)
    hsv[..., 2] = np.maximum(np.minimum(1.0, val * 1.15), 0.82)
    col = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
    return v, col


def zoom_box(t):
    """Camera box for zoom progress t (0 = whole photo, 1 = walker fills the frame)."""
    e = ease(t)
    w0, w1 = 1254.0, WALKER_H / 0.62 * (FW / FH)
    w = np.exp(np.log(w0) + (np.log(w1) - np.log(w0)) * e)
    h = w * FH / FW
    sx0, sy0 = WALKER[0] / 1254.0, WALKER[1] / (1254.0 * FH / FW)
    sx1, sy1 = 0.285, 0.5
    sx, sy = sx0 + (sx1 - sx0) * e, sy0 + (sy1 - sy0) * e
    x0, y0 = WALKER[0] - sx * w, WALKER[1] - sy * h
    return x0 + w / 2, y0 + h / 2, w


# ---------- face ----------
face_im = Image.open(sys.argv[2]).convert("RGBA").crop((66, 92, 394, 400))
f_rgb = np.asarray(face_im.convert("RGB"))
f_a = (np.asarray(face_im.getchannel("A")) > 127).astype(np.float32)
g = cv2.cvtColor(f_rgb, cv2.COLOR_RGB2GRAY)
g = cv2.createCLAHE(clipLimit=2.5, tileGridSize=(6, 6)).apply(g).astype(np.float32) / 255.0
lo, hi = np.percentile(g[f_a > 0], [2, 99])
g = np.clip((g - lo) / (hi - lo), 0, 1) ** 1.8
edges = cv2.Canny(cv2.GaussianBlur((g * 255).astype("uint8"), (5, 5), 0), 40, 110).astype(np.float32) / 255.0
g = np.clip(g + 0.6 * edges, 0, 1)
FACE_V = np.where(f_a > 0, 0.04 + 0.96 * g, 0).astype(np.float32)
FACE_A = f_a
FH_SRC, FW_SRC = FACE_V.shape


def face_cells(height_px, cx_px, cy_px):
    """Face scaled so its height is height_px on screen, centred at (cx_px, cy_px)."""
    s = height_px / FH_SRC                     # screen px per source px
    w_scr = FW_SRC * s
    # map grid cell centres -> source coords
    m = np.array([[CW / s, 0, (CW / 2 - (cx_px - w_scr / 2)) / s - 0.5],
                  [0, CH / s, (CH / 2 - (cy_px - height_px / 2)) / s - 0.5]], dtype=np.float32)
    src_v, src_a = FACE_V, FACE_A
    if CW / s > 1.2:
        src_v = cv2.GaussianBlur(FACE_V, (0, 0), CW / s / 2.2)
        src_a = cv2.GaussianBlur(FACE_A, (0, 0), CW / s / 2.2)
    v = cv2.warpAffine(src_v, m, (COLS, ROWS), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    a = cv2.warpAffine(src_a, m, (COLS, ROWS), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP)
    inside = a > 0.45
    sil = cv2.Canny((inside * 255).astype("uint8"), 50, 150) > 0
    if MODE == "light":
        # on white paper dense characters read as dark, so hair/beard get dense ink and lit skin stays light
        v = 0.06 + 0.94 * (1 - np.clip(v, 0, 1)) ** 1.15
    v = np.where(inside, v, 0)
    v = np.maximum(v, sil * 0.75)
    # pick a character that follows the outline's direction: _ / | \
    # (cells are taller than wide, so scale x-gradient to make the angle true on screen)
    sm = cv2.GaussianBlur(a, (0, 0), 1.2)
    gx = cv2.Sobel(sm, cv2.CV_32F, 1, 0) / CW
    gy = cv2.Sobel(sm, cv2.CV_32F, 0, 1) / CH
    ang = (np.degrees(np.arctan2(gx, gy)) + 180) % 180     # direction along the edge, 0 = horizontal
    edge = np.full(a.shape, -1)
    edge = np.where((ang < 22.5) | (ang >= 157.5), E_H, edge)
    edge = np.where((ang >= 22.5) & (ang < 67.5), E_BACK, edge)
    edge = np.where((ang >= 67.5) & (ang < 112.5), E_BAR, edge)
    edge = np.where((ang >= 112.5) & (ang < 157.5), E_SLASH, edge)
    edge = np.where(sil, edge, -1)
    return v, inside, edge


GREEN_LO, GREEN_HI = np.array([30, 120, 50]) / 255.0, np.array([190, 255, 205]) / 255.0


def green(v):
    return GREEN_LO + (GREEN_HI - GREEN_LO) * np.clip(v, 0, 1)[..., None]


def to_idx(v, edge=None):
    idx = np.clip((v * (len(RAMP) - 1) + 0.5).astype(int), 0, len(RAMP) - 1)
    return idx if edge is None else np.where(edge >= 0, edge, idx)


SPARK_COL = np.array([0.85, 1.0, 0.9])


def sparks(idx, col, band):
    """Cells inside the transition band flash a collapsing glyph (/ | \\ * + x), like AsciiMorph."""
    pick = SPARKS[rng.integers(0, len(SPARKS), idx.shape)]
    idx = np.where(band, pick, idx)
    col = np.where(band[..., None], SPARK_COL, col)
    return idx, col


# ---------- frames ----------
NOISE = rng.random((ROWS, COLS))           # per-cell dissolve thresholds
NOISE2 = rng.random((ROWS, COLS))


def flicker(idx):
    m = rng.random(idx.shape) < 0.008          # subtle shimmer; more makes the WebP much bigger
    shift = rng.integers(-1, 2, idx.shape)
    return np.where(m & (idx > 0), np.clip(idx + shift, 1, len(RAMP) - 1), idx)


ORBIT0 = orbit_cells(*zoom_box(0.0))
MODE = "dark"                     # which theme frame_raw() is drawing; set by frame()
FACE_FINAL = {}
for MODE in ("light", "dark"):
    FACE_FINAL[MODE] = face_cells(FH * 0.98, CW * 70, FH * 0.51)


def _crt_maps():
    y, x = np.mgrid[0:FH, 0:FW].astype(np.float32)
    nx, ny = (x - FW / 2) / (FW / 2), (y - FH / 2) / (FH / 2)
    r2 = nx * nx + ny * ny
    k = 0.035                                           # gentle tube curvature
    mx = (nx * (1 + k * r2)) * (FW / 2) + FW / 2
    my = (ny * (1 + k * r2)) * (FH / 2) + FH / 2
    vign = np.clip(1.08 - 0.32 * r2, 0, 1)[..., None]
    scan = (1 - 0.16 * ((np.arange(FH) % 3) == 2))[:, None, None].astype(np.float32)
    return mx, my, vign * scan


CRT_MX, CRT_MY, CRT_MUL = _crt_maps()


def render_dark(g, col):
    """Light emitted on top of GitHub's dark page: bloom + scanlines + vignette + slight curve.
    All effects act on the light only, so edges and corners fade exactly into the page colour."""
    light = g[..., None] * col
    bright = np.clip(light - 0.22, 0, 1)
    light = light + 0.55 * cv2.GaussianBlur(bright, (0, 0), 5) + 0.35 * cv2.GaussianBlur(bright, (0, 0), 18)
    light = cv2.remap(light * CRT_MUL, CRT_MX, CRT_MY, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    bg = THEMES["dark"]
    return bg + np.clip(light, 0, 1) * (1 - bg)


def render_light(g, col):
    """Ink on GitHub's white page: brighter cells print darker and stronger; same curve, no glow."""
    lum = col @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    strength = np.clip(0.5 + 1.0 * lum, 0, 1.5)                   # faint cells stay faint
    # same hue, much more saturated, at one fixed ink darkness (white glow -> graphite grey)
    hsv = cv2.cvtColor(np.clip(col, 0, 1), cv2.COLOR_RGB2HSV)
    hsv[..., 1] = np.clip(hsv[..., 1] * 2.4, 0, 1)
    hsv[..., 2] = 0.46
    ink = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
    dark = np.clip(g * strength, 0, 1)[..., None] * (1 - ink)    # how much each pixel darkens the paper
    dark = cv2.remap(dark * CRT_MUL, CRT_MX, CRT_MY, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    return np.clip(1 - dark, 0, 1)


def frame(t):
    """Both themes of one moment, as full-size PIL images."""
    global MODE
    to8 = lambda a: Image.fromarray((np.clip(a, 0, 1) * 255).astype("uint8"))
    out = {}
    for MODE, render in (("dark", render_dark), ("light", render_light)):
        g, col = frame_raw(t)
        out[MODE] = to8(render(g.astype(np.float32), col.astype(np.float32)))
    return out


def frame_raw(t):
    if t < T_MORPH:
        zt = 0.0 if t < T_HOLD else (t - T_HOLD) / (T_ZOOM - T_HOLD)
        cx, cy, w = zoom_box(min(zt, 1.0))
        if t > T_ZOOM:                                   # keep drifting in a little during the morph
            cx, cy, w = zoom_box(1.0)
            w *= 1 - 0.15 * ease((t - T_ZOOM) / (T_MORPH - T_ZOOM))
        v, col = orbit_cells(cx, cy, w)
        idx = to_idx(v)
        if t > T_ZOOM - 0.4:                             # walker -> face
            m = ease((t - (T_ZOOM - 0.4)) / (T_MORPH - T_ZOOM + 0.4))
            walker_px = WALKER_H / (w * FH / FW) * FH
            hgt = walker_px * 1.15 + (FH * 0.98 - walker_px * 1.15) * m
            cx_px = FW * 0.285 + (CW * 70 - FW * 0.285) * m
            fv, fa, fe = face_cells(hgt, cx_px, FH * 0.51)
            show_face = fa & (NOISE < m * 1.3)
            band = (NOISE < m * 1.3) & (NOISE > m * 1.3 - 0.16) & ((v > 0.08) | fa) & (m < 0.97)
            fade = 1 - m
            col = col * fade
            v_bg = v * fade
            idx = np.where(show_face, to_idx(fv, fe), to_idx(v_bg))
            col = np.where(show_face[..., None], green(fv), col)
            idx, col = sparks(idx, col, band)
        idx = flicker(idx)
        out = compose(idx, col)
    elif t < T_OUT:
        fv, fa, fe = FACE_FINAL[MODE]
        idx = flicker(to_idx(fv, fe))
        out = compose(idx, green(fv))
    else:                                                # dissolve back to the full orbit
        m = ease((t - T_OUT) / (T_END - T_OUT))
        fv, fa, fe = FACE_FINAL[MODE]
        v0, c0 = ORBIT0
        show_orbit = NOISE2 < m
        idx = np.where(show_orbit, to_idx(v0), to_idx(fv * (NOISE2 > m), np.where(NOISE2 > m, fe, -1)))
        col = np.where(show_orbit[..., None], c0, green(fv))
        band = (NOISE2 < m) & (NOISE2 > m - 0.14) & ((v0 > 0.08) | fa) & (m < 0.97)
        idx, col = sparks(idx, col, band)
        idx = flicker(idx)
        out = compose(idx, col)
    return out


def views(full):
    """Full 1920-wide frame -> (desktop, mobile) frames at output size."""
    desk = full.resize((DESKTOP_W, DESKTOP_H), Image.LANCZOS)
    mob = full.crop((MOBILE_CROP[0], 0, MOBILE_CROP[1], FH)).resize((MOBILE_W, MOBILE_H), Image.LANCZOS)
    return desk, mob


def encoder(path, w, h):
    # yuv444p keeps the colour of tiny characters sharp (420 would smear it)
    return subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{w}x{h}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow",
                             "-crf", "16", "-pix_fmt", "yuv444p", path], stdin=subprocess.PIPE)


SUFFIX = {"dark": "", "light": "-light"}


def main():
    out = os.path.join(HERE, "base")
    os.makedirs(out, exist_ok=True)
    enc = {}
    for th, sfx in SUFFIX.items():
        enc[th] = (encoder(os.path.join(out, f"desktop{sfx}.mp4"), DESKTOP_W, DESKTOP_H),
                   encoder(os.path.join(out, f"mobile{sfx}.mp4"), MOBILE_W, MOBILE_H))
    for i in range(int(T_END * FPS)):
        for th, full in frame(i / FPS).items():
            d, m = views(full)
            enc[th][0].stdin.write(d.tobytes()); enc[th][1].stdin.write(m.tobytes())
    for pair in enc.values():
        for p in pair:
            p.stdin.close(); p.wait()
    for th, full in frame(STILL_T).items():
        d, m = views(full)
        d.save(os.path.join(out, f"still_desktop{SUFFIX[th]}.png"))
        m.save(os.path.join(out, f"still_mobile{SUFFIX[th]}.png"))
    timeline = {"fps": FPS, "type_start": T_TYPE, "text_end": T_OUT, "end": T_END, "still_t": STILL_T,
                "desktop": [DESKTOP_W, DESKTOP_H], "mobile": [MOBILE_W, MOBILE_H],
                "source_width": FW, "mobile_crop": MOBILE_CROP, "themes": THEME_HEX}
    json.dump(timeline, open(os.path.join(out, "timeline.json"), "w"), indent=2)
    print("base written to", out)


if __name__ == "__main__":
    main()
