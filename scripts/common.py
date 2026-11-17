"""Shared helpers for the Tigrinya video editor scripts (standard library only)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
FONTS_DIR = SKILL_DIR / "fonts"
BRAND_FILE = SKILL_DIR / "config" / "brand.json"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36"}


def utf8_console() -> None:
    """Ge'ez text must print safely on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass


def fail(msg: str, code: int = 1) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def load_dotenv(path: Path = SKILL_DIR / ".env") -> None:
    """Minimal .env reader: KEY=VALUE lines, # comments, optional quotes.
    Values already set in the environment win."""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[len("export "):]
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and not os.environ.get(key):
            os.environ[key] = value


def env_key(name: str) -> str:
    load_dotenv()
    return os.environ.get(name, "").strip()


def higgsfield_credentials() -> str:
    """Return Higgsfield credentials as "KEY_ID:KEY_SECRET", or "" if not set.
    Accepts the single combined key the Higgsfield Console now shows (HIGGSFIELD_API_KEY,
    or pasted into either line), or the older separate HIGGSFIELD_API_KEY_ID / _SECRET."""
    combined = env_key("HIGGSFIELD_API_KEY")
    kid, sec = env_key("HIGGSFIELD_API_KEY_ID"), env_key("HIGGSFIELD_API_KEY_SECRET")
    for v in (combined, kid, sec):
        if ":" in v:
            return v
    if kid and sec:
        return f"{kid}:{sec}"
    return ""


def need_ffmpeg() -> None:
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            fail(f"{tool} not found on PATH. Run scripts/setup.py for install instructions.")


def probe_video(path: Path) -> dict:
    """Return fps (Fraction), width, height, duration (s) of the first video stream."""
    need_ffmpeg()
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=r_frame_rate,avg_frame_rate,width,height:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        fail(f"ffprobe could not read {path}:\n{out.stderr.strip()}")
    j = json.loads(out.stdout)
    if not j.get("streams"):
        fail(f"No video stream in {path}")
    st = j["streams"][0]
    rate = st.get("r_frame_rate") or st.get("avg_frame_rate") or "25/1"
    fps = Fraction(rate)
    if fps <= 0 or fps > 120:
        fps = Fraction(st.get("avg_frame_rate", "25/1"))
    return {"fps": fps, "width": int(st["width"]), "height": int(st["height"]),
            "duration": float(j.get("format", {}).get("duration", 0) or 0)}


def load_brand() -> dict:
    return json.loads(BRAND_FILE.read_text(encoding="utf-8"))


def hex_rgb(h: str) -> tuple:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
