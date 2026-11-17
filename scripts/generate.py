#!/usr/bin/env python3
"""Generate b-roll with Higgsfield (AI video or still images), for shots that free stock
libraries don't have, above all East African / Eritrean people.

    python generate.py estimate PROJECT_DIR jobs.json   price of every job, nothing is generated
    python generate.py run      PROJECT_DIR jobs.json   generate all jobs in parallel and download them

jobs.json (in the project folder or anywhere):
    [
      {"id": "office_woman", "kind": "video", "duration": 5,
       "prompt": "Eritrean businesswoman in her 30s reviewing documents in a bright modern office ..."},
      {"id": "market", "kind": "image",
       "prompt": "Busy fruit market in Asmara, Eritrea, morning light ..."}
    ]

Each job is saved as PROJECT_DIR/clips/hf_<id>.mp4 (images become a 6-second still
clip; the renderer adds a slow push-in). Use "hf_<id>" as the clip id in plan.json.
A contact sheet of all generated clips is written to PROJECT_DIR/stock/generated.jpg:
LOOK AT IT and reject anything uncanny, with wrong skin tones, garbled text, or wrong flags.

Keys (in .env): HIGGSFIELD_API_KEY_ID and HIGGSFIELD_API_KEY_SECRET (console.higgsfield.ai).
Generation is paid from the Higgsfield API balance; failed or moderated jobs are not charged.
"""
from __future__ import annotations

import json
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import UA, env_key, fail, load_brand, need_ffmpeg, utf8_console  # noqa: E402

API = "https://api.higgsfield.ai"
STYLE = ("Photorealistic documentary footage, natural light, realistic natural skin tones and hair, "
         "ordinary modern dignified life. No text, no letters, no writing, no signs, no logos, no watermark, no flags.")


def auth():
    kid, sec = env_key("HIGGSFIELD_API_KEY_ID"), env_key("HIGGSFIELD_API_KEY_SECRET")
    if not kid or not sec:
        fail("HIGGSFIELD_API_KEY_ID / HIGGSFIELD_API_KEY_SECRET are not set in the skill's .env "
             "(create them at console.higgsfield.ai -> API keys).")
    return {"Authorization": f"Key {kid}:{sec}"}


def call(method, url, body=None, idem=None, timeout=60):
    headers = {**UA, **auth(), "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if idem:
        headers["Idempotency-Key"] = idem
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode("utf-8")
            return json.loads(txt) if txt.strip() else {}
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:500]
        if e.code == 401:
            fail("Higgsfield rejected the API key (401). Check HIGGSFIELD_API_KEY_ID / _SECRET in .env.")
        if e.code == 402:
            fail("Higgsfield API balance is too low. Top up at console.higgsfield.ai (Billing).")
        raise RuntimeError(f"HTTP {e.code}: {detail}")


def models():
    cfg = load_brand().get("higgsfield", {})
    return (cfg.get("video_model", "kling-video/v3.0/std/text-to-video"),
            cfg.get("image_model", "higgsfield-ai/soul/v2/standard"))


def payload(job):
    vmodel, imodel = models()
    prompt = f"{job['prompt'].strip()} {STYLE}"
    if job.get("kind", "video") == "video":
        dur = int(min(10, max(3, job.get("duration", 5))))
        return vmodel, {"prompt": prompt, "duration": dur, "aspect_ratio": "16:9", "sound": "off"}
    return imodel, {"prompt": prompt, "aspect_ratio": "16:9", "resolution": "1080p", "batch_size": 1}


def load_jobs(path):
    jobs = json.loads(Path(path).read_text(encoding="utf-8"))
    ids = set()
    for j in jobs:
        if not j.get("id") or not j.get("prompt"):
            fail(f"every job needs an id and a prompt: {j}")
        if j["id"] in ids:
            fail(f"duplicate job id {j['id']}")
        ids.add(j["id"])
        j["id"] = "".join(c if c.isalnum() or c in "_-" else "_" for c in j["id"])
    return jobs


def estimate(jobs):
    total = 0.0
    for j in jobs:
        model, body = payload(j)
        try:
            usd = float(call("POST", f"{API}/estimate/{model}", body).get("usd", 0))
        except RuntimeError as e:
            print(f"  {j['id']}: estimate unavailable ({e})")
            continue
        total += usd
        print(f"  {j['id']:<24} {j.get('kind', 'video'):<6} ${usd:.3f}")
    print(f"Estimated total: ${total:.2f} (charged only for successful generations)")
    return total


def download(url, dest):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=300) as r:
        dest.write_bytes(r.read())


def run_job(proj, j):
    dest = proj / "clips" / f"hf_{j['id']}.mp4"
    if dest.is_file() and dest.stat().st_size > 10_000:
        return j["id"], "already generated", dest
    model, body = payload(j)
    try:
        sub = call("POST", f"{API}/{model}", body, idem=str(uuid.uuid4()))
        status_url = sub.get("status_url") or f"{API}/requests/{sub['request_id']}/status"
        delay, t0, res = 2.0, time.time(), {}
        while time.time() - t0 < 900:
            time.sleep(delay + random.uniform(0, 0.5))
            delay = min(delay * 1.5, 10.0)
            try:
                res = call("GET", status_url)
            except RuntimeError:
                continue
            if res.get("status") in ("completed", "failed", "nsfw", "canceled"):
                break
        st = res.get("status")
        if st != "completed":
            return j["id"], f"not generated ({st or 'timed out'}{': ' + str(res.get('error')) if res.get('error') else ''})", None
        if "video" in res and res["video"].get("url"):
            download(res["video"]["url"], dest)
        elif res.get("images"):
            img = dest.with_suffix(".jpg")
            download(res["images"][0]["url"], img)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(img), "-t", "6", "-r", "25",
                            "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,format=yuv420p",
                            "-c:v", "libx264", "-crf", "18", str(dest)], check=True)
        else:
            return j["id"], "completed but no output found", None
        return j["id"], "generated", dest
    except Exception as e:  # keep the other jobs going
        return j["id"], f"error: {e}", None


def sheet(paths, dest):
    from PIL import Image, ImageDraw
    tiles = []
    for p in paths:
        tmp = p.with_suffix(".thumb.jpg")
        subprocess.run(["ffmpeg", "-v", "quiet", "-y", "-ss", "1.5", "-i", str(p), "-frames:v", "1",
                        "-vf", "scale=480:270", str(tmp)])
        if tmp.is_file():
            tiles.append((p.stem, Image.open(tmp).convert("RGB")))
            tmp.unlink()
    if not tiles:
        return
    rows = (len(tiles) + 3) // 4
    s = Image.new("RGB", (1920, rows * 270), (20, 20, 20))
    d = ImageDraw.Draw(s)
    for i, (name, im) in enumerate(tiles):
        x, y = (i % 4) * 480, (i // 4) * 270
        s.paste(im, (x, y))
        d.rectangle((x, y, x + 10 + 9 * len(name), y + 22), fill=(0, 0, 0))
        d.text((x + 5, y + 5), name, fill=(255, 230, 0))
    s.save(dest, quality=85)


def main():
    utf8_console()
    if len(sys.argv) < 4 or sys.argv[1] not in ("estimate", "run"):
        fail("usage: python generate.py estimate|run PROJECT_DIR jobs.json")
    cmd, proj, jobs_path = sys.argv[1], Path(sys.argv[2]).resolve(), Path(sys.argv[3])
    if not jobs_path.is_absolute() and not jobs_path.is_file():
        jobs_path = proj / jobs_path
    if not (proj / "project.json").is_file():
        fail(f"{proj} is not a project folder (run project.py first)")
    jobs = load_jobs(jobs_path)
    if cmd == "estimate":
        estimate(jobs)
        return
    need_ffmpeg()
    (proj / "clips").mkdir(exist_ok=True)
    (proj / "stock").mkdir(exist_ok=True)
    print(f"Generating {len(jobs)} clip(s) with Higgsfield (a few minutes; they run in parallel)...", flush=True)
    done = []
    with ThreadPoolExecutor(min(4, len(jobs))) as ex:
        for cid, msg, path in ex.map(lambda j: run_job(proj, j), jobs):
            print(f"  hf_{cid}: {msg}", flush=True)
            if path:
                done.append(path)
    if done:
        sheet(done, proj / "stock" / "generated.jpg")
        print(f"Contact sheet: {proj / 'stock' / 'generated.jpg'} (check every clip before using it)")


if __name__ == "__main__":
    main()
