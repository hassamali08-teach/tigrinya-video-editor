# Aklilu Video Editor: install and user guide

This guide sets up the **Tigrinya video editor** on your computer and shows you how to
use it. You do the setup once (about 30 to 45 minutes). After that, editing a video is:
put the raw video in a folder, ask Claude to edit it, and collect the finished file.

---

## What you need

| | |
|---|---|
| A computer | Windows 10/11 or a Mac. About 10 GB free space. |
| Claude | A paid Claude plan (Pro or Max) and the **Claude desktop app**. The website and the phone app cannot do this: the editor must run on your computer. |
| ElevenLabs account | For the Tigrinya transcription. A paid plan is recommended for regular use. |
| Google AI Studio API key | For AI images (Nano Banana Pro) and short AI video clips of people who look like your audience. Billing must be on; set a monthly spending limit (see step A4). |
| Reference photos | A folder of photos of people who look like your audience. Every AI image uses them (step A5). |
| Higgsfield account (optional) | Backup for AI visuals. Uses Higgsfield's **API**, paid from a separate **API balance** in the Higgsfield Console. |
| Internet | For transcription and downloading stock footage. |

Your videos stay on your computer. Only the sound is sent to ElevenLabs for transcription, and only short text
descriptions of the shots (plus your reference photos) are sent to Google, or to Higgsfield when it is used as backup.

**ElevenLabs and Google must be connected (step A4) before you can edit a video.**

---

## Part A: One-time setup

### A1. Install the Claude desktop app

1. Go to **claude.ai/download** and download the app for your computer.
2. Install it, open it and sign in with your Claude account.
3. At the top of the app, click the **Code** tab. This is where the video editor works.

### A2. Install Python and ffmpeg

The editor uses two free programs: **Python** (runs the editor) and **ffmpeg** (cuts and
renders video).

**Windows**
1. Click Start, type **PowerShell**, and open it.
2. Paste this line and press Enter, then wait for it to finish:
   ```
   winget install Python.Python.3.12
   ```
3. Paste this line and press Enter:
   ```
   winget install Gyan.FFmpeg
   ```
4. Close PowerShell. **Restart the Claude app** so it can find the new programs.

**Mac**
1. Open **Terminal** (Applications > Utilities > Terminal).
2. If you don't have Homebrew yet, go to **brew.sh**, copy the install command shown
   there, paste it into Terminal and press Enter. Follow what it says.
3. Paste this line and press Enter:
   ```
   brew install python ffmpeg
   ```
4. Restart the Claude app.

> Tip: if any of this is confusing, you can skip it and do step A5 first: Claude will
> check what is missing and can run these installs for you (it asks your permission first).

### A3. Put the editor (the "skill") on your computer

You receive the editor in one of two ways. Follow the one that matches.

**Option 1: you received a ZIP file directly** (by email, WhatsApp, Google Drive...)
1. Save `tigrinya-video-editor.zip` and open (extract) it. You get a folder named
   exactly `tigrinya-video-editor`. Don't rename it.
2. Continue with step 4 below.

**Option 2: you received a GitHub invitation** (recommended: updates are easier)
1. If you don't have a GitHub account yet: go to **github.com**, click **Sign up**, and
   create a free account. Send your GitHub username to the developer, who will invite you.
2. Accept the invitation from the email GitHub sends you (or at github.com/notifications).
3. On the editor's GitHub page, click the green **Code** button, then **Download ZIP**.
   Open (extract) it. You get a folder called something like
   `tigrinya-video-editor-main`. **Rename it to exactly:** `tigrinya-video-editor`

**Then, for both options:**

4. Move the `tigrinya-video-editor` folder into your Claude skills folder:

   **Windows:** `C:\Users\<your name>\.claude\skills\`
   - In File Explorer, paste `%USERPROFILE%\.claude` into the address bar and press Enter.
   - If there is no `skills` folder inside, create one (right-click > New > Folder > `skills`).
   - Move `tigrinya-video-editor` into `skills`.

   **Mac:** `/Users/<your name>/.claude/skills/`
   - In Finder, press **Cmd + Shift + G**, paste `~/.claude` and press Enter.
   - If there is no `skills` folder, create one. Move `tigrinya-video-editor` into it.

   The result must be: `.claude/skills/tigrinya-video-editor/SKILL.md`

   (The `.claude` folder is hidden normally; the steps above open it directly.)

### A4. Connect ElevenLabs, Google and Higgsfield (API keys)

The editor uses your own accounts, so it needs your own keys. Keys are like passwords:
never share them, never paste them into the Claude chat. ElevenLabs and Google are required;
Higgsfield is an optional backup.

**ElevenLabs key**
1. Sign in at **elevenlabs.io**.
2. Open **Developers > API Keys** (bottom of the left menu) and click **Create API Key**.
3. Give it a name, set **Speech to Text** to **Access**, leave the rest, and click **Create Key**.
4. Copy the key (it starts with `sk_`). It is only shown once.

**Google AI Studio key** (Nano Banana Pro images and AI video)
1. Go to **aistudio.google.com** and sign in with your Google account.
2. Click **Get API key** and create a key. Copy it.
3. Turn on **billing** for the key's project (AI Studio shows a link to set up billing),
   and set a **monthly spending limit** so costs can never run away.
4. Typical cost: about $0.14 per AI image and about $0.76 per 6-second AI video clip.
   Claude always shows the estimate and waits for your OK before generating.

**Higgsfield key** (optional backup)

You use your existing Higgsfield account; the API part is managed in the **Higgsfield Console**.
1. Go to **console.higgsfield.ai** and sign in with your Higgsfield account.
2. Open the **API keys** section and create a new key. Give it a name like `video editor`.
3. Copy the key that is shown. It is shown only once, so copy it right away.
   (Older keys came as two parts, a key ID and a secret: those still work, see below.)
4. Check the **billing / balance** section of the Console. The API is pay-as-you-go: you
   add funds to an API balance and each generated clip is paid from it. Your Higgsfield
   app subscription may not include API usage, so make sure the API balance has funds.
   Failed or rejected generations are not charged. Funds expire one year after you add them.

**Put the keys in the editor**
1. Open the folder `.claude/skills/tigrinya-video-editor` (as in step A3).
2. Find the file `.env.example`. Make a copy of it and name the copy exactly `.env`
   (Windows: if it asks about changing the extension, click Yes).
3. Open `.env` with Notepad (Windows: right-click > Open with > Notepad) or TextEdit (Mac).
4. Paste each value right after its `=` sign, with no spaces:
   ```
   ELEVENLABS_API_KEY=sk_your_elevenlabs_key
   GEMINI_API_KEY=your_google_ai_studio_key
   HIGGSFIELD_API_KEY=your_higgsfield_key   (optional)
   ```
   Leave `PEXELS_API_KEY=` empty (it's an optional extra).
5. Save and close.

### A5. Create your video folder and check the setup

1. Make a folder for your videos, for example `Documents\Aklilu Videos`.
2. Inside it, make a folder called **`raw`**. Your unedited videos go in `raw`.
   Also make a folder called **`reference_photos`** next to `raw`, and put 10 to 30 photos
   in it of people who look like your audience (Eritrean, Ethiopian, East African; a mix of
   men and women and ages). Every AI image uses them so the people look like your viewers.
   Only use photos you have the right to use, and no photos of children.
3. Open the Claude app, click the **Code** tab, and start a new session with
   **Aklilu Videos** as the folder (click the folder name at the bottom of the message
   box and choose **Aklilu Videos**). This folder is your "project" in Claude Code.
4. Type:
   > Check the Tigrinya video editor setup
5. Claude runs the checks and tells you if anything is missing (Python, ffmpeg, fonts,
   the ElevenLabs key, the Google key, and the Higgsfield key if you use it). The key checks cost nothing. When Claude asks permission to run a command, click **Allow**.
   When it says **"All set"**, you are ready.

---

## Part B: Editing a video

### B1. Add the raw video

Copy the raw video file into `Aklilu Videos\raw`. Horizontal (16:9) videos work best.
The file name can be in Tigrinya.

### B2. Ask Claude to edit it

1. In the Claude app, **Code** tab, open a session in the **Aklilu Videos** folder.
2. Type, for example:
   > Edit the video raw/2 ቅድም ገንዘብ ዘለዎ ዓሚል ድለ.mp4

   You can also type `/tigrinya-video-editor` and then what you want.
3. Click **Allow** when Claude asks to run commands (you can choose to allow them for
   the whole session so it doesn't keep asking).

Claude then works through these steps, telling you as it goes:

| Step | What happens |
|---|---|
| 1. Transcribe | The sound is sent to ElevenLabs and comes back as Tigrinya text with exact timings. |
| 2. Understand | Claude reads what you say and finds your main points, examples, numbers and summary. |
| 3. Tighten | Long pauses are shortened so the video flows. |
| 4. Plan | Title card, your name bar, chapter cards, key numbers, key sentence, recap. |
| 5. Footage | Claude plans the shots. People shots (East African, Eritrean, Ethiopian) are generated with Google: mostly Nano Banana Pro images, plus up to 3 short video clips for key moments, all guided by your reference photos. **Claude first tells you how many images and clips and the estimated cost, and waits for your OK.** Higgsfield is used only as a backup. Shots of objects and places (money, food, ports, offices) come from a free stock library. Claude looks at every clip and rejects bad ones. |
| 6. Preview | Claude makes preview pictures of each part, checks them, and shows you. |
| 7. Render | The full video is made in your brand style, with quiet music and the end screen. |

**How long it takes:** a 3-minute video takes about 20 to 40 minutes in total; most of
that is the final render (about 2 to 4 minutes per minute of video). A 20-minute video
can take over an hour to render. You can leave it running.

### B3. Get the finished video

When it's done, Claude tells you where the video is. Next to `raw` you will find a
folder named after your video:

```
Aklilu Videos/
  raw/
    my video.mp4                        <- your original, never changed
  my video_edit/
    my video_v1.mp4                     <- the finished video
    my video_v1_text_to_check.txt       <- all Tigrinya text shown on screen
    my video_v1_sheet.jpg               <- quick overview of the whole video
    transcript.txt                      <- what the computer heard
    (working files: clips, plan.json, ...)
```

**Always check the on-screen Tigrinya** using `..._text_to_check.txt`. The transcription
is good but not perfect, so a word on screen can be wrong.

### B4. Ask for changes (version 2, 3, ...)

Just tell Claude what to change, in the same session or a new one. For example:

> In my video, change the title to "..."
> Remove the car clip at the start
> Use more footage between 1:00 and 1:30
> The word "..." on the chapter card should be "..."
> Make the music quieter

Claude updates the edit and renders a **new version** (`_v2.mp4`, then `_v3.mp4`). Older
versions are kept, so you can always compare. Changes don't need a new transcription,
so they cost no ElevenLabs credits.

If you start a new session for changes, name the video: *"Make a v2 of my video
'2 ቅድም ገንዘብ...' with these changes: ..."*

---

## What the editor does and doesn't do

**Does:** your brand font (Geez Able) and blue `#0172F2`, title card, name bar, chapter
cards, end screen with subscribe / aklilu.co / your handle, pause tightening, gentle zooms,
AI images and clips of East African people (Google, guided by your reference photos; Higgsfield as backup) and stock footage matched to what you say, key numbers, recap list, sound levelling, quiet
music, fixed spellings (ኣኽሊሉ, ቢዝነስ, ዩጋንዳ, ትምህርቲ).

**Doesn't (yet):** vertical / Shorts format, full word-by-word captions, your logo or
watermark (send the files and they can be added), your own archive footage (planned:
put clips in a folder and ask Claude to use them).

**Footage of people** is generated with Google's Nano Banana Pro, guided by your
reference photos, so it shows people who look like your audience. It is AI-made: Claude checks each clip and rejects anything that looks
unnatural, but please watch for anything that looks wrong and ask for a replacement.

---

## Costs

- **ElevenLabs:** transcription uses credits for each minute of video. Check your usage
  at elevenlabs.io (top-right menu > Usage). Changes and re-renders cost nothing.
- **Google (AI images and clips):** about $0.14 per image and about $0.76 per 6-second
  clip, billed to your Google AI Studio account. Claude always shows the estimated cost
  and waits for your OK before generating. Say "use fewer clips" or "only images" to spend
  less. Your monthly spending limit in Google is a second safety net.
- **Higgsfield (backup only):** paid from your Higgsfield API balance, only when used.
- **Free stock footage and the music:** free, including for commercial use.
- **Claude:** included in your Claude plan; long sessions count toward your plan's usage.

---

## Troubleshooting

| Problem | What to do |
|---|---|
| Claude doesn't seem to know the editor | Check the folder is exactly `.claude/skills/tigrinya-video-editor` with `SKILL.md` directly inside. Restart the Claude app. |
| "ffmpeg not found" or "Python not found" | Do step A2 again, then restart the Claude app. |
| "ElevenLabs rejected the key" | Make a new key with Speech to Text access (step A4) and paste it into `.env`. |
| "Google rejected the API key" | Check `GEMINI_API_KEY` in `.env` (whole key, no spaces), or create a new key in AI Studio. |
| "Google quota or spending limit reached" / "billing is not enabled" | Turn on billing or raise the monthly limit in Google AI Studio. Or ask Claude to use Higgsfield for this video. |
| "No reference photos found" | Create the `reference_photos` folder next to `raw` and add photos (step A5). |
| "Higgsfield rejected the key" | Check the key in `.env` (whole key, no spaces). If unsure, create a new key in the Console. |
| "Higgsfield API balance is too low" | Add funds to the API balance at console.higgsfield.ai, then ask Claude to continue. |
| Wrong Tigrinya word on screen | Tell Claude the correct word: *"On the chapter card, write ... instead of ..."* |
| A stock clip doesn't fit | Tell Claude: *"Replace the clip at 0:45 with something about ..."* |
| The render stopped | Ask Claude: *"Continue the render of my video"*. |
| Anything else | Describe it to Claude in the session; it can read the error and fix most problems. |

## Managing the connections yourself

See **CONNECTIONS.md** in the editor folder: which service does what, where each key
and setting lives, prices, and how to change models or limits.

## Updating the editor

When you receive an update (a new ZIP, or a new download from GitHub), replace the files in
`.claude/skills/tigrinya-video-editor` **except your `.env` file** (keep it, it has your keys).
