# Tigrinya video editor (Aklilu channel)

A Claude Code skill that turns raw Tigrinya talking-head videos into finished,
branded YouTube videos: ElevenLabs Scribe transcription, pause tightening, stock
footage (AI-generated people via Higgsfield, free stock via Mixkit), title and chapter cards, name bar, key numbers, recap,
end screen and music, rendered with ffmpeg. Revisions (v2, v3...) on request.

**Start here: [GUIDE.md](GUIDE.md)** (installation and use, step by step).

## Contents

```
SKILL.md                    instructions Claude follows
GUIDE.md                    install and user guide
config/brand.json           brand colours, fonts, names, spellings
reference/editing-rules.md  brand and editing rules (from the client's brief)
reference/plan-format.md    edit plan format used by the renderer
scripts/setup.py            one-time checks, installs packages, downloads fonts
scripts/project.py          creates the edit folder for a video
scripts/transcribe.py       ElevenLabs Scribe v2 transcription (word timings)
scripts/segments.py         readable transcript with timings
scripts/cuts.py             pause tightening
scripts/stock.py            free stock footage search/download, music
scripts/generate.py         Higgsfield AI footage (estimate, generate, contact sheet)
scripts/render.py           preview stills and full render
.env.example                API key template (copy to .env)
```

Requirements: Claude Code (Claude desktop app, Code tab), Python 3.9+, ffmpeg,
an ElevenLabs API key with Speech to Text, and a Higgsfield API key (key ID + secret).

## Fonts

Fonts are not stored in this repository; `setup.py` downloads them from their
official sources: Geez Able (by Nahom Micheal, distributed by GeezLab:
github.com/GeezLab/geezfonts), Noto Sans Ethiopic and Inter (SIL Open Font License).
