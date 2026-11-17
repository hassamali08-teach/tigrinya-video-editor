#!/usr/bin/env python3
"""Work out where to tighten pauses, using transcript word gaps refined by the audio.

    python cuts.py PROJECT_DIR [--min-gap 0.5] [--pad 0.14]

Reads PROJECT_DIR/project.json (for the source video) and PROJECT_DIR/transcript.json.
Writes PROJECT_DIR/cuts.json: frame ranges of the source video to KEEP.
Pauses shorter than --min-gap are left alone; longer ones are shortened so that
--pad seconds of silence remain on each side. Cuts are only made where the audio
is actually quiet, never inside a word.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import fail, need_ffmpeg, probe_video, utf8_console  # noqa: E402


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("project", type=Path)
    ap.add_argument("--min-gap", type=float, default=0.50, help="only pauses at least this long are tightened (s)")
    ap.add_argument("--pad", type=float, default=0.14, help="silence kept on each side of a cut (s)")
    args = ap.parse_args()
    import numpy as np

    proj = args.project.resolve()
    meta = json.loads((proj / "project.json").read_text(encoding="utf-8"))
    src = Path(meta["source"])
    tr = proj / "transcript.json"
    if not tr.is_file():
        fail(f"{tr} not found. Run transcribe.py first.")
    need_ffmpeg()
    info = probe_video(src)
    fps = info["fps"]
    SR = 16000
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(SR),
                          "-af", "highpass=f=100", "-f", "f32le", "-"], capture_output=True).stdout
    a = np.frombuffer(pcm, np.float32)
    if a.size == 0:
        fail("Could not read audio from the source video.")
    dur = len(a) / SR
    rms = np.sqrt(np.convolve(a ** 2, np.ones(400) / 400, "same")[::160] + 1e-12)   # 10 ms frames
    db = 20 * np.log10(rms)
    floor = float(np.percentile(db, 20))       # room noise sits near the 20th percentile
    thr = floor + 4.5
    words = [w for w in json.loads(tr.read_text(encoding="utf-8"))["words"] if w["type"] == "word"]
    if not words:
        fail("Transcript has no words.")

    def quiet_span(lo, hi):
        i0, i1 = max(0, int((lo - 0.15) * 100)), min(len(db), int((hi + 0.15) * 100))
        best, s = (0, 0), None
        for i in range(i0, i1 + 1):
            q = i < i1 and db[i] < thr
            if q and s is None:
                s = i
            if not q and s is not None:
                if i - s > best[1] - best[0]:
                    best = (s, i)
                s = None
        return best[0] / 100, best[1] / 100

    cuts = []
    qs, qe = quiet_span(0, words[0]["start"])
    if qe - args.pad > 0.05:
        cuts.append((0.0, max(0.0, qe - args.pad)))
    for x, y in zip(words, words[1:]):
        if y["start"] - x["end"] >= args.min_gap - 0.15:
            qs, qe = quiet_span(x["end"], y["start"])
            if qe - qs >= args.min_gap:
                cuts.append((qs + args.pad, qe - args.pad))
    loud = np.where(db > thr)[0]
    last = loud[-1] / 100 if loud.size else dur
    if dur - (last + 0.5) > 0.1:
        cuts.append((last + 0.5, dur))

    nframes = int(dur * fps)
    keep, pos = [], 0
    for cs, ce in cuts:
        fs, fe = int(round(cs * fps)), int(round(ce * fps))
        if fe - fs < 3:
            continue
        if fs > pos:
            keep.append([pos, fs])
        pos = max(pos, fe)
    if pos < nframes:
        keep.append([pos, nframes])
    kept = sum(e - s for s, e in keep)
    (proj / "cuts.json").write_text(json.dumps({"fps": [fps.numerator, fps.denominator], "keep_frames": keep}), encoding="utf-8")
    print(f"Pauses tightened: {len(keep) - 1} | {dur:.1f}s -> {kept / fps:.1f}s (removed {dur - kept / fps:.1f}s)")
    print(f"Saved {proj / 'cuts.json'}")


if __name__ == "__main__":
    main()
