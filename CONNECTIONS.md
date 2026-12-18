# How the editor is connected (and how to manage it yourself)

This page explains which outside services the editor uses, where each setting lives,
and how to change things without a developer. Everything below is inside the skill
folder: `C:\Users\<you>\.claude\skills\tigrinya-video-editor\`.

The easiest way to change any of it: open Claude (Code tab, Video Agent folder) and
ask in plain words, for example *"In the video editor settings, set the maximum number
of video clips to 2"*. Claude edits the right file for you. The details below are so
you know what exists.

---

## 1. The services

| Service | What it does | Key in `.env` | Where you manage it |
|---|---|---|---|
| **ElevenLabs** | Turns your Tigrinya speech into text with exact timings | `ELEVENLABS_API_KEY` | elevenlabs.io > Developers > API Keys; usage under your profile > Usage |
| **Google AI Studio** (default for AI visuals) | **Nano Banana Pro** makes images of people; the **video model** turns a Nano Banana image into a short clip | `GEMINI_API_KEY` | aistudio.google.com > API keys; billing, spend limit and usage in AI Studio / your Google Cloud billing account |
| **Higgsfield** (backup for AI visuals) | Images and clips if Google fails or you ask for it | `HIGGSFIELD_API_KEY` | console.higgsfield.ai > API keys; API balance under billing |
| Mixkit (and optional Pexels) | Free stock footage of objects and places, and the music | none (`PEXELS_API_KEY` optional) | nothing to manage |

**Where keys are stored:** only in the file `.env` in the skill folder, on your computer.
They are never in the code and never on GitHub. To change a key: create a new key on the
service's website, open `.env` with Notepad, replace the old value after the `=`, save.
Then delete the old key on the website. Run *"Check the Tigrinya video editor setup"* to
confirm (the check costs nothing).

---

## 2. Image and video generation settings

File: `config/brand.json`, section `"visuals"`.

| Setting | Now | What it means |
|---|---|---|
| `default_provider` | `"google"` | Which service makes AI visuals: `"google"` or `"higgsfield"` |
| `google_image_model` | `"gemini-3-pro-image"` | Nano Banana Pro |
| `google_video_model` | `"gemini-omni-1.2-flash"` | The image-to-video model (see note below) |
| `video_resolution` | `"1080p"` | `"720p"` costs about 30% less per second |
| `video_default_seconds` | `6` | Length of a generated clip (3 to 10) |
| `max_video_clips_per_video` | `3` | Most video clips per edit. Claude must ask you before going over it |
| `reference_photos_folder` | `""` (automatic) | Leave empty to use the `reference_photos` folder next to `raw`, or put a full folder path |
| `reference_photos_per_request` | `5` | How many of your reference photos go with each image request (max 5) |
| `price_usd` | Google's list prices | Used only for the cost estimate Claude shows you |

**Note on Veo 3.1:** Google shut down Veo 3.1 for AI Studio API keys on 22 October 2026.
The editor uses its replacement for AI Studio keys, **Gemini Omni Flash**, in exactly the
way you asked for Veo: a Nano Banana image is the starting frame and the model animates
it. If Google releases a newer model, change `google_video_model` (and the price) and
run the setup check: it warns if a model name isn't available to your key.

**Typical cost per edited video** (Google list prices, December 2026):
- Nano Banana Pro image: about **$0.14** each
- 6-second clip at 1080p (starting image + video): about **$0.76**
- Example: 10 images + 2 clips is about **$2.90**

Claude always shows the estimate first and waits for your OK. Your Google monthly
spending limit is a second safety net.

---

## 3. Reference photos

Folder: `reference_photos`, next to the `raw` folder (for example
`C:\Video Agent\reference_photos`).

- Put JPG or PNG photos of people who look like your audience: Eritrean, Ethiopian, East
  African, brown skin; a mix of men and women, ages and settings. 10 to 30 photos is plenty.
- Every Google image request sends 5 of them (a different mix each time) and tells the
  model to create **new** people with a similar look, not to copy anyone's face.
- Only use photos you have the right to use, and avoid photos of children.
- To change the look of future images, just add or remove photos in the folder.

---

## 4. Your brand style

File: `config/brand.json`.

| Setting | What it controls |
|---|---|
| `colors.brand` | The blue accent, `#0172F2` |
| `colors.light_grey` | Background of the title card, slides and end screen |
| `colors.white`, `colors.ink` | White and near-black text and cards |
| `fonts` | Geez Able (Tigrinya), Noto Sans Ethiopic (fallback), Inter (English and numbers) |
| `end_screen.cta` | The subscribe button text |
| `spelling_overrides` | Words that are always corrected, e.g. ኣክሊሉ -> ኣኽሊሉ |
| `music.gain_db` | Music volume (more negative = quieter) |

The editing rules Claude follows (pacing, footage, people rules) are in
`reference/editing-rules.md`. You can ask Claude to change them in plain words.

---

## 5. Updates

When you or your developer change a setting, also tell your developer, so the change is
kept in the GitHub copy and isn't lost the next time the editor is updated. Your `.env`
file (keys) and the `fonts` folder are never replaced by an update.
