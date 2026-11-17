#!/usr/bin/env python3
"""Render an edit of a raw talking-head video in the Aklilu brand style.

    python render.py PROJECT_DIR --stills 3.1 14.9 52 end   preview frames (SOURCE seconds; "end" = end screen)
    python render.py PROJECT_DIR --check                    validate plan.json only
    python render.py PROJECT_DIR                            full render -> PROJECT_DIR/<name>_vN.mp4 (next free N)
    python render.py PROJECT_DIR --version 2                full render as version 2 (overwrites it)

Inputs in PROJECT_DIR: project.json (source video), cuts.json (cuts.py), plan.json
(the edit, see reference/plan-format.md), clips/<id>.mp4 (stock.py get), music/<id>.mp3.
Brand settings come from config/brand.json; fonts from fonts/ (setup.py).
The finished render is followed by a frame sheet (<name>_vN_sheet.jpg), a loudness
check, and <name>_vN_text_to_check.txt listing all on-screen Tigrinya text.
"""
from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
import time
import wave
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import SKILL_DIR, fail, hex_rgb, load_brand, need_ffmpeg, utf8_console  # noqa: E402

utf8_console()
ap = argparse.ArgumentParser()
ap.add_argument("project", type=Path)
ap.add_argument("--stills", nargs="+")
ap.add_argument("--check", action="store_true")
ap.add_argument("--version", type=int)
ARGS = ap.parse_args()

import numpy as np  # noqa: E402
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont  # noqa: E402

PROJ = ARGS.project.resolve()
for need in ("project.json", "cuts.json", "plan.json"):
    if not (PROJ / need).is_file():
        fail(f"{PROJ / need} is missing")
META = json.loads((PROJ / "project.json").read_text(encoding="utf-8"))
SRC = Path(META["source"])
TR = PROJ / "transcript.json"
CLIPS = PROJ / "clips"
BRAND = load_brand()
W, H = 1920, 1080
cuts = json.loads((PROJ / "cuts.json").read_text(encoding="utf-8"))
FPS_F = Fraction(*cuts["fps"])
FPS = float(FPS_F)
RATE = f"{FPS_F.numerator}/{FPS_F.denominator}"
KEEP = cuts["keep_frames"]
plan = json.loads((PROJ / "plan.json").read_text(encoding="utf-8"))

C = {k: hex_rgb(v) for k, v in BRAND["colors"].items()}
BLUE, WHITE, INK, GREY, MUTED, LINE = C["brand"], C["white"], C["ink"], C["light_grey"], C["muted"], C["line"]
LH = BRAND.get("line_height", 1.35)
FONT_GEEZ = SKILL_DIR / BRAND["fonts"]["tigrinya"]
FONT_NOTO = SKILL_DIR / BRAND["fonts"]["tigrinya_fallback"]
FONT_INTER = SKILL_DIR / BRAND["fonts"]["latin"]
for fp in (FONT_GEEZ, FONT_INTER):
    if not fp.is_file():
        fail(f"Font missing: {fp}. Run scripts/setup.py")
SPK = (1330, 200, 460, 750)
SPK_R = 40
CARD = (110, 235, 1140, 641)
CARD_R = 32
END_S = float(BRAND["end_screen"]["seconds"])
WARN = []

# ---------------- text clean-up: brand spellings, banned names ----------------
def fix_text(s):
    if not isinstance(s, str):
        return s
    for bad, good in BRAND.get("spelling_overrides", {}).items():
        if bad in s:
            s = s.replace(bad, good)
            WARN.append(f"spelling: replaced {bad} -> {good}")
    for b in BRAND.get("banned_names", []):
        if b.lower() in s.lower():
            fail(f"Banned name '{b}' appears in plan text: {s}")
    return s

def walk(o):
    if isinstance(o, dict):
        return {k: (walk(v) if k not in ("id", "type", "mode", "file") else v) for k, v in o.items()}
    if isinstance(o, list):
        return [walk(v) for v in o]
    return fix_text(o)

plan = walk(plan)
ALL_TEXT = []  # (source time, text) for the client's checklist

# ---------------- time mapping ----------------
src2out, n_out = {}, 0
for s, e in KEEP:
    for f in range(s, e):
        src2out[f] = n_out
        n_out += 1
kept_sorted = sorted(src2out)
END_FRAMES = int(round(END_S * FPS))

def out_frame(t):
    f = int(round(float(t) * FPS))
    if f in src2out:
        return src2out[f]
    import bisect
    i = bisect.bisect_left(kept_sorted, f)
    return src2out[kept_sorted[i]] if i < len(kept_sorted) else n_out

def clamp(x):
    return min(max(x, 0.0), 1.0)

def ease(x):
    return 1 - (1 - clamp(x)) ** 3

# ---------------- gentle zoom on the speaker ----------------
words_tr = [w for w in json.loads(TR.read_text(encoding="utf-8"))["words"] if w["type"] == "word"] if TR.is_file() else []

def build_shots():
    toggles = [0]
    cut_out = [src2out[s] for s, _ in KEEP[1:] if s in src2out]
    sent_out = [out_frame(w["end"] + 0.05) for w in words_tr if w["text"].rstrip("”\"").endswith(("።", "?", "፧"))]
    for c in sorted(set(cut_out + sent_out)):
        since = (c - toggles[-1]) / FPS
        if (c in cut_out and since >= 2.5) or (c not in cut_out and since >= 7.0):
            toggles.append(c)
    return toggles

SHOTS = build_shots()

def zoom_at(o):
    import bisect
    i = bisect.bisect_right(SHOTS, o) - 1
    base = 1.0 if i % 2 == 0 else 1.12
    return base * (1 + 0.025 * min(1.0, (o - SHOTS[i]) / (8 * FPS)))

# ---------------- neutral grade (never tints the footage) ----------------
def make_lut():
    x = np.linspace(0, 1, 256)
    s = x * x * (3 - 2 * x)
    y = np.clip((x + (s - x) * 0.10) * 1.02, 0, 1)
    return [int(v * 255 + 0.5) for v in y] * 3

LUT = make_lut()
_yy, _xx = np.mgrid[0:H, 0:W]
_d = np.sqrt(((_xx - W / 2) / (W / 2)) ** 2 + ((_yy - H * 0.45) / (H / 2)) ** 2)
VIGNETTE = Image.fromarray(np.repeat(((1 - 0.16 * np.clip(_d - 0.65, 0, 1) ** 1.5) * 255).astype(np.uint8)[..., None], 3, 2))
del _yy, _xx, _d

def grade(img):
    return ImageEnhance.Color(img.point(LUT)).enhance(0.92)

def speaker_full(src, o):
    z = zoom_at(o)
    cw, ch = W / z, H / z
    x0, y0 = (W - cw) / 2, (H - ch) * 0.30
    return ImageChops.multiply(src.resize((W, H), Image.BICUBIC, box=(x0, y0, x0 + cw, y0 + ch)), VIGNETTE)

# ---------------- fonts and text ----------------
_f = {}
def geez(size, noto=False):
    k = ("n" if noto else "g", size)
    if k not in _f:
        _f[k] = ImageFont.truetype(str(FONT_NOTO if noto else FONT_GEEZ), size)
    return _f[k]

def inter(size, weight="SemiBold"):
    if (weight, size) not in _f:
        f = ImageFont.truetype(str(FONT_INTER), size)
        try:
            f.set_variation_by_name(weight)
        except Exception:
            pass
        _f[(weight, size)] = f
    return _f[(weight, size)]

_NOTDEF = None
_cover = {}
def geez_has(text):
    """True if Geez Able has a real glyph for every character (missing ones render as boxes)."""
    global _NOTDEF
    f = geez(60)
    if _NOTDEF is None:
        m = f.getmask("\U000F0000")
        _NOTDEF = (m.getbbox(), bytes(m))
    for ch in text:
        if ch.isspace() or ch in _cover:
            if _cover.get(ch, True) is False:
                return False
            continue
        m = f.getmask(ch)
        _cover[ch] = not (m.getbbox() == _NOTDEF[0] and bytes(m) == _NOTDEF[1])
        if not _cover[ch]:
            return False
    return True

def is_latin(s):
    return all(ord(c) < 0x1200 for c in s)

def wfont(word, size, weight="SemiBold"):
    if is_latin(word):
        return inter(int(size * 0.86), weight)
    if geez_has(word):
        return geez(size)
    if FONT_NOTO.is_file():
        WARN.append(f"font fallback: '{word}' has characters missing from Geez Able; used Noto Sans Ethiopic")
        return geez(size, noto=True)
    WARN.append(f"font: '{word}' has characters missing from Geez Able and no fallback font is installed")
    return geez(size)

_layers = {}
PAD = 16
def word_layer(word, size, fill, weight="SemiBold"):
    key = (word, size, fill, weight)
    if key not in _layers:
        f = wfont(word, size, weight)
        dy = geez(size).getmetrics()[0] - f.getmetrics()[0]
        w = int(f.getlength(word)) + 2 * PAD
        h = int(size * 1.5) + 2 * PAD
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(layer).text((PAD, PAD + dy), word, font=f, fill=fill + (255,))
        _layers[key] = layer
    return _layers[key]

def layout(words, size, max_w=None, weight="SemiBold"):
    """Positions for words; lines only break between words, never inside one."""
    space = geez(size).getlength(" ") * 1.15
    pos, x, y, widths = [], 0.0, 0.0, []
    for wd in words:
        wl = wfont(wd, size, weight).getlength(wd)
        if max_w and x > 0 and x + wl > max_w:
            x, y = 0.0, y + size * LH
        pos.append((x, y))
        widths.append(wl)
        x += wl + space
    return pos, y + size * LH, widths

def paste(dst, layer, xy, alpha=1.0):
    if alpha <= 0.01:
        return
    mask = layer.getchannel("A")
    if alpha < 0.995:
        mask = mask.point(lambda v: int(v * alpha))
    dst.paste(layer, (int(round(xy[0])), int(round(xy[1]))), mask)

def draw_words(dst, xy, words, size, fill, alphas=None, hl=(), rise=None, max_w=None):
    pos, h, _ = layout(words, size, max_w)
    for i, (wd, (x, y)) in enumerate(zip(words, pos)):
        a = 1.0 if alphas is None else alphas[i]
        paste(dst, word_layer(wd, size, BLUE if i in hl else fill), (xy[0] + x - PAD, xy[1] + y - PAD + (0 if rise is None else rise[i])), a)
    return h

def rounded_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    return m

def shadow_box(img, box, r, fill, blur=26, alpha=70, dy=14):
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((box[0], box[1] + dy, box[2], box[3] + dy), r, fill=(17, 17, 17, alpha))
    sh = sh.filter(ImageFilter.GaussianBlur(blur))
    img.paste(sh, (0, 0), sh)
    ImageDraw.Draw(img).rounded_rectangle(box, r, fill=fill)

def box_layer(w, h, r, fill, alpha=255, shadow=True):
    m = 40
    layer = Image.new("RGBA", (w + 2 * m, h + 2 * m), (0, 0, 0, 0))
    if shadow:
        ImageDraw.Draw(layer).rounded_rectangle((m, m + 8, m + w, m + h + 8), r, fill=(17, 17, 17, 85))
        layer = layer.filter(ImageFilter.GaussianBlur(14))
    ImageDraw.Draw(layer).rounded_rectangle((m, m, m + w, m + h), r, fill=fill + (alpha,))
    return layer, m

def label_layer(text, size=52):
    ws = text.split()
    pos, _, widths = layout(ws, size)
    tw = pos[-1][0] + widths[-1]
    bw, bh = int(tw) + 64, int(size * 1.5) + 24
    layer, m = box_layer(bw, bh, 16, WHITE)
    draw_words(layer, (m + 32, m + 12 + size * 0.06), ws, size, INK)
    return layer, m

def base_bg(color, wordmark=True, site=False, card=False, speaker=True):
    img = Image.new("RGB", (W, H), color)
    d = ImageDraw.Draw(img)
    if wordmark:
        d.text((130, 96), BRAND["channel_name"], font=inter(44, "Bold"), fill=INK)
    if site:
        d.text((W - 130, 104), BRAND["website"], font=inter(34, "Medium"), fill=MUTED, anchor="ra")
    if card:
        x, y, w, h = CARD
        shadow_box(img, (x, y, x + w, y + h), CARD_R, WHITE)
    if speaker:
        x, y, w, h = SPK
        shadow_box(img, (x, y, x + w, y + h), SPK_R, WHITE)
    return img

BG_TITLE = base_bg(GREY, site=True)
BG_SLIDE = base_bg(GREY)
BG_CARD = base_bg(GREY, card=True)
SPK_MASK = rounded_mask(SPK[2], SPK[3], SPK_R)
CARD_MASK = rounded_mask(CARD[2], CARD[3], CARD_R)

def put_speaker(dst, src):
    x, y, w, h = SPK
    cw = 1000 * w / h
    dst.paste(src.resize((w, h), Image.BICUBIC, box=(W / 2 - cw / 2, 45, W / 2 + cw / 2, 1045)), (x, y), SPK_MASK)

def chip_layer(text, size=64, pad=(34, 16), r=18):
    f = inter(size, "Bold")
    b = f.getbbox(text)
    w, h = b[2] - b[0] + 2 * pad[0], b[3] - b[1] + 2 * pad[1]
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((0, 0, w - 1, h - 1), r, fill=BLUE + (255,))
    d.text((pad[0] - b[0], pad[1] - b[1]), text, font=f, fill=WHITE + (255,))
    return layer

# ---------------- stock clip reader ----------------
class Clip:
    def __init__(self, cid, ss, size):
        self.path, self.ss, self.size = CLIPS / f"{cid}.mp4", float(ss), size
        self.proc, self.next, self.last = None, None, None

    def get(self, k):
        w, h = self.size
        if self.proc is None or k != self.next:
            if self.proc:
                self.proc.kill()
            self.proc = subprocess.Popen(
                ["ffmpeg", "-v", "quiet", "-ss", f"{self.ss + k / FPS:.3f}", "-i", str(self.path), "-an",
                 "-vf", f"fps={RATE},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}",
                 "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, bufsize=w * h * 3 * 2)
        buf = self.proc.stdout.read(w * h * 3)
        self.next = k + 1
        if len(buf) == w * h * 3:
            self.last = Image.frombuffer("RGB", (w, h), buf, "raw", "RGB", 0, 1).copy()
        return self.last or Image.new("RGB", self.size, GREY)

# ---------------- static cards ----------------
def make_chapter(e):
    img = base_bg(WHITE, speaker=False)
    d = ImageDraw.Draw(img)
    d.text((130, 330), str(e["number"]), font=inter(300, "Bold"), fill=BLUE)
    d.rectangle((130, 700, 310, 710), fill=BLUE)
    draw_words(img, (130, 760), e["words"], 112, INK, max_w=1600)
    total = int(e.get("total", e["number"]))
    for k in range(total):
        cx = W - 130 - (total - 1 - k) * 54
        d.ellipse((cx - 14, 108, cx + 14, 136), fill=BLUE if k == e["number"] - 1 else LINE)
    return img

def make_end():
    img = base_bg(GREY, speaker=False)
    d = ImageDraw.Draw(img)
    d.text((130, 250), BRAND["channel_name"], font=inter(150, "Bold"), fill=INK)
    d.rectangle((130, 440, 310, 450), fill=BLUE)
    cta = fix_text(plan.get("end_screen", {}).get("cta", BRAND["end_screen"]["cta"])).split()
    pos, _, widths = layout(cta, 64)
    cw = int(pos[-1][0] + widths[-1])
    shadow_box(img, (130, 540, 130 + cw + 120, 670), 22, BLUE, blur=20, alpha=80, dy=10)
    draw_words(img, (190, 540 + (130 - 64 * 1.25) / 2), cta, 64, WHITE)
    d = ImageDraw.Draw(img)
    d.text((130, 760), BRAND["website"], font=inter(64, "SemiBold"), fill=INK)
    d.text((130, 850), BRAND["youtube_handle"], font=inter(44, "Medium"), fill=MUTED)
    for bx, by in ((1090, 180), (1090, 600)):
        shadow_box(img, (bx, by, bx + 640, by + 360), 28, WHITE, alpha=45)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((bx, by, bx + 640, by + 360), 28, outline=LINE, width=3)
        d.polygon([(bx + 290, by + 140), (bx + 290, by + 220), (bx + 360, by + 180)], fill=(190, 197, 207))
    ALL_TEXT.append(("end screen", " ".join(cta)))
    return img

# ---------------- validate + prepare events ----------------
BASE_TYPES = ("title", "chapter", "flow", "list", "broll")
OVER_TYPES = ("lower_third", "callout", "counter")
EVENTS, errors = [], []
for n, ev in enumerate(plan.get("events", [])):
    t = ev.get("type")
    where = f"event {n + 1} ({t})"
    if t not in BASE_TYPES + OVER_TYPES:
        errors.append(f"{where}: unknown type")
        continue
    if "start" not in ev or "end" not in ev or float(ev["end"]) <= float(ev["start"]):
        errors.append(f"{where}: needs start < end")
        continue
    e = dict(ev)
    e["o0"], e["o1"] = out_frame(ev["start"]), min(out_frame(ev["end"]), n_out)
    if e["o1"] <= e["o0"]:
        errors.append(f"{where}: lands entirely inside a removed pause; widen start/end")
        continue
    if t in ("title", "flow", "list"):
        if not e.get("items"):
            errors.append(f"{where}: needs items")
            continue
        for it in e["items"]:
            it["o"] = out_frame(it.get("t", ev["start"]))
            ALL_TEXT.append((it.get("t", ev["start"]), it["text"]))
    if t == "title":
        e["chip"] = chip_layer(str(ev.get("badge", ""))) if ev.get("badge") else None
    elif t == "chapter":
        ALL_TEXT.append((ev["start"], " ".join(ev["words"])))
        e["img"] = make_chapter(e)
    elif t == "list":
        ALL_TEXT.append((ev["start"], " ".join(ev["title"])))
    elif t == "flow" and ev.get("cross_at"):
        e["cross_o"] = out_frame(ev["cross_at"])
    elif t == "broll":
        if ev.get("mode") not in ("full", "card"):
            errors.append(f"{where}: mode must be 'full' or 'card'")
            continue
        size = (W, H) if ev["mode"] == "full" else (CARD[2], CARD[3])
        for c in e["clips"]:
            if not (CLIPS / f"{c['id']}.mp4").is_file():
                errors.append(f"{where}: clip {c['id']} not downloaded (stock.py get)")
            c["o"] = out_frame(c.get("t", ev["start"]))
            c["reader"] = Clip(c["id"], c.get("ss", 0), size)
            c["label_l"] = label_layer(c["label"], 60 if ev["mode"] == "full" else 46) if c.get("label") else None
            if c.get("label"):
                ALL_TEXT.append((c.get("t", ev["start"]), c["label"]))
    elif t == "counter":
        e["o_t"] = out_frame(ev.get("t", ev["start"]))
    elif t == "lower_third":
        name = ev.get("name") or BRAND["presenter_name_tigrinya"]
        sub_t = ev.get("sub") or BRAND["website"]
        ALL_TEXT.append((ev["start"], name))
        nm = name.split()
        pos, _, widths = layout(nm, 72)
        nw = int(pos[-1][0] + widths[-1])
        bar, m = box_layer(nw + 96, 124, 16, BLUE)
        draw_words(bar, (m + 48, m + (124 - 72 * 1.3) / 2), nm, 72, WHITE)
        f2 = inter(40, "SemiBold")
        sub, m2 = box_layer(int(f2.getlength(sub_t)) + 72, 70, 12, WHITE, shadow=False)
        ImageDraw.Draw(sub).text((m2 + 36, m2 + 35), sub_t, font=f2, fill=INK + (255,), anchor="lm")
        e["bar"], e["sub_l"], e["m"] = bar, sub, m
    elif t == "callout":
        if len(ev["lines"]) > 2:
            errors.append(f"{where}: captions have at most 2 lines")
        ALL_TEXT.append((ev["start"], " / ".join(" ".join(l) for l in ev["lines"])))
    EVENTS.append(e)

BASES = sorted([e for e in EVENTS if e["type"] in BASE_TYPES], key=lambda e: e["o0"])
for a, b in zip(BASES, BASES[1:]):
    if b["o0"] < a["o1"]:
        errors.append(f"full-screen events overlap: {a['type']} @ {a['start']}s and {b['type']} @ {b['start']}s")
music = plan.get("music")
if music and not (PROJ / music["file"]).is_file():
    errors.append(f"music file {music['file']} not found (stock.py music)")
if errors:
    fail("plan.json problems:\n  - " + "\n  - ".join(errors))
END_IMG = make_end()
FADE = 6

# ---------------- base renderers ----------------
def draw_title(src, e, o):
    s = BG_TITLE.copy()
    put_speaker(s, src)
    y0 = 470
    if e["chip"]:
        paste(s, e["chip"], (130, 330), ease((o - e["o0"]) / 8))
    else:
        y0 = 400
    ws = [it["text"] for it in e["items"]]
    al = [ease((o - it["o"] + 1) / 7) for it in e["items"]]
    h = draw_words(s, (130, y0), ws, 128, INK, alphas=al, hl=set(e.get("hl", [])), rise=[(1 - a) * 28 for a in al], max_w=1050)
    q = ease((o - e["items"][-1]["o"] - 3) / 10)
    if q > 0:
        ImageDraw.Draw(s).rectangle((130, y0 + h + 26, 130 + 180 * q, y0 + h + 36), fill=BLUE)
    return s

def draw_chapter(src, e, o):
    return e["img"]

def draw_flow(src, e, o):
    s = BG_SLIDE.copy()
    put_speaker(s, src)
    d = ImageDraw.Draw(s)
    n, size = len(e["items"]), 84
    gap = 110
    bw = min(300, int((1140 - (n - 1) * gap) / n))
    bh = 170
    total = n * bw + (n - 1) * gap
    x0, cy = 130 + (1140 - total) // 2, 560
    for k, it in enumerate(e["items"]):
        a = ease((o - it["o"] + 1) / 8)
        x = x0 + k * (bw + gap)
        if k > 0 and a > 0:
            ax0, ax1 = x - gap + 22, x - 22
            d.line((ax0, cy, ax0 + (ax1 - ax0) * a, cy), fill=INK, width=6)
            if a > 0.95:
                d.polygon([(ax1 + 4, cy), (ax1 - 18, cy - 14), (ax1 - 18, cy + 14)], fill=INK)
        if a > 0:
            box, m = box_layer(bw, bh, 22, WHITE)
            paste(s, box, (x - m, cy - bh / 2 - m + (1 - a) * 24), a)
            wl = wfont(it["text"], size).getlength(it["text"])
            paste(s, word_layer(it["text"], size, INK), (x + (bw - wl) / 2 - PAD, cy - size * 0.66 - PAD + (1 - a) * 24), a)
    if e.get("cross_o") is not None and o >= e["cross_o"]:
        q = ease((o - e["cross_o"] + 1) / 9)
        ImageDraw.Draw(s).line((x0 - 30, cy, x0 - 30 + (total + 60) * q, cy), fill=INK, width=14)
    return s

def draw_list(src, e, o):
    s = BG_SLIDE.copy()
    put_speaker(s, src)
    left, size, step = 130, 84, 150
    p0 = ease((o - e["o0"]) / 9)
    tw = e["title"]
    block = 112 * LH + 70 + len(e["items"]) * step
    y = (H - block) / 2 + 20
    draw_words(s, (left, y + (1 - p0) * 24), tw, 112, INK, alphas=[p0] * len(tw), hl=set(e.get("hl", [])))
    y += 112 * LH + 26
    if p0 > 0:
        ImageDraw.Draw(s).rectangle((left, y, left + 180 * p0, y + 10), fill=BLUE)
    y += 54
    for k, it in enumerate(e["items"]):
        a = ease((o - it["o"] + 1) / 8)
        paste(s, word_layer(f"{k + 1}", 104, BLUE, "Bold"), (left - PAD, y - PAD - 6 + (1 - a) * 24), a)
        ws = it["text"].split()
        draw_words(s, (left + 110, y + (1 - a) * 24), ws, size, INK, alphas=[a] * len(ws))
        y += step
    return s

def draw_broll(src, e, o):
    c = e["clips"][0]
    for cc in e["clips"]:
        if cc["o"] <= o:
            c = cc
    k = max(0, o - c["o"])
    img = c["reader"].get(k)
    z = 1.0 + 0.05 * min(1.0, k / (6 * FPS))
    w, h = img.size
    cw, ch = w / z, h / z
    img = img.resize((w, h), Image.BILINEAR, box=((w - cw) / 2, (h - ch) / 2, (w + cw) / 2, (h + ch) / 2))
    a = ease((o - c["o"] - 3) / 8)
    if e["mode"] == "full":
        s = img
        if c["label_l"]:
            lay, m = c["label_l"]
            paste(s, lay, (110 - m, H - 130 - (lay.height - 2 * m) - m + (1 - a) * 24), a)
        return s
    s = BG_CARD.copy()
    put_speaker(s, src)
    s.paste(img, CARD[:2], CARD_MASK)
    if c["label_l"]:
        lay, m = c["label_l"]
        paste(s, lay, (CARD[0] + 36 - m, CARD[1] + CARD[3] - 36 - (lay.height - 2 * m) - m + (1 - a) * 20), a)
    return s

DRAW = {"title": draw_title, "chapter": draw_chapter, "flow": draw_flow, "list": draw_list, "broll": draw_broll}

def in_base(o):
    return any(b["o0"] <= o < b["o1"] for b in BASES)

def overlays(frame, o):
    for e in EVENTS:
        if e["type"] in BASE_TYPES or not (e["o0"] <= o < e["o1"]):
            continue
        a = min(ease((o - e["o0"] + 1) / 8), ease((e["o1"] - o) / 8))
        rise = (1 - ease((o - e["o0"] + 1) / 10)) * 26
        if e["type"] == "lower_third":
            m = e["m"]
            paste(frame, e["bar"], (120 - m, 830 - m + rise), a)
            paste(frame, e["sub_l"], (120 - m, 830 + 124 - m + rise), a)
        elif e["type"] == "callout":
            size = 70
            rows = [layout(ln, size) for ln in e["lines"]]
            widths = [p[-1][0] + ws[-1] for p, _, ws in rows]
            bw, bh = int(max(widths)) + 110, int(size * LH * len(rows)) + 60
            bx, by = (W - bw) // 2, H - 110 - bh
            box, m = box_layer(bw, bh, 22, INK, alpha=190, shadow=False)
            paste(frame, box, (bx - m, by - m + rise), a)
            for li, (ln, (pos, _, ws)) in enumerate(zip(e["lines"], rows)):
                x = (W - widths[li]) / 2
                y = by + 30 + li * size * LH + rise
                for wi, wd in enumerate(ln):
                    if [li, wi] == e.get("hl") and a > 0.5:
                        ImageDraw.Draw(frame).rounded_rectangle((x + pos[wi][0] - 14, y + 2, x + pos[wi][0] + ws[wi] + 14, y + size * 1.2 + 4), 10, fill=BLUE)
                    paste(frame, word_layer(wd, size, WHITE), (x + pos[wi][0] - PAD, y - PAD), a)
        elif e["type"] == "counter":
            p = clamp((o - e["o_t"]) / (e.get("dur", 0.9) * FPS))
            v = e["value"]
            step = 10 ** max(0, len(str(int(v))) - 3)
            val = v if p >= 1 else int(round(v * (1 - (1 - p) ** 3) / step) * step)
            f = inter(150, "Bold")
            final = f"{e.get('prefix', '')}{v:,}{e.get('suffix', '')}"
            bw, bh = int(f.getlength(final)) + 140, 230
            box, m = box_layer(bw, bh, 28, BLUE)
            bx, by = (W - bw) // 2, int(H * 0.58)
            paste(frame, box, (bx - m, by - m + rise), a)
            txt = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
            ImageDraw.Draw(txt).text((70, bh / 2), f"{e.get('prefix', '')}{val:,}{e.get('suffix', '')}", font=f, fill=WHITE + (255,), anchor="lm")
            paste(frame, txt, (bx, by + rise), a)

def compose(src_raw, o, fade_in=True):
    src = grade(src_raw)
    base = next((b for b in BASES if b["o0"] <= o < b["o1"]), None)
    if base:
        s = DRAW[base["type"]](src, base, o)
        a_in = 1.0 if in_base(base["o0"] - 2) else ease((o - base["o0"] + 1) / FADE)
        a_out = 1.0 if (in_base(base["o1"] + 1) or base["o1"] >= n_out) else ease((base["o1"] - o) / FADE)
        a = min(a_in, a_out)
        frame = s.copy() if a >= 0.999 else Image.blend(speaker_full(src, o), s, a)
    else:
        frame = speaker_full(src, o)
    overlays(frame, o)
    k = ease((o + 1) / 8) if fade_in else 1
    if k < 0.999:
        frame = Image.eval(frame, lambda v: int(v * k))
    return frame

def end_frame(last, k):
    f = Image.blend(last, END_IMG, ease((k + 1) / 12))
    q = ease((END_FRAMES - k) / 14)
    return f if q >= 0.999 else Image.eval(f, lambda v: int(v * q))

# ---------------- source reading ----------------
def read_frames(wanted=None):
    p = subprocess.Popen(["ffmpeg", "-v", "quiet", "-i", str(SRC), "-an",
                          "-vf", f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, bufsize=W * H * 3 * 4)
    i, last = 0, max(wanted) if wanted else kept_sorted[-1]
    while i <= last:
        buf = p.stdout.read(W * H * 3)
        if len(buf) < W * H * 3:
            break
        if (wanted and i in wanted) or (not wanted and i in src2out):
            yield i, Image.frombuffer("RGB", (W, H), buf, "raw", "RGB", 0, 1)
        i += 1
    p.kill()

def render_video(tmp_video):
    enc = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", RATE, "-i", "-",
         "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "medium", "-crf", "19",
         "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(tmp_video)],
        stdin=subprocess.PIPE)
    last, t0 = None, time.time()
    for f, img in read_frames():
        o = src2out[f]
        last = compose(img, o)
        enc.stdin.write(last.tobytes())
        if o and o % int(FPS * 20) == 0:
            el = time.time() - t0
            print(f"  video {o / n_out:5.1%}  ({el / 60:.1f} min elapsed, ~{el / o * (n_out - o) / 60:.1f} min left)", flush=True)
    for k in range(END_FRAMES):
        enc.stdin.write(end_frame(last, k).tobytes())
    enc.stdin.close()
    enc.wait()

def render_audio(tmp_wav):
    sr = 48000
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(SRC), "-vn", "-ac", "2", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(pcm, np.float32).reshape(-1, 2)
    spf = sr / FPS
    fade = int(sr * 0.005)
    ramp = np.linspace(0, 1, fade, dtype=np.float32)[:, None]
    parts = []
    for s, e in KEEP:
        i0, i1 = int(round(s * spf)), int(round(e * spf))
        seg = a[i0:i1].copy()
        if len(seg) < i1 - i0:
            seg = np.vstack([seg, np.zeros((i1 - i0 - len(seg), 2), np.float32)])
        if len(seg) > 2 * fade:
            seg[:fade] *= ramp
            seg[-fade:] *= ramp[::-1]
        parts.append(seg)
    out = np.vstack(parts)
    raw = PROJ / "_cut_raw.wav"
    with wave.open(str(raw), "wb") as w:
        w.setnchannels(2); w.setsampwidth(3); w.setframerate(sr)
        w.writeframes((np.clip(out, -1, 1) * 8388607).astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes())
    clean = "highpass=f=85,afftdn=nr=12:nf=-46:tn=0"
    m = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(raw), "-af",
                        clean + ",loudnorm=I=-15:TP=-2:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    j = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
    ln = (f"loudnorm=I=-15:TP=-2:LRA=11:measured_I={j['input_i']}:measured_TP={j['input_tp']}:"
          f"measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true")
    total = (n_out + END_FRAMES) / FPS
    voice = f"[0:a]{clean},{ln},apad=whole_dur={total:.3f}[v]"
    if music:
        gain = music.get("gain_db", BRAND["music"]["gain_db"])
        fc = (f"{voice};[1:a]aloop=loop=-1:size=2e9,atrim=0:{total:.3f},loudnorm=I=-20:TP=-3:LRA=7,"
              f"volume={gain}dB,afade=t=in:d=1.5,afade=t=out:st={total - 3:.3f}:d=3[m];"
              f"[v][m]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.79[a]")
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-i", str(PROJ / music["file"]), "-filter_complex", fc, "-map", "[a]"]
    else:
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(raw), "-filter_complex", voice, "-map", "[v]"]
    subprocess.run(cmd + ["-t", f"{total:.3f}", "-ar", "48000", str(tmp_wav)], check=True)
    raw.unlink()

def sheet(images, dest, cols=2):
    rows = (len(images) + cols - 1) // cols
    tw, th = 1920 // cols, 1080 // cols
    s = Image.new("RGB", (1920, rows * th), (50, 50, 50))
    for i, im in enumerate(images):
        s.paste(im.resize((tw, th)), ((i % cols) * tw, (i // cols) * th))
    s.save(dest, quality=82)

def text_checklist(dest):
    lines = ["On-screen Tigrinya text in this video. Please check spelling and wording.",
             "Times are in the ORIGINAL raw video.", ""]
    for i, (t, txt) in enumerate(ALL_TEXT, 1):
        tt = f"{int(float(t) // 60)}:{int(float(t) % 60):02d}" if not isinstance(t, str) else t
        lines.append(f"{i:2d}. [{tt}]  {txt}")
    dest.write_text("\n".join(lines), encoding="utf-8")

def report_warnings():
    for w in dict.fromkeys(WARN):
        print("WARNING:", w)

if __name__ == "__main__":
    need_ffmpeg()
    if ARGS.check:
        report_warnings()
        print(f"plan.json OK: {len(EVENTS)} events, output {(n_out + END_FRAMES) / FPS:.1f}s")
        sys.exit()
    if ARGS.stills:
        st = PROJ / "stills"
        st.mkdir(exist_ok=True)
        for old in st.glob("*.jpg"):
            old.unlink()
        times = [float(x) for x in ARGS.stills if x != "end"]
        want = {}
        for t in times:
            f = int(round(t * FPS))
            if f not in src2out:
                import bisect
                i = bisect.bisect_left(kept_sorted, f)
                f = kept_sorted[min(i, len(kept_sorted) - 1)]
            want[f] = t
        ims = []
        for f, img in read_frames(set(want)):
            im = compose(img, src2out[f], fade_in=False)
            im.save(st / f"t{want[f]:07.1f}.jpg", quality=88)
            ims.append((want[f], im))
        ims.sort(key=lambda x: x[0])
        pics = [im for _, im in ims] + ([END_IMG] if "end" in ARGS.stills else [])
        for n in range(0, len(pics), 8):
            sheet(pics[n:n + 8], st / f"sheet_{n // 8 + 1}.jpg")
        report_warnings()
        print(f"{len(pics)} stills -> {st} (look at sheet_*.jpg)")
        sys.exit()
    stem = SRC.stem.strip()
    if ARGS.version:
        ver = ARGS.version
    else:
        ver = 1
        while (PROJ / f"{stem}_v{ver}.mp4").exists():
            ver += 1
    out = PROJ / f"{stem}_v{ver}.mp4"
    print(f"Rendering {out.name}: {(n_out + END_FRAMES) / FPS / 60:.1f} min of video "
          f"({len(KEEP) - 1} pause cuts, {len(EVENTS)} edit events)")
    tmp_v, tmp_a = PROJ / "_video.mp4", PROJ / "_audio.wav"
    render_audio(tmp_a)
    render_video(tmp_v)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp_v), "-i", str(tmp_a), "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", str(out)], check=True)
    tmp_v.unlink(); tmp_a.unlink()
    # checks: frame sheet, loudness, text list
    sheet_path = PROJ / f"{stem}_v{ver}_sheet.jpg"
    subprocess.run(["ffmpeg", "-v", "quiet", "-y", "-i", str(out), "-an", "-vf",
                    f"fps=1/{max(2, int((n_out / FPS) // 60))},scale=320:-2,tile=6x10", "-frames:v", "1", "-q:v", "4", str(sheet_path)])
    loud = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(out), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    li = [l.strip() for l in loud.splitlines() if l.strip().startswith(("I:", "Peak:"))][-2:]
    text_checklist(PROJ / f"{stem}_v{ver}_text_to_check.txt")
    report_warnings()
    print(f"DONE -> {out}")
    print(f"  frame sheet: {sheet_path}")
    print(f"  loudness: {' | '.join(li)}  (target about -15 LUFS)")
    print(f"  text to check: {PROJ / f'{stem}_v{ver}_text_to_check.txt'}")
