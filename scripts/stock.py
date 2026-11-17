#!/usr/bin/env python3
"""Find and download stock footage and music for an edit.

    python stock.py search PROJECT_DIR "Ethiopian businessman office" ["query 2" ...] [--n 15]
        Searches Pexels (if PEXELS_API_KEY is set) or Mixkit, saves the results and a
        labelled thumbnail sheet per query to PROJECT_DIR/stock/<query>.jpg.
        LOOK AT THE SHEETS before choosing: each tile shows the clip id and length.

    python stock.py get PROJECT_DIR px_123456 mk_4280 ...
        Downloads the chosen clips to PROJECT_DIR/clips/<id>.mp4 and prints their lengths.

    python stock.py music PROJECT_DIR [--id 623]
        Downloads a Mixkit music track to PROJECT_DIR/music/<id>.mp3 (default from brand.json).

Licences: Pexels and Mixkit footage/music are free for commercial use without attribution.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import UA, env_key, fail, load_brand, need_ffmpeg, utf8_console  # noqa: E402


def http(url, headers=None, timeout=60):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60] or "query"


def results_path(proj):
    return proj / "stock" / "results.json"


def load_results(proj):
    p = results_path(proj)
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else {}


def search_pexels(q, n, key):
    url = "https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
        {"query": q, "per_page": n, "orientation": "landscape", "size": "medium"})
    data = json.loads(http(url, {"Authorization": key}))
    out = []
    for v in data.get("videos", []):
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4" and f.get("width")]
        if not files:
            continue
        hd = [f for f in files if f["width"] <= 1920]
        best = max(hd or files, key=lambda f: f["width"])
        out.append({"id": f"px_{v['id']}", "thumb": v.get("image"), "link": best["link"], "duration": v.get("duration"),
                    "w": best["width"], "h": best.get("height"), "page": v.get("url"), "by": (v.get("user") or {}).get("name")})
    return out


def search_mixkit(q, n):
    tag = slug(q)
    try:
        h = http(f"https://mixkit.co/free-stock-video/{tag}/").decode("utf-8", "replace")
    except Exception:
        h = http("https://mixkit.co/free-stock-video/discover/?" + urllib.parse.urlencode({"q": q})).decode("utf-8", "replace")
    out, seen = [], set()
    for m in re.finditer(r'href="/free-stock-video/([a-z0-9-]+?)-(\d+)/"', h):
        i = m.group(2)
        if i in seen:
            continue
        seen.add(i)
        out.append({"id": f"mk_{i}", "thumb": f"https://assets.mixkit.co/videos/{i}/{i}-thumb-360-0.jpg",
                    "link": f"https://assets.mixkit.co/videos/{i}/{i}-1080.mp4", "duration": None,
                    "title": m.group(1).replace("-", " ")})
        if len(out) >= n:
            break
    return out


def contact_sheet(items, dest):
    from PIL import Image, ImageDraw, ImageFont

    def thumb(it):
        try:
            im = Image.open(io.BytesIO(http(it["thumb"], timeout=30))).convert("RGB")
            w, h = im.size
            s = max(320 / w, 180 / h)
            im = im.resize((int(w * s) + 1, int(h * s) + 1))
            return im.crop((0, 0, 320, 180))
        except Exception:
            return Image.new("RGB", (320, 180), (70, 0, 0))

    with ThreadPoolExecutor(8) as ex:
        ims = list(ex.map(thumb, items))
    rows = max(1, (len(items) + 5) // 6)
    sheet = Image.new("RGB", (1920, rows * 180), (20, 20, 20))
    d = ImageDraw.Draw(sheet)
    try:
        f = ImageFont.truetype("arial.ttf", 18)
    except Exception:
        f = ImageFont.load_default()
    for i, (it, im) in enumerate(zip(items, ims)):
        x, y = (i % 6) * 320, (i // 6) * 180
        sheet.paste(im, (x, y))
        label = it["id"] + (f"  {it['duration']}s" if it.get("duration") else "")
        d.rectangle((x, y, x + 8 + 10 * len(label), y + 24), fill=(0, 0, 0))
        d.text((x + 4, y + 2), label, fill=(255, 230, 0), font=f)
    sheet.save(dest, quality=80)


def cmd_search(proj, queries, n):
    key = env_key("PEXELS_API_KEY")
    source = "Pexels" if key else "Mixkit (no PEXELS_API_KEY set)"
    res = load_results(proj)
    for q in queries:
        try:
            items = search_pexels(q, n, key) if key else search_mixkit(q, n)
        except Exception as e:
            print(f"{q!r}: search failed ({e})")
            continue
        for it in items:
            it["query"] = q
            res[it["id"]] = it
        sheet = proj / "stock" / f"{slug(q)}.jpg"
        if items:
            contact_sheet(items, sheet)
        print(f"{q!r}: {len(items)} results from {source} -> {sheet if items else 'none'}")
    results_path(proj).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")


def duration(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def cmd_get(proj, ids):
    need_ffmpeg()
    res = load_results(proj)
    for cid in ids:
        dest = proj / "clips" / f"{cid}.mp4"
        if dest.is_file() and dest.stat().st_size > 10_000:
            print(f"{cid}: already downloaded ({duration(dest):.1f}s)")
            continue
        links = []
        if cid in res:
            links.append(res[cid]["link"])
        if cid.startswith("mk_"):
            i = cid[3:]
            links += [f"https://assets.mixkit.co/videos/{i}/{i}-1080.mp4", f"https://assets.mixkit.co/videos/{i}/{i}-720.mp4"]
        if not links:
            print(f"{cid}: unknown id (search for it first)")
            continue
        for link in dict.fromkeys(links):
            try:
                dest.write_bytes(http(link, timeout=300))
                print(f"{cid}: downloaded {dest.stat().st_size // 1_048_576} MB, {duration(dest):.1f}s")
                break
            except Exception as e:
                last = e
        else:
            print(f"{cid}: download failed ({last})")


def cmd_music(proj, mid):
    mid = mid or load_brand()["music"]["default_mixkit_id"]
    dest = proj / "music" / f"{mid}.mp3"
    if not dest.is_file():
        dest.write_bytes(http(f"https://assets.mixkit.co/music/{mid}/{mid}.mp3", timeout=120))
    print(f"music: {dest} ({duration(dest):.0f}s)")


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["search", "get", "music"])
    ap.add_argument("project", type=Path)
    ap.add_argument("items", nargs="*")
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--id", type=int)
    a = ap.parse_args()
    proj = a.project.resolve()
    if not (proj / "project.json").is_file():
        fail(f"{proj} is not a project folder (run project.py first)")
    for sub in ("clips", "music", "stock"):
        (proj / sub).mkdir(exist_ok=True)
    if a.cmd == "search":
        if not a.items:
            fail("give at least one search query")
        cmd_search(proj, a.items, a.n)
    elif a.cmd == "get":
        cmd_get(proj, a.items)
    else:
        cmd_music(proj, a.id)


if __name__ == "__main__":
    main()
