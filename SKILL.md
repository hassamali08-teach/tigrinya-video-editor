---
name: tigrinya-video-editor
description: Edit Aklilu's Tigrinya (Ge'ez script) talking-head videos into finished YouTube videos in the Aklilu brand style. Use when the user asks to edit, cut, polish or make a version of a raw video, to change an existing edit (v2, v3...), or to check/set up the video editor. Transcribes with ElevenLabs, tightens pauses, adds AI footage of East African people (Google Nano Banana Pro images and image-to-video, Higgsfield as backup) and stock footage, title/chapter cards, name bar, key numbers and end screen, renders with ffmpeg.
---

# Tigrinya video editor (Aklilu channel)

You turn a raw talking-head video into a finished, branded video, then make revisions
on request. Work through the steps in order. Keep the user informed in short, plain
messages: he is a content creator, not a programmer.

**Paths.** `SKILL` below means the folder containing this SKILL.md (normally
`~/.claude/skills/tigrinya-video-editor`). Run scripts with `python` on Windows and
`python3` on macOS, always quoting paths (file names are often in Tigrinya with spaces).

**Read first:** `SKILL/reference/editing-rules.md` (brand and editing rules, mandatory)
and `SKILL/reference/plan-format.md` (how to write the edit).

## 0. Setup (first time, or when something fails)

```
python "SKILL/scripts/setup.py"
```
It checks Python, ffmpeg, Python packages (installs Pillow/numpy itself), downloads the
fonts and tests the API keys. If it reports problems, explain the fix in plain words and
offer to run the install command for him (e.g. `winget install Gyan.FFmpeg` on Windows,
`brew install ffmpeg` on macOS). Never ask him to paste API keys into the chat: they go
in `SKILL/.env` (copy of `.env.example`). Offer to open that file for him.

## 1. Start the project

Find the video he means (he usually keeps raw videos in a `raw` folder in the current
folder; list it if unsure). Then:
```
python "SKILL/scripts/project.py" "<video path>"
```
This prints the project folder (`<video name>_edit`, next to the `raw` folder). All
work goes in there. Horizontal 16:9 video is supported; tell him if the video is vertical.

## 2. Transcribe (costs ElevenLabs credits, about 1 minute per 3 minutes of video)

```
python "SKILL/scripts/transcribe.py" "<video path>" --out "<project>/transcript.json"
```
Skip if `transcript.json` already exists. Then:
```
python "SKILL/scripts/segments.py" "<project>" --words
python "SKILL/scripts/cuts.py" "<project>"
```
Read the segments carefully and understand what he says: the topic, the main points,
where each point starts, examples he gives, numbers, and his closing summary. The
transcript has errors; work from meaning, and note unsure words (`[?word]`).

## 3. Plan the edit

Write `<project>/plan.json` following `plan-format.md` and `editing-rules.md`:
title card, name bar, chapter cards at topic changes, stock footage for 30 to 40% of
the time on concrete things he mentions, counters for key numbers, a callout for a key
sentence, a recap list for his summary. Use SOURCE times from `segments.py --words`.
Short on-screen Tigrinya only, spelled the Eritrean way.

## 4. Footage: Google AI for people, free stock for objects, and music

**People shots are generated with Google** (default provider, settings in
`config/brand.json` -> `visuals`):
- **Images: Nano Banana Pro.** Use for most visuals. About $0.14 each.
- **Video: image to video** (`google_video_model`, currently Gemini Omni Flash, because
  Google retired Veo 3.1 from AI Studio keys). Nano Banana Pro makes the starting frame,
  then the video model animates it. About $0.60-0.80 per 6-second clip, so **use video
  only for a few key shots** (max `max_video_clips_per_video`, default 3 per edit).
- **Every Google request uses his reference photos** (folder `reference_photos` next to
  `raw`, or the folder set in brand.json). They guide the look (Eritrean, Ethiopian, East
  African, brown skin); the prompt tells the model to create new people, not copy them.
  If the folder is missing, ask him for it; don't generate people without it.

Write `<project>/jobs.json` (format at the top of `scripts/generate.py`): one job per
shot, `"kind": "image"` (default) or `"kind": "video"`. Prompts must be specific and
photorealistic: who ("Eritrean man in his 40s"), doing what, where (Asmara café, Kampala
market, European office, diaspora home), light and camera. Never a real, named person.
Don't ask for text in the image: titles and labels are added by the renderer in his
font and colours.

Generation costs money, so first:
```
python "SKILL/scripts/generate.py" estimate "<project>" jobs.json
```
Tell him the number of images and videos and the estimated total, and **wait for his
OK** (once per video is enough; for revisions ask again if new items are needed). Then:
```
python "SKILL/scripts/generate.py" run "<project>" jobs.json
```
**Look at `<project>/stock/generated.jpg`.** Reject and regenerate (new id, better prompt)
anything uncanny: wrong hands or faces, lightened or grey skin, garbled text, wrong flags,
or a face that copies someone in the reference photos. Clip ids are `g_<id>`.

**Backup: Higgsfield.** If Google fails (key, quota, spending limit, model unavailable)
or he asks for it, add `--provider higgsfield` to the same two commands (no reference
photos; clip ids `hf_<id>`). Tell him which provider was used.

**Objects, places and things without faces** (money, documents, food, buildings,
ports, screens) come from the free stock library, no cost:
```
python "SKILL/scripts/stock.py" search "<project>" "money counting hands" "shipping containers port"
```
**Open and look at every contact sheet** it writes in `<project>/stock/`. Pick clips that
fit; ignore any with the wrong people. Then download them and the music:
```
python "SKILL/scripts/stock.py" get "<project>" mk_123 mk_456
python "SKILL/scripts/stock.py" music "<project>"
```
Check each clip's printed length against its `ss` and time on screen (generated stills
are 6 s, Google videos 3-10 s as requested, Higgsfield videos about 5 s).

## 5. Preview, then render

```
python "SKILL/scripts/render.py" "<project>" --check
python "SKILL/scripts/render.py" "<project>" --stills <one time inside each event> end
```
Look at `<project>/stills/sheet_*.jpg`. Fix anything wrong (text clipped or overlapping
the face, wrong clip, too much blue, badly cropped footage) and re-run the stills.
Briefly show him the plan (a short list of what appears when) and the preview sheet.

Then the full render. It takes roughly 2 to 4 minutes per minute of video, so **run it
in the background** and tell him how long to expect:
```
python "SKILL/scripts/render.py" "<project>"
```
It writes `<name>_v1.mp4` (next number each time), a frame sheet, a loudness line and
`<name>_v1_text_to_check.txt`. Look at the frame sheet before reporting.

## 6. Hand over

Tell him where the video is (offer to open the folder), its length, what was added,
and remind him that the on-screen Tigrinya must be checked (point to the text file).
Say plainly what you could not do (for example: no suitable footage for a moment).

## 7. Changes (v2, v3 ...)

When he asks for changes ("remove the car clip", "change the title to ...", "more
footage at the start", "music quieter"), edit `plan.json` (and download new clips if
needed), preview the changed moments with `--stills`, then render again: the new file
gets the next version number and earlier versions are kept. Text corrections he gives
must be used exactly as written. If he corrects the transcript itself, keep his
spelling for all future text in that video.

## Rules

- Never print, log or commit API keys. Never send his video or transcript anywhere
  except ElevenLabs (transcription). Only text prompts (plus his reference photos, for Google)
  go to the image/video services.
- Never generate AI images or video without his OK on the estimated cost.
- Don't re-transcribe unless asked (it costs credits). Reuse downloaded clips.
- Don't delete his raw videos or earlier versions.
- If a step fails, read the error, fix the cause, and say in one line what happened.
