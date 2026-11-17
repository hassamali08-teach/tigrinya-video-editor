#!/usr/bin/env python3
"""Transcribe a Tigrinya video with ElevenLabs Scribe and save word-level timestamps.

Usage:
    python transcribe.py VIDEO [--force] [--out PATH] [--model scribe_v2]
                               [--no-diarize] [--num-speakers N] [--keep-audio]

Steps:
    1. ffmpeg extracts mono 16 kHz FLAC audio from the video (small upload,
       timestamps unchanged).
    2. The audio is POSTed to ElevenLabs /v1/speech-to-text with
       language_code=tir and timestamps_granularity=word.
    3. The raw JSON response is saved as <video>.transcript.json next to the video.

The API key is read from ELEVENLABS_API_KEY, taken from the environment or from
the .env file in the skill folder (one level above this script). It is never
printed or written anywhere.

Standard library only: no pip installs required.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

API_URL = "https://api.elevenlabs.io/v1/speech-to-text"
DEFAULT_MODEL = "scribe_v2"
LANGUAGE_CODE = "tir"  # ISO 639-3 for Tigrinya
SKILL_DIR = Path(__file__).resolve().parent.parent
REQUEST_TIMEOUT_S = 1800  # long videos can take a while to transcribe
MAX_RETRIES = 3


def fail(msg: str, code: int = 1) -> None:
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def load_dotenv(path: Path) -> None:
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


def get_api_key() -> str:
    load_dotenv(SKILL_DIR / ".env")
    key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not key:
        fail(
            "ELEVENLABS_API_KEY is not set.\n"
            f"  Copy {SKILL_DIR / '.env.example'} to {SKILL_DIR / '.env'}\n"
            "  and paste your ElevenLabs API key after 'ELEVENLABS_API_KEY='."
        )
    return key


def extract_audio(video: Path, out_audio: Path) -> None:
    if shutil.which("ffmpeg") is None:
        fail("ffmpeg not found on PATH. Install ffmpeg and try again.")
    cmd = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(video),
        "-vn",            # drop video
        "-ac", "1",       # mono
        "-ar", "16000",   # 16 kHz, standard for speech recognition
        "-c:a", "flac",   # lossless and compact
        str(out_audio),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        fail(f"ffmpeg failed to extract audio:\n{result.stderr.strip()}")
    if not out_audio.is_file() or out_audio.stat().st_size == 0:
        fail("ffmpeg produced no audio. Does the video have an audio track?")


def build_multipart(fields: dict[str, str], file_field: str, file_path: Path) -> tuple[bytes, str]:
    boundary = f"----tigrinya-{uuid.uuid4().hex}"
    parts: list[bytes] = []
    for name, value in fields.items():
        parts.append(
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n'
            f"{value}\r\n".encode("utf-8")
        )
    parts.append(
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'
        "Content-Type: audio/flac\r\n\r\n".encode("utf-8")
    )
    parts.append(file_path.read_bytes())
    parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def transcribe(audio: Path, api_key: str, model: str, diarize: bool, num_speakers: int | None) -> dict:
    fields = {
        "model_id": model,
        "language_code": LANGUAGE_CODE,
        "timestamps_granularity": "word",
        "tag_audio_events": "true",   # keep (laughter), (music) etc. for editing decisions
        "diarize": "true" if diarize else "false",
    }
    if num_speakers:
        fields["num_speakers"] = str(num_speakers)

    body, content_type = build_multipart(fields, "file", audio)
    headers = {"xi-api-key": api_key, "Content-Type": content_type, "Accept": "application/json"}

    for attempt in range(1, MAX_RETRIES + 1):
        req = urllib.request.Request(API_URL, data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:2000]
            if e.code in (401, 403):
                fail(f"ElevenLabs rejected the API key (HTTP {e.code}). Check ELEVENLABS_API_KEY in .env.\n{detail}")
            if e.code in (429, 500, 502, 503, 504) and attempt < MAX_RETRIES:
                wait = 5 * attempt
                print(f"HTTP {e.code} from ElevenLabs, retrying in {wait}s ({attempt}/{MAX_RETRIES})...", file=sys.stderr)
                time.sleep(wait)
                continue
            fail(f"ElevenLabs returned HTTP {e.code}:\n{detail}")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt < MAX_RETRIES:
                wait = 5 * attempt
                print(f"Network error ({e}), retrying in {wait}s ({attempt}/{MAX_RETRIES})...", file=sys.stderr)
                time.sleep(wait)
                continue
            fail(f"Could not reach ElevenLabs: {e}")
    fail("Transcription failed after retries.")
    return {}  # unreachable


def main() -> None:
    # Ge'ez text must print safely on Windows consoles.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except AttributeError:
            pass

    p = argparse.ArgumentParser(description="Transcribe a Tigrinya video with ElevenLabs Scribe (word timestamps).")
    p.add_argument("video", type=Path, help="Path to the video (or audio) file")
    p.add_argument("--out", type=Path, help="Output JSON path (default: <video>.transcript.json next to the video)")
    p.add_argument("--force", action="store_true", help="Overwrite an existing transcript (costs another API call)")
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"ElevenLabs model id (default: {DEFAULT_MODEL})")
    p.add_argument("--no-diarize", action="store_true", help="Disable speaker labels")
    p.add_argument("--num-speakers", type=int, help="Max number of speakers (1-32), helps diarization")
    p.add_argument("--keep-audio", action="store_true", help="Keep the extracted .flac next to the video")
    args = p.parse_args()

    video = args.video.expanduser().resolve()
    if not video.is_file():
        fail(f"File not found: {video}")
    out = (args.out or video.with_name(f"{video.stem}.transcript.json")).expanduser().resolve()
    if out.exists() and not args.force:
        fail(f"Transcript already exists: {out}\n  Use --force to transcribe again (costs another API call).")
    if args.num_speakers is not None and not 1 <= args.num_speakers <= 32:
        fail("--num-speakers must be between 1 and 32.")

    api_key = get_api_key()

    with tempfile.TemporaryDirectory(prefix="tigrinya-") as tmp:
        audio = Path(tmp) / f"{video.stem}.flac"
        print(f"Extracting audio from {video.name} ...")
        extract_audio(video, audio)
        size_mb = audio.stat().st_size / 1_048_576
        print(f"Uploading {size_mb:.1f} MB to ElevenLabs ({args.model}, language={LANGUAGE_CODE}) ...")
        t0 = time.time()
        result = transcribe(audio, api_key, args.model, not args.no_diarize, args.num_speakers)
        print(f"Transcribed in {time.time() - t0:.0f}s.")
        if args.keep_audio:
            kept = video.with_name(audio.name)
            shutil.copy2(audio, kept)
            print(f"Kept audio: {kept}")

    out.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out.with_suffix(out.suffix + ".part")
    tmp_out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_out.replace(out)

    words = [w for w in result.get("words", []) if w.get("type") == "word"]
    detected = result.get("language_code")
    print(f"Saved: {out}")
    print(f"Words: {len(words)} | detected language: {detected} "
          f"(p={result.get('language_probability', 0):.2f})")
    if detected and detected not in ("tir", "ti"):
        print(f"WARNING: detected language is '{detected}', not Tigrinya. Check the transcript.", file=sys.stderr)
    if not words:
        print("WARNING: transcript contains no words.", file=sys.stderr)


if __name__ == "__main__":
    main()
