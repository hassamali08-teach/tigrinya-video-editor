#!/usr/bin/env python3
"""One-time setup check for the Tigrinya video editor skill.

    python setup.py            check everything, install what can be installed
    python setup.py --quiet    only print problems

Checks: Python version, ffmpeg/ffprobe, Python packages (Pillow, numpy),
fonts (downloaded from their official sources), and the API keys in .env.
"""
from __future__ import annotations

import importlib
import json
import platform
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from common import FONTS_DIR, SKILL_DIR, UA, env_key, higgsfield_credentials, utf8_console  # noqa: E402

FONTS = {
    # file name: (url, licence url, note)
    "GeezAble.ttf": ("https://raw.githubusercontent.com/GeezLab/geezfonts/main/GeezAble/GeezAble.ttf",
                     "https://raw.githubusercontent.com/GeezLab/geezfonts/main/GeezAble/LICENSE",
                     "Geez Able by Nahom Micheal, distributed by GeezLab"),
    "NotoSansEthiopic.ttf": ("https://github.com/google/fonts/raw/main/ofl/notosansethiopic/NotoSansEthiopic%5Bwdth%2Cwght%5D.ttf",
                             "https://github.com/google/fonts/raw/main/ofl/notosansethiopic/OFL.txt",
                             "Noto Sans Ethiopic (fallback), SIL Open Font License"),
    "Inter.ttf": ("https://github.com/google/fonts/raw/main/ofl/inter/Inter%5Bopsz%2Cwght%5D.ttf",
                  "https://github.com/google/fonts/raw/main/ofl/inter/OFL.txt",
                  "Inter, SIL Open Font License"),
}

problems: list[str] = []
QUIET = "--quiet" in sys.argv


def ok(msg):
    if not QUIET:
        print(f"  [OK]   {msg}")


def bad(msg, fix):
    problems.append(msg)
    print(f"  [FIX]  {msg}\n         -> {fix}")


def download(url, dest):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        data = r.read()
    dest.write_bytes(data)
    return len(data)


def check_python():
    v = sys.version_info
    if v < (3, 9):
        bad(f"Python {v.major}.{v.minor} is too old (need 3.9+)", "Install Python 3.12 from python.org")
    else:
        ok(f"Python {v.major}.{v.minor}.{v.micro}")


def check_ffmpeg():
    missing = [t for t in ("ffmpeg", "ffprobe") if shutil.which(t) is None]
    if not missing:
        ver = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.split("\n")[0]
        ok(ver[:60])
        return
    if platform.system() == "Windows":
        fix = "Run in PowerShell:  winget install Gyan.FFmpeg   then close and reopen Claude"
    elif platform.system() == "Darwin":
        fix = "Run in Terminal:  brew install ffmpeg   (install Homebrew first from brew.sh if needed)"
    else:
        fix = "Install ffmpeg with your package manager, e.g. sudo apt install ffmpeg"
    bad(f"{' and '.join(missing)} not found", fix)


def check_packages():
    need = {"PIL": "pillow", "numpy": "numpy"}
    missing = []
    for mod, pkg in need.items():
        try:
            importlib.import_module(mod)
        except ImportError:
            missing.append(pkg)
    if missing:
        print(f"  ...    installing Python packages: {', '.join(missing)}")
        r = subprocess.run([sys.executable, "-m", "pip", "install", "--user", "--quiet", *missing],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            bad(f"could not install {', '.join(missing)}", f"Run: {sys.executable} -m pip install --user {' '.join(missing)}\n{r.stderr[-400:]}")
            return
    import PIL
    import numpy
    ok(f"Pillow {PIL.__version__}, numpy {numpy.__version__}")


def check_fonts():
    FONTS_DIR.mkdir(exist_ok=True)
    for name, (url, lic, note) in FONTS.items():
        dest = FONTS_DIR / name
        if dest.is_file() and dest.stat().st_size > 10_000:
            ok(f"font {name}")
            continue
        try:
            size = download(url, dest)
            try:
                download(lic, FONTS_DIR / (name.rsplit(".", 1)[0] + "_LICENSE.txt"))
            except Exception:
                pass
            ok(f"font {name} downloaded ({size // 1024} KB) - {note}")
        except Exception as e:
            bad(f"could not download font {name}: {e}", f"Download it manually from {url} into {FONTS_DIR}")
    try:
        from PIL import ImageFont
        f = ImageFont.truetype(str(FONTS_DIR / "GeezAble.ttf"), 40)
        ok(f"Tigrinya font loads: {' '.join(f.getname())}")
    except Exception as e:
        bad(f"Geez Able font does not load: {e}", "Delete the fonts folder and run setup again")


def check_keys():
    import json
    el = env_key("ELEVENLABS_API_KEY")
    if not (SKILL_DIR / ".env").is_file():
        bad(".env file missing", f"Copy {SKILL_DIR / '.env.example'} to {SKILL_DIR / '.env'} and paste your keys")
    if not el:
        bad("ELEVENLABS_API_KEY is empty", "Paste your ElevenLabs key into .env (needs Speech to Text access)")
    else:
        # zero-cost auth check: request without a file -> 400 means the key was accepted
        req = urllib.request.Request("https://api.elevenlabs.io/v1/speech-to-text", data=b"model_id=scribe_v2",
                                     headers={"xi-api-key": el, "Content-Type": "application/x-www-form-urlencoded"}, method="POST")
        try:
            urllib.request.urlopen(req, timeout=30)
            ok("ElevenLabs key accepted")
        except urllib.error.HTTPError as e:
            if e.code in (400, 422):
                ok("ElevenLabs key accepted (no credits used)")
            elif e.code in (401, 403):
                bad("ElevenLabs rejected the key", "Check the key in .env and that it has Speech to Text access")
            else:
                bad(f"ElevenLabs check returned HTTP {e.code}", "Try again later")
        except Exception as e:
            bad(f"cannot reach ElevenLabs: {e}", "Check the internet connection")
    gk = env_key("GEMINI_API_KEY")
    if not gk:
        bad("GEMINI_API_KEY is empty (Google AI visuals: Nano Banana Pro + video)",
            "Create a key in Google AI Studio (aistudio.google.com -> Get API key), turn on billing, "
            "and paste it after GEMINI_API_KEY= in .env")
    else:
        # free check: listing models needs a valid key but generates nothing
        req = urllib.request.Request("https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000",
                                     headers={"x-goog-api-key": gk, **UA})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                names = {m.get("name", "").split("/")[-1] for m in json.loads(r.read()).get("models", [])}
            v = json.loads((SKILL_DIR / "config" / "brand.json").read_text(encoding="utf-8")).get("visuals", {})
            missing = [m for m in (v.get("google_image_model"), v.get("google_video_model")) if m and names and m not in names]
            ok("Google AI Studio key accepted (nothing generated)")
            if missing:
                print(f"  [WARN] Google does not list these models for this key: {', '.join(missing)}.\n"
                      "         -> They may be renamed or retired; check ai.google.dev and update config/brand.json 'visuals'.")
        except urllib.error.HTTPError as e:
            if e.code in (400, 401, 403):
                bad("Google rejected the GEMINI_API_KEY", "Check the key in .env (whole key, no spaces) or create a new one in AI Studio")
            else:
                bad(f"Google key check returned HTTP {e.code}", "Try again later")
        except Exception as e:
            bad(f"cannot reach Google: {e}", "Check the internet connection")
    cred = higgsfield_credentials()
    if not cred:
        print("  [INFO] No Higgsfield key: fine, Higgsfield is only the backup for AI visuals.")
    else:
        # free check: usage analytics needs valid credentials but generates nothing
        req = urllib.request.Request("https://api.higgsfield.ai/models/usage",
                                     headers={"Authorization": f"Key {cred}", **UA})
        try:
            urllib.request.urlopen(req, timeout=30)
            ok("Higgsfield key accepted (nothing generated)")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                bad("Higgsfield rejected the key", "Check HIGGSFIELD_API_KEY in .env (paste the whole key, no spaces)")
            else:
                ok(f"Higgsfield key accepted (usage check answered HTTP {e.code})")
        except Exception as e:
            bad(f"cannot reach Higgsfield: {e}", "Check the internet connection")
    px = env_key("PEXELS_API_KEY")
    if px:
        req = urllib.request.Request("https://api.pexels.com/videos/search?query=office&per_page=1",
                                     headers={"Authorization": px, **UA})
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                json.loads(r.read())
            ok("Pexels key accepted")
        except urllib.error.HTTPError as e:
            bad(f"Pexels rejected the key (HTTP {e.code})", "Check PEXELS_API_KEY in .env")
        except Exception as e:
            bad(f"cannot reach Pexels: {e}", "Check the internet connection")


if __name__ == "__main__":
    utf8_console()
    print(f"Tigrinya video editor setup check ({platform.system()}, skill at {SKILL_DIR})")
    check_python()
    check_ffmpeg()
    check_packages()
    check_fonts()
    check_keys()
    if problems:
        print(f"\n{len(problems)} thing(s) to fix before editing. Fix them and run setup again.")
        sys.exit(1)
    print("\nAll set. The skill is ready to edit videos.")
