#!/usr/bin/env python3
"""Generate b-roll with AI: Google (default) or Higgsfield (backup).

    python generate.py estimate PROJECT_DIR jobs.json [--provider google|higgsfield]
        price of every job; nothing is generated, nothing is charged
    python generate.py run PROJECT_DIR jobs.json [--provider google|higgsfield] [--allow-more-videos]
        generate all jobs and download them into PROJECT_DIR/clips

jobs.json:
    [
      {"id": "office_woman", "kind": "image",
       "prompt": "Eritrean businesswoman in her 30s reviewing documents in a bright modern office"},
      {"id": "market_walk", "kind": "video", "duration": 6,
       "prompt": "Eritrean man walking through a busy fruit market in Asmara, slow tracking shot"}
    ]

GOOGLE (default, provider settings in config/brand.json -> "visuals"):
  - "image" jobs: Nano Banana Pro creates a 16:9 still, using the client's REFERENCE PHOTOS
    on every request so people look like his audience. Saved as clips/g_<id>.png and a
    6-second clip clips/g_<id>.mp4 (the renderer adds a slow push-in).
  - "video" jobs: Nano Banana Pro first makes the starting frame (with the reference photos),
    then the video model animates it (image to video). Saved as clips/g_<id>.mp4.
    Video costs much more, so only a few per edit are allowed
    (visuals.max_video_clips_per_video; --allow-more-videos only with the user's OK).
  Key: GEMINI_API_KEY in .env (Google AI Studio). Reference photos: see find_reference_dir().

HIGGSFIELD (backup): same jobs.json; "image" -> Soul, "video" -> Kling text to video.
  Saved as clips/hf_<id>.mp4. Key: HIGGSFIELD_API_KEY in .env.

Always look at PROJECT_DIR/stock/generated.jpg afterwards and reject anything uncanny.
"""
from __future__ import annotations

import base64
import io
import json
import os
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
from common import UA, env_key, fail, higgsfield_credentials, load_brand, need_ffmpeg, utf8_console  # noqa: E402

STYLE = ("Photorealistic documentary photograph, natural light, realistic natural brown skin tones, real hair "
         "texture, natural hands, ordinary modern dignified life. No text, no letters, no writing, no signs, "
         "no logos, no watermark, no flags.")
REF_NOTE = ("The attached photos are REFERENCES ONLY for the look of the audience: Eritrean, Ethiopian and East "
            "African people with brown skin. Create NEW people with a similar ethnicity, skin tone, facial features "
            "and hair. Do NOT copy the face or identity of any person in the reference photos.")
IMG_EXT = {".jpg", ".jpeg", ".png", ".webp"}


def cfg():
    v = load_brand().get("visuals", {})
    return {
        "default_provider": v.get("default_provider", "google"),
        "image_model": v.get("google_image_model", "gemini-3-pro-image"),
        "video_model": v.get("google_video_model", "gemini-omni-1.2-flash"),
        "video_resolution": v.get("video_resolution", "1080p"),
        "video_seconds": int(v.get("video_default_seconds", 6)),
        "max_videos": int(v.get("max_video_clips_per_video", 3)),
        "refs_per_request": min(5, int(v.get("reference_photos_per_request", 5))),
        "ref_dir": v.get("reference_photos_folder", ""),
        "price_image": float(v.get("price_usd", {}).get("image", 0.134)),
        "price_ref": float(v.get("price_usd", {}).get("reference_photo", 0.0011)),
        "price_video_s": float(v.get("price_usd", {}).get("video_per_second", {}).get(v.get("video_resolution", "1080p"), 0.104)),
        "hf_video": load_brand().get("higgsfield", {}).get("video_model", "kling-video/v3.0/std/text-to-video"),
        "hf_image": load_brand().get("higgsfield", {}).get("image_model", "higgsfield-ai/soul/v2/standard"),
    }


# ---------------------------------------------------------------- shared
def http_json(method, url, headers, body=None, timeout=120):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    h = {**UA, **headers, "Accept": "application/json"}
    if data is not None:
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            txt = r.read().decode("utf-8")
            return json.loads(txt) if txt.strip() else {}
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:600]}")


def download(url, dest, headers=None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=300) as r:
        dest.write_bytes(r.read())


def still_to_clip(img, dest):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", str(img), "-t", "6", "-r", "25",
                    "-vf", "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,format=yuv420p",
                    "-c:v", "libx264", "-crf", "18", str(dest)], check=True)


def load_jobs(path):
    jobs = json.loads(Path(path).read_text(encoding="utf-8"))
    seen = set()
    for j in jobs:
        if not j.get("id") or not j.get("prompt"):
            fail(f"every job needs an id and a prompt: {j}")
        j["id"] = "".join(c if c.isalnum() or c in "_-" else "_" for c in j["id"])
        if j["id"] in seen:
            fail(f"duplicate job id {j['id']}")
        seen.add(j["id"])
        j["kind"] = j.get("kind", "image")
        if j["kind"] not in ("image", "video"):
            fail(f"job {j['id']}: kind must be 'image' or 'video'")
    return jobs


# ---------------------------------------------------------------- google
GAPI = "https://generativelanguage.googleapis.com/v1beta"


def gkey():
    k = env_key("GEMINI_API_KEY")
    if not k:
        fail("GEMINI_API_KEY is not set in the skill's .env (create it in Google AI Studio -> Get API key).")
    return {"x-goog-api-key": k}


def find_reference_dir(proj):
    """Reference photos folder: GEMINI_REFERENCE_PHOTOS env / brand.json visuals.reference_photos_folder,
    else a folder named 'reference_photos' in the workspace (next to 'raw') or its parent."""
    c = cfg()
    cands = [os.environ.get("REFERENCE_PHOTOS_DIR", ""), c["ref_dir"]]
    meta = json.loads((proj / "project.json").read_text(encoding="utf-8"))
    src = Path(meta["source"])
    for base in (proj.parent, src.parent, src.parent.parent):
        cands.append(str(base / "reference_photos"))
    for cnd in cands:
        if cnd and Path(cnd).expanduser().is_dir():
            files = sorted(p for p in Path(cnd).expanduser().iterdir() if p.suffix.lower() in IMG_EXT)
            if files:
                return Path(cnd).expanduser(), files
    return None, []


def prepared_refs(files, job_id, n):
    """Pick n reference photos (a different mix per job for variety), shrink to <=1024 px JPEG."""
    from PIL import Image
    rnd = random.Random(job_id)
    pick = files if len(files) <= n else rnd.sample(files, n)
    out = []
    for p in pick:
        im = Image.open(p).convert("RGB")
        im.thumbnail((1024, 1024))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        out.append({"type": "image", "mime_type": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()})
    return out


def interaction_output(res, kind):
    """Find the base64 output (image/video) in an Interactions API response; poll if still running."""
    for _ in range(120):
        for step in res.get("steps", []) or []:
            if step.get("type") == "model_output":
                for c in step.get("content", []) or []:
                    if c.get("type") == kind and (c.get("data") or c.get("uri")):
                        return c
        status = res.get("status")
        if status in ("failed", "cancelled", "canceled") or res.get("error"):
            raise RuntimeError(f"generation {status or 'failed'}: {str(res.get('error') or '')[:300]}")
        if not res.get("id") or status == "completed":
            raise RuntimeError(f"no {kind} in the response (status {status}); the request may have been blocked by safety filters")
        time.sleep(10)
        res = http_json("GET", f"{GAPI}/interactions/{res['id']}", gkey())
    raise RuntimeError("timed out waiting for Google")


def save_output(c, dest):
    if c.get("data"):
        dest.write_bytes(base64.b64decode(c["data"]))
    else:
        uri = c["uri"] if c["uri"].startswith("http") else f"{GAPI}/{c['uri']}:download?alt=media"
        download(uri, dest, gkey())


def google_image(proj, j, refs, dest_png):
    c = cfg()
    prompt = f"{j['prompt'].strip()}. {STYLE}" + (f" {REF_NOTE}" if refs else "")
    body = {"model": c["image_model"], "input": [{"type": "text", "text": prompt}] + refs,
            "response_format": {"type": "image", "aspect_ratio": "16:9", "image_size": "2K"}}
    out = interaction_output(http_json("POST", f"{GAPI}/interactions", gkey(), body, timeout=300), "image")
    save_output(out, dest_png)


def google_video(proj, j, frame_png):
    c = cfg()
    dur = int(min(10, max(3, j.get("duration", c["video_seconds"]))))
    prompt = (f"Use the attached image as the first frame and animate it naturally: {j['prompt'].strip()}. "
              "Realistic, subtle natural movement, steady cinematic camera. Keep the people's faces, skin tone "
              "and appearance exactly as in the first frame. No dialogue, no text on screen.")
    body = {"model": c["video_model"],
            "input": [{"type": "image", "mime_type": "image/png", "data": base64.b64encode(frame_png.read_bytes()).decode()},
                      {"type": "text", "text": prompt}],
            "generation_config": {"video_config": {"task": "image_to_video"}},
            "response_format": {"type": "video", "duration": f"{dur}s", "aspect_ratio": "16:9",
                                "resolution": c["video_resolution"]}}
    out = interaction_output(http_json("POST", f"{GAPI}/interactions", gkey(), body, timeout=900), "video")
    dest = proj / "clips" / f"g_{j['id']}.mp4"
    save_output(out, dest)
    return dest


def google_job(proj, j, ref_files):
    dest = proj / "clips" / f"g_{j['id']}.mp4"
    if dest.is_file() and dest.stat().st_size > 10_000:
        return j["id"], "already generated", dest
    try:
        refs = prepared_refs(ref_files, j["id"], cfg()["refs_per_request"])
        png = proj / "clips" / f"g_{j['id']}.png"
        if not png.is_file():
            google_image(proj, j, refs, png)
        if j["kind"] == "image":
            still_to_clip(png, dest)
            return j["id"], "image generated (Nano Banana)", dest
        google_video(proj, j, png)
        return j["id"], "video generated (first frame from Nano Banana)", dest
    except Exception as e:
        msg = str(e)
        if "API_KEY_INVALID" in msg or "API key not valid" in msg:
            msg = "Google rejected the API key: check GEMINI_API_KEY in .env"
        elif "RESOURCE_EXHAUSTED" in msg or "HTTP 429" in msg:
            msg = "Google quota or spending limit reached (check billing / spend cap in Google AI Studio)"
        elif "billing" in msg.lower() and "HTTP 4" in msg:
            msg = "Google says billing is not enabled for this API key's project (turn on billing in AI Studio)"
        return j["id"], f"error: {msg}", None


def google_price(j, n_refs):
    c = cfg()
    p = c["price_image"] + n_refs * c["price_ref"]
    if j["kind"] == "video":
        p += int(min(10, max(3, j.get("duration", c["video_seconds"])))) * c["price_video_s"]
    return p


# ---------------------------------------------------------------- higgsfield (backup)
HAPI = "https://api.higgsfield.ai"


def hauth():
    cred = higgsfield_credentials()
    if not cred:
        fail("The Higgsfield key is not set in the skill's .env: paste it after HIGGSFIELD_API_KEY=.")
    return {"Authorization": f"Key {cred}"}


def hpayload(j):
    c = cfg()
    prompt = f"{j['prompt'].strip()} {STYLE}"
    if j["kind"] == "video":
        return c["hf_video"], {"prompt": prompt, "duration": int(min(10, max(3, j.get("duration", 5)))),
                               "aspect_ratio": "16:9", "sound": "off"}
    return c["hf_image"], {"prompt": prompt, "aspect_ratio": "16:9", "resolution": "1080p", "batch_size": 1}


def higgsfield_job(proj, j):
    dest = proj / "clips" / f"hf_{j['id']}.mp4"
    if dest.is_file() and dest.stat().st_size > 10_000:
        return j["id"], "already generated", dest
    model, body = hpayload(j)
    try:
        h = {**hauth(), "Idempotency-Key": str(uuid.uuid4())}
        sub = http_json("POST", f"{HAPI}/{model}", h, body)
        status_url = sub.get("status_url") or f"{HAPI}/requests/{sub['request_id']}/status"
        delay, t0, res = 2.0, time.time(), {}
        while time.time() - t0 < 900:
            time.sleep(delay + random.uniform(0, 0.5))
            delay = min(delay * 1.5, 10.0)
            try:
                res = http_json("GET", status_url, hauth())
            except RuntimeError:
                continue
            if res.get("status") in ("completed", "failed", "nsfw", "canceled"):
                break
        if res.get("status") != "completed":
            return j["id"], f"not generated ({res.get('status') or 'timed out'})", None
        if res.get("video", {}).get("url"):
            download(res["video"]["url"], dest)
        elif res.get("images"):
            img = dest.with_suffix(".jpg")
            download(res["images"][0]["url"], img)
            still_to_clip(img, dest)
        else:
            return j["id"], "completed but no output found", None
        return j["id"], "generated (Higgsfield)", dest
    except Exception as e:
        return j["id"], f"error: {e}", None


def higgsfield_estimate(jobs):
    total = 0.0
    for j in jobs:
        model, body = hpayload(j)
        try:
            usd = float(http_json("POST", f"{HAPI}/estimate/{model}", hauth(), body).get("usd", 0))
        except RuntimeError as e:
            if "HTTP 401" in str(e):
                fail("Higgsfield rejected the API key. Check HIGGSFIELD_API_KEY in .env.")
            print(f"  {j['id']}: estimate unavailable ({e})")
            continue
        total += usd
        print(f"  {j['id']:<24} {j['kind']:<6} ${usd:.3f}")
    return total


# ---------------------------------------------------------------- sheet + main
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
    s = Image.new("RGB", (1920, ((len(tiles) + 3) // 4) * 270), (20, 20, 20))
    d = ImageDraw.Draw(s)
    for i, (name, im) in enumerate(tiles):
        x, y = (i % 4) * 480, (i // 4) * 270
        s.paste(im, (x, y))
        d.rectangle((x, y, x + 10 + 9 * len(name), y + 22), fill=(0, 0, 0))
        d.text((x + 5, y + 5), name, fill=(255, 230, 0))
    s.save(dest, quality=85)


def count_videos(proj):
    log = proj / "stock" / "generated_videos.json"
    return set(json.loads(log.read_text())) if log.is_file() else set()


def main():
    utf8_console()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = sys.argv[1:]
    provider = cfg()["default_provider"]
    if "--provider" in flags:
        provider = flags[flags.index("--provider") + 1]
        args = [a for a in args if a != provider]
    if len(args) < 3 or args[0] not in ("estimate", "run") or provider not in ("google", "higgsfield"):
        fail("usage: python generate.py estimate|run PROJECT_DIR jobs.json [--provider google|higgsfield] [--allow-more-videos]")
    cmd, proj, jobs_path = args[0], Path(args[1]).resolve(), Path(args[2])
    if not jobs_path.is_absolute() and not jobs_path.is_file():
        jobs_path = proj / jobs_path
    if not (proj / "project.json").is_file():
        fail(f"{proj} is not a project folder (run project.py first)")
    jobs = load_jobs(jobs_path)
    c = cfg()
    (proj / "clips").mkdir(exist_ok=True)
    (proj / "stock").mkdir(exist_ok=True)

    ref_dir, ref_files = (None, [])
    if provider == "google":
        ref_dir, ref_files = find_reference_dir(proj)
        if not ref_files:
            fail("No reference photos found. Put the audience reference photos in a folder called "
                 "'reference_photos' next to the 'raw' folder (or set visuals.reference_photos_folder "
                 "in config/brand.json). Every Google image request uses them.")
        done_v = count_videos(proj)
        new_v = [j["id"] for j in jobs if j["kind"] == "video" and j["id"] not in done_v]
        if len(done_v) + len(new_v) > c["max_videos"] and "--allow-more-videos" not in flags:
            fail(f"{len(done_v) + len(new_v)} video clips requested for this edit, but the limit is {c['max_videos']} "
                 "(videos cost much more than images). Turn some into 'image' jobs, or rerun with "
                 "--allow-more-videos only after the user agrees to the extra cost.")

    if cmd == "estimate":
        print(f"Provider: {provider}" + (f" | reference photos: {len(ref_files)} in {ref_dir}" if ref_dir else ""))
        if provider == "google":
            n = min(len(ref_files), c["refs_per_request"])
            total = 0.0
            for j in jobs:
                p = google_price(j, n)
                total += p
                extra = f" ({int(min(10, max(3, j.get('duration', c['video_seconds']))))}s {c['video_resolution']})" if j["kind"] == "video" else ""
                print(f"  {j['id']:<24} {j['kind']:<6}{extra:<14} ~${p:.2f}")
            print(f"Estimated total: ~${total:.2f} (Google list prices in config/brand.json; check the AI Studio "
                  "usage page for actual spend)")
        else:
            print(f"Estimated total: ${higgsfield_estimate(jobs):.2f} (charged only for successful generations)")
        return

    need_ffmpeg()
    print(f"Generating {len(jobs)} item(s) with {provider} "
          f"({'images take ~20-60 s, videos a few minutes' if provider == 'google' else 'a few minutes'})...", flush=True)
    run = (lambda j: google_job(proj, j, ref_files)) if provider == "google" else (lambda j: higgsfield_job(proj, j))
    done = []
    with ThreadPoolExecutor(min(4, len(jobs))) as ex:
        for jid, msg, path in ex.map(run, jobs):
            prefix = "g_" if provider == "google" else "hf_"
            print(f"  {prefix}{jid}: {msg}", flush=True)
            if path:
                done.append(path)
                if provider == "google" and any(j["id"] == jid and j["kind"] == "video" for j in jobs):
                    v = count_videos(proj) | {jid}
                    (proj / "stock" / "generated_videos.json").write_text(json.dumps(sorted(v)))
    if done:
        sheet(done, proj / "stock" / "generated.jpg")
        print(f"Contact sheet: {proj / 'stock' / 'generated.jpg'} (check every clip before using it)")


if __name__ == "__main__":
    main()
