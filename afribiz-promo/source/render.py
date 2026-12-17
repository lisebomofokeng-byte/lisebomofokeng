#!/usr/bin/env python3
"""Frame compositor for the Afribiz Connect festive-season promo.

Reads project.json + the conformed shots from prep_footage.py and writes raw RGB frames to
ffmpeg (H.264). Everything on screen that is not footage or the client's logo is drawn here:
kinetic typography, the six service motion graphics, brand-gradient wipes, the end card rings
and the burned-in captions.
Usage: python3 render.py <source_dir> <work_dir> <out_video_noaudio.mp4> [captions.json] [--preview t1,t2,...]
"""
import json
import math
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SRC, WORK, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
CAPS = sys.argv[4] if len(sys.argv) > 4 and not sys.argv[4].startswith("--") else None
PREVIEW = None
if "--preview" in sys.argv:
    PREVIEW = [float(v) for v in sys.argv[sys.argv.index("--preview") + 1].split(",")]

P = json.load(open(os.path.join(SRC, "project.json")))
W, H, FPS = P["width"], P["height"], P["fps"]
NFR = int(round(P["duration"] * FPS))
SW, SH = 1188, 2112

BLUE = np.array([30, 110, 255], np.float32)
TEAL = np.array([18, 196, 206], np.float32)
GREEN = np.array([52, 214, 128], np.float32)
NAVY = np.array([5, 14, 34], np.float32)

FD = "/usr/share/fonts/opentype/inter/"
FONTS = {
    "disp_bold": FD + "InterDisplay-Bold.otf",
    "disp_black": FD + "InterDisplay-Black.otf",
    "disp_semi": FD + "InterDisplay-SemiBold.otf",
    "disp_light": FD + "InterDisplay-Light.otf",
    "ui_semi": FD + "Inter-SemiBold.otf",
    "ui_med": FD + "Inter-Medium.otf",
    "mono": "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Medium.ttf",
}
STYLES = {
    "h1":    dict(font="disp_bold", size=92, grad=False, track=-1),
    "h1g":   dict(font="disp_bold", size=92, grad=True, track=-1),
    "h1xl":  dict(font="disp_bold", size=104, grad=False, track=-1),
    "h1xlg": dict(font="disp_bold", size=104, grad=True, track=-1),
    "mega":  dict(font="disp_black", size=250, grad=True, track=-6),
    "svc":   dict(font="disp_bold", size=86, grad=False, track=-1),
    "kick":  dict(font="mono", size=28, grad=False, track=5, color=(120, 225, 230)),
    "sub":   dict(font="disp_semi", size=44, grad=False, track=1, color=(235, 242, 250)),
    "tag":   dict(font="disp_semi", size=54, grad=False, track=2),
    "small": dict(font="ui_med", size=27, grad=False, track=1, color=(190, 205, 222)),
    "cap":   dict(font="ui_semi", size=40, grad=False, track=0, shadow=False),
}

_font_cache = {}


def font(name, size):
    k = (name, size)
    if k not in _font_cache:
        _font_cache[k] = ImageFont.truetype(FONTS[name], size)
    return _font_cache[k]


# ------------------------------------------------------------------ helpers
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out_expo(x):
    x = clamp(x)
    return 1.0 if x >= 1 else 1 - 2 ** (-10 * x)


def ease_in_cubic(x):
    x = clamp(x)
    return x ** 3


def ease_io(x):
    x = clamp(x)
    return 4 * x ** 3 if x < 0.5 else 1 - (-2 * x + 2) ** 3 / 2


def brand_gradient(w, h, angle=0.0):
    """Blue -> teal -> green ramp as float32 HxWx3."""
    xs = np.linspace(0, 1, w, dtype=np.float32)[None, :]
    ys = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    u = clamp_arr(xs * math.cos(angle) + ys * math.sin(angle))
    u = (u - u.min()) / max(1e-6, (u.max() - u.min()))
    a = np.clip(u * 2, 0, 1)[..., None]
    b = np.clip(u * 2 - 1, 0, 1)[..., None]
    return BLUE * (1 - a) + TEAL * a * (1 - b) + GREEN * b


def clamp_arr(a):
    return np.clip(a, -1e9, 1e9)


_text_cache = {}


def text_img(text, style, track=None, color=None):
    """Return (rgba uint8 array, pad, width, line_height). Origin of text = (pad, pad)."""
    st = STYLES[style]
    tr = st["track"] if track is None else track
    key = (text, style, round(tr, 1), color)
    if key in _text_cache:
        return _text_cache[key]
    f = font(st["font"], st["size"])
    asc, desc = f.getmetrics()
    widths = [f.getlength(c) for c in text]
    w = int(sum(widths) + tr * max(0, len(text) - 1)) + 2
    h = asc + desc
    pad = 36
    mask = Image.new("L", (w + 2 * pad, h + 2 * pad), 0)
    d = ImageDraw.Draw(mask)
    x = pad
    for c, cw in zip(text, widths):
        d.text((x, pad), c, font=f, fill=255)
        x += cw + tr
    m = np.asarray(mask, np.float32) / 255.0
    if st.get("grad"):
        rgb = brand_gradient(mask.width, mask.height, 0.25)
    else:
        c = color or st.get("color", (255, 255, 255))
        rgb = np.empty((mask.height, mask.width, 3), np.float32)
        rgb[:] = c
    alpha = m
    if st.get("shadow", True):
        sh = np.asarray(mask.filter(ImageFilter.GaussianBlur(14)), np.float32) / 255.0 * 0.55
        # composite text over shadow (shadow colour = navy)
        out_a = alpha + sh * (1 - alpha)
        out_rgb = (rgb * alpha[..., None] + NAVY * (sh * (1 - alpha))[..., None]) / np.maximum(out_a, 1e-6)[..., None]
        alpha, rgb = out_a, out_rgb
    arr = np.dstack([rgb, alpha * 255]).clip(0, 255).astype(np.uint8)
    res = (arr, pad, w, h)
    _text_cache[key] = res
    return res


def blit(frame, rgba, x, y, opacity=1.0, clip=None):
    """Alpha-composite rgba (uint8 HxWx4) onto float32 frame at integer (x, y)."""
    if opacity <= 0.003:
        return
    x, y = int(round(x)), int(round(y))
    h, w = rgba.shape[:2]
    x0, y0, x1, y1 = x, y, x + w, y + h
    cx0, cy0, cx1, cy1 = 0, 0, W, H
    if clip:
        cx0, cy0, cx1, cy1 = max(0, clip[0]), max(0, clip[1]), min(W, clip[2]), min(H, clip[3])
    ix0, iy0, ix1, iy1 = max(x0, cx0), max(y0, cy0), min(x1, cx1), min(y1, cy1)
    if ix0 >= ix1 or iy0 >= iy1:
        return
    sub = rgba[iy0 - y:iy1 - y, ix0 - x:ix1 - x].astype(np.float32)
    a = sub[..., 3:4] * (opacity / 255.0)
    reg = frame[iy0:iy1, ix0:ix1]
    reg *= (1 - a)
    reg += sub[..., :3] * a


def blit_float(frame, rgb, alpha, x, y):
    """rgb float HxWx3, alpha float HxW (0..1)."""
    h, w = alpha.shape
    x, y = int(x), int(y)
    ix0, iy0, ix1, iy1 = max(0, x), max(0, y), min(W, x + w), min(H, y + h)
    if ix0 >= ix1 or iy0 >= iy1:
        return
    a = alpha[iy0 - y:iy1 - y, ix0 - x:ix1 - x][..., None]
    reg = frame[iy0:iy1, ix0:ix1]
    reg *= (1 - a)
    reg += rgb[iy0 - y:iy1 - y, ix0 - x:ix1 - x] * a


# ------------------------------------------------------------------ static layers
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
# vignette
r = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
VIGNETTE = (1 - 0.42 * np.clip(r - 0.45, 0, 1) ** 1.6)[..., None].astype(np.float32)
# legibility scrim: darker toward bottom and left, light at top for platform UI
s_top = np.clip(1 - yy / 420, 0, 1) * 0.35
s_bot = np.clip((yy - 1100) / 820, 0, 1) ** 1.3 * 0.65
s_left = np.clip(1 - xx / 900, 0, 1) * 0.22
SCRIM = np.clip(0.16 + s_top + s_bot + s_left, 0, 0.85)[..., None].astype(np.float32)
SCRIM_NAVY = SCRIM * NAVY
# grain
_rng = np.random.default_rng(3)
GRAIN = [(_rng.standard_normal((H // 2, W // 2)).astype(np.float32) * 2.6) for _ in range(6)]
GRAIN = [np.repeat(np.repeat(g, 2, 0), 2, 1)[..., None] for g in GRAIN]
# diagonal coordinate for brand wipes (0..1)
DIAG = ((xx / W) * 0.75 + (1 - yy / H) * 0.25).astype(np.float32)
WIPE_GRAD = brand_gradient(W, H, 1.1)

# particles (soft brand-coloured bokeh drifting upward)
_pr = np.random.default_rng(11)
PARTICLES = []
for i in range(34):
    rad = _pr.uniform(2, 7)
    size = int(rad * 6) | 1
    g = np.exp(-((np.arange(size) - size // 2) ** 2) / (2 * (rad * 0.9) ** 2))
    spr = np.outer(g, g).astype(np.float32)
    col = [BLUE, TEAL, GREEN][i % 3]
    PARTICLES.append(dict(x=_pr.uniform(0, W), y=_pr.uniform(0, H), vy=_pr.uniform(18, 55),
                          vx=_pr.uniform(-8, 8), a=_pr.uniform(0.18, 0.5), spr=spr,
                          rgb=np.broadcast_to(col, (size, size, 3)).astype(np.float32),
                          ph=_pr.uniform(0, 6.28)))


# ------------------------------------------------------------------ footage
class Shot:
    def __init__(self, spec):
        self.s = spec
        self.path = os.path.join(WORK, "shots", spec["id"] + ".mp4")
        self.proc = None
        self.idx = 0
        self.last = None

    def frame_at(self, t):
        """Sequential read: returns RGB uint8 of the conformed shot at local time t."""
        want = int(round((t - self.s["start"]) * FPS))
        want = max(0, want)
        if self.proc is None or want < self.idx - 1:
            self.close()
            self.proc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", self.path, "-f", "rawvideo",
                                          "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
            self.idx = 0
            self.last = None
        while self.idx <= want:
            buf = self.proc.stdout.read(SW * SH * 3)
            if len(buf) < SW * SH * 3:
                break
            self.last = np.frombuffer(buf, np.uint8).reshape(SH, SW, 3)
            self.idx += 1
        return self.last

    def render(self, t):
        src = self.frame_at(t)
        u = clamp((t - self.s["start"]) / (self.s["end"] - self.s["start"]))
        e = ease_io(u) * 0.6 + u * 0.4
        z = self.s["zoom"][0] + (self.s["zoom"][1] - self.s["zoom"][0]) * e
        # crop size in source pixels: zoom 1.0 shows the full 1188x2112 (scaled to 1080x1920)
        cw, ch = SW / z, SH / z
        slack_x, slack_y = (SW - cw) / 2, (SH - ch) / 2
        px, py = self.s.get("pan", [0, 0])
        cx = SW / 2 + px * slack_x * (2 * e - 1)
        cy = SH / 2 + py * slack_y * (2 * e - 1)
        box = (cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2)
        im = Image.fromarray(src).resize((W, H), Image.BILINEAR, box=box)
        return np.asarray(im, np.float32)

    def close(self):
        if self.proc:
            self.proc.stdout.close()
            self.proc.kill()
            self.proc = None


SHOTS = [Shot(s) for s in P["shots"]]


def footage(t):
    active = [s for s in SHOTS if s.s["start"] <= t < s.s["end"]]
    for s in SHOTS:  # free finished decoders
        if s.s["end"] < t - 0.1:
            s.close()
    if not active:
        active = [SHOTS[-1]]
    if len(active) == 1:
        return active[0].render(t)
    a, b = active[-2], active[-1]  # b is the incoming shot
    td = b.s.get("tdur", 0.3)
    p = clamp((t - b.s["start"]) / td)
    kind = b.s.get("trans", "xfade")
    fa, fb = a.render(t), b.render(t)
    if kind == "cut" or p >= 1:
        return fb
    if kind == "xfade":
        pe = ease_io(p)
        return fa * (1 - pe) + fb * pe
    if kind == "flash":
        pe = ease_io(p)
        mix = fa * (1 - pe) + fb * pe
        glow = math.sin(math.pi * p) ** 2 * 0.55
        return mix * (1 - glow) + (TEAL * 0.35 + 255 * 0.65) * glow
    if kind == "wipe":
        pos = -0.25 + ease_io(p) * 1.5
        m = np.clip((DIAG - pos) / 0.04, 0, 1)[..., None]   # 1 = still outgoing
        out = fb * (1 - m) + fa * m
        band = np.exp(-((DIAG - pos) / 0.035) ** 2)[..., None] * (math.sin(math.pi * p) * 0.9)
        return out * (1 - band) + WIPE_GRAD * band
    return fb


# ------------------------------------------------------------------ text blocks
def fit_style(text, style, maxw):
    """Return a style (possibly a scaled-down derived one) so text fits maxw pixels."""
    w = text_img(text, style)[2]
    if w <= maxw:
        return style
    name = f"{style}@{maxw}:{text}"
    if name not in STYLES:
        STYLES[name] = dict(STYLES[style], size=int(STYLES[style]["size"] * maxw / w))
    return name


_bs = {}


def block_scale(tb):
    k = (tb["x"], tuple((l["text"], l["style"]) for l in tb["lines"]))
    if k not in _bs:
        maxw = W - tb["x"] - 110
        _bs[k] = min([1.0] + [maxw / text_img(l["text"], l["style"])[2] for l in tb["lines"]])
    return _bs[k]


def scaled_style(style, f):
    if f >= 0.999:
        return style
    name = f"{style}*{f:.3f}"
    if name not in STYLES:
        STYLES[name] = dict(STYLES[style], size=int(STYLES[style]["size"] * f))
    return name


def line_height(style):
    return int(STYLES[style]["size"] * 1.1)


def draw_text_block(frame, tb, t):
    if not (tb["t0"] - 0.6 <= t <= tb["t1"] + 0.2):
        return
    x, y = tb["x"], tb["y"]
    kick = tb.get("kicker")
    if kick:
        p = ease_out_expo((t - kick["t"]) / 0.9)
        out = ease_in_cubic((t - (tb["t1"] - 0.35)) / 0.35)
        if p > 0:
            arr, pad, w, h = text_img(kick["text"], "kick")
            bar_w = int(70 * p)
            frame[y - 70:y - 66, x:x + bar_w] = frame[y - 70:y - 66, x:x + bar_w] * 0.2 + TEAL * 0.8 * (1 - out) + frame[y - 70:y - 66, x:x + bar_w] * 0.8 * out
            blit(frame, arr, x + 90 - pad - (1 - p) * 30, y - 90 - pad, p * (1 - out))
    cy = y
    for i, ln in enumerate(tb["lines"]):
        st = ln["style"]
        lh = line_height(st)
        start = tb["t0"] + i * tb.get("stagger", 0.12)
        fx = ln.get("fx", {})
        st = scaled_style(st, block_scale(tb))
        if tb["anim"] == "rise":
            pin = ease_out_expo((t - start) / 0.75)
            pout = ease_in_cubic((t - (tb["t1"] - 0.42 + i * 0.04)) / 0.42)
            arr, pad, w, h = text_img(ln["text"], st)
            dy = (1 - pin) * lh * 1.05 - pout * lh * 1.05
            op = clamp((t - start) / 0.2) * (1 - pout)
        else:  # "track": letters converge from wide tracking
            pin = ease_out_expo((t - start) / 1.1)
            pout = ease_in_cubic((t - (tb["t1"] - 0.35)) / 0.35)
            tr = STYLES[st]["track"] + (1 - pin) * 26
            arr, pad, w, h = text_img(ln["text"], st, track=round(tr))
            dy = -pout * 20
            op = clamp((t - start) / 0.35) * (1 - pout)
        if "flicker" in fx and t >= fx["flicker"]:
            k = t - fx["flicker"]
            if k < 0.5:
                seq = [1, 0.25, 0.9, 0.1, 0.7, 0.15, 0.3]
                op *= seq[min(len(seq) - 1, int(k / 0.07))]
            else:
                op *= 0.3
        clip = (0, int(cy - 8), W, int(cy + lh + 22)) if tb["anim"] == "rise" else None
        blit(frame, arr, x - pad, cy - pad + dy, op, clip)
        if "strike" in fx and t >= fx["strike"]:
            ps = ease_out_expo((t - fx["strike"]) / 0.55)
            f = font(STYLES[st]["font"], STYLES[st]["size"])
            pre = ln["text"][:fx.get("strike_from", 0)]
            sx0 = int(x + f.getlength(pre) + STYLES[st]["track"] * len(pre))
            sx1 = x + w
            sy = int(cy + h * 0.5)
            xe = int(sx0 + (sx1 - sx0) * ps)
            if xe > sx0 + 1:
                seg = brand_gradient(xe - sx0, 9, 0)
                frame[sy - 4:sy + 5, sx0:xe] = frame[sy - 4:sy + 5, sx0:xe] * (1 - 0.95 * (1 - pout)) + seg * 0.95 * (1 - pout)
        cy += lh if not st.startswith("mega") else int(STYLES[st]["size"] * 0.98)
    sub = tb.get("sub")
    if sub:
        p = ease_out_expo((t - sub["t"]) / 0.8)
        out = ease_in_cubic((t - (tb["t1"] - 0.35)) / 0.35)
        sy = cy + 40
        bw = int(240 * p)
        if bw > 0:
            seg = brand_gradient(bw, 5, 0)
            a = 1 - out
            frame[sy:sy + 5, x:x + bw] = frame[sy:sy + 5, x:x + bw] * (1 - a) + seg * a
        for j, s_line in enumerate(sub["text"].split("\n")):
            arr, pad, w, h = text_img(s_line, "sub")
            pj = ease_out_expo((t - sub["t"] - 0.1 - j * 0.1) / 0.8)
            blit(frame, arr, x - pad, sy + 30 + j * 56 - pad + (1 - pj) * 30, pj * (1 - out))


# ------------------------------------------------------------------ service icons (drawn live)
ICON = 330
SS = 2  # supersampling for smooth strokes
ICON_GRAD = brand_gradient(ICON, ICON, 0.8)


def icon_frame(kind, p, t):
    """Return alpha (float ICONxICON) for the icon at draw-on progress p (0..1), time t."""
    S = ICON * SS
    im = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(im)
    lw = 5 * SS

    def L(x0, y0, x1, y1, q, w=lw):  # partial line
        q = clamp(q)
        if q <= 0:
            return
        d.line([(x0 * SS, y0 * SS), ((x0 + (x1 - x0) * q) * SS, (y0 + (y1 - y0) * q) * SS)], fill=255, width=w)

    def C(cx, cy, r, q=1.0, fill=False, w=lw):
        if q <= 0:
            return
        rr = r * ease_out_expo(q)
        box = [(cx - rr) * SS, (cy - rr) * SS, (cx + rr) * SS, (cy + rr) * SS]
        if fill:
            d.ellipse(box, fill=255)
        else:
            d.ellipse(box, outline=255, width=w)

    if kind == "web":
        # browser window drawing on, then page blocks filling in
        x0, y0, x1, y1 = 20, 40, 310, 270
        q = p * 4
        L(x0, y0, x1, y0, q); L(x1, y0, x1, y1, q - 1); L(x1, y1, x0, y1, q - 2); L(x0, y1, x0, y0, q - 3)
        L(x0, y0 + 42, x1, y0 + 42, p * 3 - 0.6)
        for k in range(3):
            C(x0 + 24 + k * 22, y0 + 21, 6, p * 3 - 1 - k * 0.2, fill=True)
        L(x0 + 110, y0 + 21, x1 - 24, y0 + 21, p * 3 - 1.4, w=3 * SS)
        blocks = [(x0 + 26, y0 + 70, x0 + 150, y0 + 160), (x0 + 170, y0 + 70, x1 - 26, y0 + 100),
                  (x0 + 170, y0 + 115, x1 - 60, y0 + 130), (x0 + 170, y0 + 145, x1 - 90, y0 + 160),
                  (x0 + 26, y0 + 180, x1 - 26, y0 + 205)]
        for k, b in enumerate(blocks):
            qq = clamp(p * 4 - 2 - k * 0.25)
            if qq > 0:
                bx1 = b[0] + (b[2] - b[0]) * ease_out_expo(qq)
                d.rectangle([b[0] * SS, b[1] * SS, bx1 * SS, b[3] * SS], outline=255, width=3 * SS)
    elif kind == "seo":
        base = 280
        L(20, base, 310, base, p * 3)
        hs = [60, 95, 135, 185, 240]
        for k, hh in enumerate(hs):
            q = ease_out_expo(p * 3 - 0.6 - k * 0.22)
            if q > 0:
                bx = 40 + k * 54
                d.rectangle([bx * SS, (base - hh * q) * SS, (bx + 34) * SS, base * SS], outline=255, width=4 * SS)
        pts = [(57, 200), (111, 170), (165, 150), (219, 95), (290, 30)]
        q = clamp(p * 3 - 1.6) * (len(pts) - 1)
        for k in range(len(pts) - 1):
            L(*pts[k], *pts[k + 1], q - k, w=6 * SS)
        if q >= len(pts) - 1.01:
            L(290, 30, 255, 34, 1, w=6 * SS); L(290, 30, 284, 64, 1, w=6 * SS)
    elif kind == "social":
        nodes = [(165, 165, 46), (55, 70, 26), (290, 80, 30), (60, 265, 30), (280, 260, 24), (170, 30, 18)]
        for k, (nx, ny, rr) in enumerate(nodes[1:], 1):
            L(165, 165, nx, ny, p * 3 - 0.8 - k * 0.15, w=3 * SS)
        for k, (nx, ny, rr) in enumerate(nodes):
            puls = 1 + 0.08 * math.sin(t * 6 + k)
            C(nx, ny, rr * puls, p * 2.5 - k * 0.18)
        # heart in centre
        q = clamp(p * 3 - 1.8)
        if q > 0:
            s = 0.55 * ease_out_expo(q) * (1 + 0.06 * math.sin(t * 8))
            pts = []
            for a in np.linspace(0, 2 * math.pi, 60):
                hx = 16 * math.sin(a) ** 3
                hy = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
                pts.append(((165 + hx * s * 1.6) * SS, (168 + hy * s * 1.6) * SS))
            d.polygon(pts, fill=255)
    elif kind == "brand":
        # crop marks + pen tool bezier + swatches
        q = p * 3
        for (cx, cy, sx, sy) in [(30, 30, 1, 1), (300, 30, -1, 1), (30, 300, 1, -1), (300, 300, -1, -1)]:
            L(cx, cy, cx + sx * 60, cy, q - 0.2); L(cx, cy, cx, cy + sy * 60, q - 0.2)
        # bezier stroke
        qq = clamp(p * 2.4 - 0.7)
        if qq > 0:
            bez = []
            n = int(60 * qq) + 2
            for i in range(n):
                u = i / 59
                a0, a1, a2, a3 = (70, 230), (110, 60), (230, 280), (265, 105)
                bx = (1 - u) ** 3 * a0[0] + 3 * (1 - u) ** 2 * u * a1[0] + 3 * (1 - u) * u ** 2 * a2[0] + u ** 3 * a3[0]
                by = (1 - u) ** 3 * a0[1] + 3 * (1 - u) ** 2 * u * a1[1] + 3 * (1 - u) * u ** 2 * a2[1] + u ** 3 * a3[1]
                bez.append((bx * SS, by * SS))
            d.line(bez, fill=255, width=6 * SS, joint="curve")
            for (ax, ay) in [(70, 230), (265, 105)]:
                d.rectangle([(ax - 8) * SS, (ay - 8) * SS, (ax + 8) * SS, (ay + 8) * SS], outline=255, width=3 * SS)
        for k in range(3):
            C(120 + k * 45, 300 - 5, 15, p * 3 - 1.8 - k * 0.2, fill=True)
    elif kind == "ai":
        layers = [[70, 165, 260], [45, 125, 205, 285], [110, 220]]
        xs = [40, 165, 290]
        coords = [[(xs[i], y) for y in ly] for i, ly in enumerate(layers)]
        for i in range(2):
            for a_ in coords[i]:
                for b_ in coords[i + 1]:
                    L(*a_, *b_, p * 3 - 0.6 - i * 0.5, w=2 * SS)
        for i, ly in enumerate(coords):
            for k, (cx, cy) in enumerate(ly):
                pulse = 0.5 + 0.5 * math.sin(t * 5 - i * 1.2 + k)
                C(cx, cy, 17, p * 2.5 - i * 0.3)
                if p > 0.6 and pulse > 0.55:
                    C(cx, cy, 8, 1, fill=True)
        # travelling signal dots
        if p > 0.7:
            for i in range(2):
                for j, a_ in enumerate(coords[i]):
                    b_ = coords[i + 1][(j + int(t * 2)) % len(coords[i + 1])]
                    u = (t * 1.4 + j * 0.3) % 1
                    C(a_[0] + (b_[0] - a_[0]) * u, a_[1] + (b_[1] - a_[1]) * u, 5, 1, fill=True)
    elif kind == "software":
        q = p * 3
        L(95, 70, 30, 150, q); L(30, 150, 95, 230, q - 0.4)
        L(235, 70, 300, 150, q - 0.2); L(300, 150, 235, 230, q - 0.6)
        L(190, 55, 140, 245, q - 0.9, w=6 * SS)
        lines = [(40, 270, 180), (60, 300, 240), (60, 325, 150)]
        for k, (lx, ly, lw2) in enumerate(lines):
            qq = clamp((t - 0.0) * 0 + p * 3 - 1.8 - k * 0.3)
            if qq > 0:
                L(lx, ly, lx + lw2, ly, qq, w=8 * SS)
        if p >= 1 and int(t * 2.4) % 2 == 0:
            L(225, 312, 225, 338, 1, w=4 * SS)
    small = im.resize((ICON, ICON), Image.LANCZOS)
    return np.asarray(small, np.float32) / 255.0


def draw_services(frame, t):
    sv = P["services"]
    items = sv["items"]
    rc = sv.get("recap")
    end = rc["t1"] if rc else items[-1]["t1"]
    if not (items[0]["t0"] - 0.1 <= t < end + 0.1):
        return
    x = sv["x"]
    # persistent kicker for the whole services section, with counter
    k_in = ease_out_expo((t - items[0]["t0"] - 0.15) / 0.8)
    k_out = ease_in_cubic((t - (end - 0.3)) / 0.3)
    arr, pad, w, h = text_img(sv["kicker"], "kick")
    blit(frame, arr, x - pad, 330 - pad, k_in * (1 - k_out))
    # progress dots for 6 services
    for i, it in enumerate(items):
        done = t >= it["t0"]
        cx = x + i * 34
        col = TEAL if done else np.array([120, 140, 160], np.float32)
        wdt = 22 if (it["t0"] <= t < it["t1"]) or (rc and t >= rc["t0"]) else 10
        a = (0.95 if done else 0.45) * k_in * (1 - k_out)
        reg = frame[388:394, cx:cx + wdt]
        reg[:] = reg * (1 - a) + col * a
    for idx, it in enumerate(items):
        t0, t1 = it["t0"], it["t1"]
        if not (t0 - 0.05 <= t < t1 + 0.05):
            continue
        lt = t - t0
        pout = ease_in_cubic((t - (t1 - 0.3)) / 0.3)
        # icon
        p_icon = clamp(lt / 1.25)
        alpha = icon_frame(it["icon"], ease_io(p_icon), t) * (1 - pout)
        blit_float(frame, ICON_GRAD, alpha, x - 8, sv["icon_y"] - 40 * pout)
        # index "01 / 06"
        arr, pad, w, h = text_img(f"{idx + 1:02d} / {len(items):02d}", "kick")
        pi = ease_out_expo((lt - 0.1) / 0.7)
        blit(frame, arr, x - pad, sv["title_y"] - 70 - pad + (1 - pi) * 20, pi * (1 - pout))
        # title lines rise
        ty = sv["title_y"]
        for j, line in enumerate(it["title"]):
            st = "svc"
            arr, pad, w, h = text_img(line, st)
            if w > 860:
                STYLES["svc_s"] = dict(STYLES["svc"], size=int(86 * 860 / w))
                arr, pad, w, h = text_img(line, "svc_s")
            lh = line_height(st)
            pj = ease_out_expo((lt - 0.15 - j * 0.1) / 0.75)
            dy = (1 - pj) * lh * 1.05 - pout * lh
            blit(frame, arr, x - pad, ty - pad + dy, clamp((lt - 0.15 - j * 0.1) / 0.2) * (1 - pout),
                 (0, ty - 8, W, ty + lh + 22))
            ty += lh
        # gradient underline
        pb = ease_out_expo((lt - 0.45) / 0.9)
        bw = int(260 * pb * (1 - pout))
        if bw > 1:
            seg = brand_gradient(bw, 6, 0)
            frame[ty + 26:ty + 32, x:x + bw] = seg
    if rc and rc["t0"] - 0.05 <= t < rc["t1"] + 0.05:
        draw_recap(frame, t, sv, rc)


def draw_recap(frame, t, sv, rc):
    """All six service icons in a 3x2 grid, then the closing line."""
    lt = t - rc["t0"]
    pout = ease_in_cubic((t - (rc["t1"] - 0.35)) / 0.35)
    x, gy = sv["x"], rc["grid_y"]
    cell, gap = 170, 36
    for i, it in enumerate(sv["items"]):
        pi = clamp((lt - i * 0.09) / 0.9)
        if pi <= 0:
            continue
        a = icon_frame(it["icon"], ease_io(min(1.0, pi * 1.4)), t)
        small = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((cell, cell), Image.LANCZOS),
                           np.float32) / 255.0 * clamp(pi * 3) * (1 - pout)
        cx = x + (i % 3) * (cell + gap)
        cy = gy + (i // 3) * (cell + gap) + (1 - ease_out_expo(pi)) * 40
        blit_float(frame, ICON_GRAD[:cell, :cell], small, cx, cy)
    tb = dict(t0=rc["t0"] + 0.55, t1=rc["t1"], x=x, y=rc["y"], anim="rise", stagger=0.14, lines=rc["lines"])
    draw_text_block(frame, tb, t)


# ------------------------------------------------------------------ end card
LOGO = Image.open(os.path.join(SRC, P["endcard"]["logo"])).convert("RGBA")
EC = P["endcard"]
LOGO_W = EC["logo_width"]
LOGO_H = round(LOGO.height * LOGO_W / LOGO.width)
LOGO_FINAL = np.asarray(LOGO.resize((LOGO_W, LOGO_H), Image.LANCZOS))
GLOW = np.exp(-(((xx - W / 2) / 520) ** 2 + ((yy - EC["logo_cy"]) / 520) ** 2)).astype(np.float32)[..., None]
RING_GRAD = brand_gradient(1000, 1000, 0.6)


def rings_alpha(t, k_in):
    S = 1000
    im = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(im)
    c = S / 2
    specs = [(470, 3, 0.35, 200), (430, 2, -0.22, 120), (395, 5, 0.15, 70), (500, 1, -0.1, 300)]
    for k, (rr, w, spd, span) in enumerate(specs):
        rr2 = rr * (0.9 + 0.1 * k_in)
        start = (t * spd * 180 / math.pi * 1.0 + k * 77) % 360
        sweep = span * k_in
        d.arc([c - rr2, c - rr2, c + rr2, c + rr2], start, start + sweep, fill=int(255 * 0.75), width=w)
        d.arc([c - rr2, c - rr2, c + rr2, c + rr2], start + 180, start + 180 + sweep * 0.4, fill=int(255 * 0.45), width=w)
    return np.asarray(im, np.float32) / 255.0


def draw_endcard(frame, t):
    t0 = EC["t0"]
    # scene 5 background treatment (from 33.28): footage pushed back toward navy + blur
    s5 = 33.28
    if t >= s5:
        k = ease_io((t - s5) / (t0 - s5 + 0.4))
        small = Image.fromarray(frame.clip(0, 255).astype(np.uint8)).resize((W // 4, H // 4), Image.BILINEAR)
        if k > 0.05:
            blur = np.asarray(small.filter(ImageFilter.GaussianBlur(1 + 5 * k)).resize((W, H), Image.BILINEAR), np.float32)
            frame[:] = frame * (1 - k * 0.8) + blur * (k * 0.8)
        dark = 0.35 + 0.45 * k
        frame[:] = frame * (1 - dark) + NAVY * dark
    if t < t0 - 0.05:
        return
    lt = t - t0
    k_in = ease_out_expo(lt / 1.2)
    # glow behind the logo (background only - logo itself untouched)
    g = GLOW * (0.32 * k_in)
    frame[:] = frame * (1 - g) + (TEAL * 0.6 + BLUE * 0.4) * g
    # shockwave ring at the hit
    if lt < 0.9:
        rad = 120 + 900 * ease_out_expo(lt / 0.9)
        dist = np.abs(np.sqrt((xx - W / 2) ** 2 + (yy - EC["logo_cy"]) ** 2) - rad)
        ring = np.exp(-(dist / 6) ** 2)[..., None] * (1 - lt / 0.9) * 0.8
        frame[:] = frame * (1 - ring) + (TEAL * 0.5 + 255 * 0.5) * ring
    # rotating brand rings
    ra = rings_alpha(t, k_in) * 0.55
    blit_float(frame, RING_GRAD, ra, W / 2 - 500, EC["logo_cy"] - 500)
    # logo: uniform scale-in + fade, never recoloured
    sc = 0.9 + 0.1 * ease_out_expo(lt / 1.0)
    op = clamp(lt / 0.45)
    if sc < 0.999:
        lw, lh = int(LOGO_W * sc), int(LOGO_H * sc)
        logo = np.asarray(LOGO.resize((lw, lh), Image.LANCZOS))
    else:
        logo, lw, lh = LOGO_FINAL, LOGO_W, LOGO_H
    blit(frame, logo, W / 2 - lw / 2, EC["logo_cy"] - lh / 2, op)
    # tagline (centered, tracking in)
    ty = EC["logo_cy"] + LOGO_H / 2 + 70
    for j, line in enumerate(EC["tagline"]):
        pj = ease_out_expo((t - EC["tagline_t"] - j * 0.18) / 1.1)
        if pj <= 0:
            continue
        st = "tag"
        arr, pad, w, h = text_img(line, st, track=round(STYLES[st]["track"] + (1 - pj) * 22))
        blit(frame, arr, W / 2 - w / 2 - pad, ty + j * 70 - pad, clamp((t - EC["tagline_t"] - j * 0.18) / 0.4))
    # gradient divider + contact line
    pc = ease_out_expo((t - EC["contact_t"]) / 0.9)
    if pc > 0:
        cy = int(ty + 2 * 70 + 50)
        bw = int(300 * pc)
        seg = brand_gradient(max(bw, 1), 4, 0)
        frame[cy:cy + 4, W // 2 - bw // 2:W // 2 - bw // 2 + bw] = seg
        arr, pad, w, h = text_img(EC["contact"], "small")
        blit(frame, arr, W / 2 - w / 2 - pad, cy + 34 - pad, clamp((t - EC["contact_t"]) / 0.5))


# ------------------------------------------------------------------ captions
CAPTIONS = json.load(open(CAPS)) if CAPS else []
CAP_Y = 1455


def draw_captions(frame, t):
    live = [c for c in CAPTIONS if c["start"] - 0.05 <= t < c["end"] + 0.1]
    for c in live[-1:]:  # only the newest caption: no overlap while one hands over to the next
            p = clamp((t - c["start"] + 0.05) / 0.15)
            q = 1 - clamp((t - c["end"]) / 0.1)
            op = p * q
            lines = c["text"].split("\n")
            imgs = [text_img(s, "cap") for s in lines]
            bw = max(i[2] for i in imgs) + 48
            bh = len(lines) * 52 + 26
            bx0 = int(W / 2 - bw / 2)
            by0 = int(CAP_Y - bh / 2 + (1 - p) * 8)
            reg = frame[by0:by0 + bh, bx0:bx0 + bw]
            a = 0.62 * op
            reg[:] = reg * (1 - a) + NAVY * a
            # rounded look: soften the 4 corners
            for (arr, pad, w, h), j in zip(imgs, range(len(imgs))):
                blit(frame, arr, W / 2 - w / 2 - pad, by0 + 13 + j * 52 - pad + 2, op)


# ------------------------------------------------------------------ frame assembly
def particles(frame, t, strength):
    if strength <= 0:
        return
    for pt in PARTICLES:
        x = (pt["x"] + pt["vx"] * t) % W
        y = (pt["y"] - pt["vy"] * t) % H
        a = pt["spr"] * pt["a"] * strength * (0.6 + 0.4 * math.sin(t * 1.5 + pt["ph"]))
        s = a.shape[0]
        blit_float(frame, pt["rgb"], a, x - s / 2, y - s / 2)


def make_frame(fi):
    t = fi / FPS
    frame = footage(t).copy()
    # grade finish: scrim for legibility
    frame *= (1 - SCRIM)
    frame += SCRIM_NAVY
    # scene 1 opening: fade up from black with a slow exposure lift
    if t < 0.6:
        frame *= ease_io(t / 0.6) * 0.9 + 0.1
    draw_endcard(frame, t)
    particles(frame, t, 0.6 if t < 33.3 else 1.0)
    for tb in P["texts"]:
        draw_text_block(frame, tb, t)
    draw_services(frame, t)
    draw_captions(frame, t)
    frame *= VIGNETTE
    frame += GRAIN[fi % len(GRAIN)]
    # end on a clean fade to navy over the last 0.25 s
    if t > P["duration"] - 0.25:
        k = (t - (P["duration"] - 0.25)) / 0.25
        frame[:] = frame * (1 - k) + NAVY * k
    return frame.clip(0, 255).astype(np.uint8)


if PREVIEW:
    os.makedirs(OUT, exist_ok=True)
    for tt in PREVIEW:
        fi = int(round(tt * FPS))
        Image.fromarray(make_frame(fi)).save(os.path.join(OUT, f"preview_{tt:05.2f}.jpg"), quality=88)
        print("preview", tt)
    sys.exit(0)

enc = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                        "-maxrate", "16M", "-bufsize", "32M",
                        "-profile:v", "high", "-level", "4.2", "-pix_fmt", "yuv420p",
                        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                        "-movflags", "+faststart", OUT], stdin=subprocess.PIPE)
for fi in range(NFR):
    enc.stdin.write(make_frame(fi).tobytes())
    if fi % 60 == 0:
        print(f"frame {fi}/{NFR}", flush=True)
enc.stdin.close()
enc.wait()
print("done", OUT)
