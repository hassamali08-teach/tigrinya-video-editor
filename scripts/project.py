#!/usr/bin/env python3
"""Create (or find) the edit folder for a raw video.

    python project.py "path/to/raw video.mp4"

Creates "<video name>_edit" in the folder ABOVE the video's folder when the video
sits in a folder called "raw" (so raw/ stays clean), otherwise next to the video.
Writes project.json and prints the project folder path. Safe to run again.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import fail, probe_video, utf8_console  # noqa: E402


def main():
    utf8_console()
    if len(sys.argv) < 2:
        fail('usage: python project.py "path/to/video.mp4"')
    video = Path(sys.argv[1]).expanduser().resolve()
    if not video.is_file():
        fail(f"Video not found: {video}")
    base = video.parent.parent if video.parent.name.lower() == "raw" else video.parent
    proj = base / f"{video.stem.strip()}_edit"
    for sub in ("clips", "music", "stock", "stills"):
        (proj / sub).mkdir(parents=True, exist_ok=True)
    pj = proj / "project.json"
    info = probe_video(video)
    meta = json.loads(pj.read_text(encoding="utf-8")) if pj.is_file() else {"created": dt.datetime.now().isoformat(timespec="seconds")}
    meta.update({"source": str(video), "width": info["width"], "height": info["height"],
                 "fps": [info["fps"].numerator, info["fps"].denominator], "duration": round(info["duration"], 3)})
    pj.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    orient = "horizontal 16:9" if info["width"] >= info["height"] else "VERTICAL (not supported yet: renders as 16:9)"
    print(f"Project folder: {proj}")
    print(f"Video: {info['width']}x{info['height']} {float(info['fps']):.3f} fps, {info['duration'] / 60:.1f} min, {orient}")


if __name__ == "__main__":
    main()
