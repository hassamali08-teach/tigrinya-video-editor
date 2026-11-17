#!/usr/bin/env python3
"""Show the transcript as timed segments, so the edit can be planned.

    python segments.py PROJECT_DIR [--gap 0.6] [--words]

Prints one line per spoken segment (split at pauses of --gap seconds) with
SOURCE-video times. Words the speech model was unsure about are marked [?word].
--words also prints every word with its start time (for precise timing).
Also writes PROJECT_DIR/transcript.txt, a readable copy for a Tigrinya speaker to check.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import fail, utf8_console  # noqa: E402


def ts(t):
    return f"{int(t // 60)}:{t % 60:04.1f}"


def main():
    utf8_console()
    ap = argparse.ArgumentParser()
    ap.add_argument("project", type=Path)
    ap.add_argument("--gap", type=float, default=0.6)
    ap.add_argument("--words", action="store_true")
    args = ap.parse_args()
    tr = args.project / "transcript.json"
    if not tr.is_file():
        fail(f"{tr} not found. Run transcribe.py first.")
    d = json.loads(tr.read_text(encoding="utf-8"))
    ws = [w for w in d["words"] if w["type"] == "word"]
    if not ws:
        fail("Transcript has no words.")
    seg, cur = [], [ws[0]]
    for a, b in zip(ws, ws[1:]):
        if b["start"] - a["end"] >= args.gap:
            seg.append(cur)
            cur = []
        cur.append(b)
    seg.append(cur)
    low = sum(1 for w in ws if w.get("logprob", 0) < -1)
    head = [f"Language: {d.get('language_code')} | words: {len(ws)} | unsure words: {low} | "
            f"speech {ts(ws[0]['start'])} - {ts(ws[-1]['end'])}", ""]
    lines = []
    for s in seg:
        txt = " ".join(("[?" + w["text"] + "]") if w.get("logprob", 0) < -1 else w["text"] for w in s)
        lines.append(f"[{s[0]['start']:7.2f} - {s[-1]['end']:7.2f}]  {txt}")
    print("\n".join(head + lines))
    if args.words:
        print("\nWORD TIMES (source seconds):")
        print("  ".join(f"{w['start']:.2f}:{w['text']}" for w in ws))
    (args.project / "transcript.txt").write_text(
        "Automatic transcript - NOT checked by a Tigrinya speaker. [?word] = the software was unsure.\n"
        "Times are in the ORIGINAL video.\n\n" + "\n".join(head + [l.replace("  ", "\n", 1) + "\n" for l in lines]),
        encoding="utf-8")


if __name__ == "__main__":
    main()
