# plan.json format

`plan.json` lives in the project folder and describes the whole edit. `render.py`
reads it. **All times are seconds in the ORIGINAL raw video** (the times printed by
`segments.py`), never in the edited output: the renderer maps them across the cut pauses.

```json
{
  "music": {"file": "music/623.mp3", "gain_db": -13},
  "end_screen": {"cta": "ሰብስክራይብ ግበሩ"},
  "events": [ ... ]
}
```

- `music` is optional. `file` is relative to the project folder (get it with `stock.py music`).
- `end_screen` is optional; the default text comes from `config/brand.json`. A 5-second
  end screen is always appended.

## Event types

There are two kinds. **Full-screen events** replace the speaker shot and must not
overlap each other: `title`, `chapter`, `flow`, `list`, `broll`. **Overlays** sit on
top of the speaker shot: `lower_third`, `callout`, `counter`.

Tigrinya words are given as separate strings (or space-separated text); lines only ever
break between words. `hl` lists word indexes shown in the brand blue (use for the one
phrase that matters, never everything).

### title (opening title card, light grey, speaker in a box on the right)
```json
{"type": "title", "start": 0.2, "end": 3.3, "badge": "2", "hl": [0, 1, 2],
 "items": [{"t": 1.02, "text": "ገንዘብ"}, {"t": 1.44, "text": "ዘለዎ"}, {"t": 1.86, "text": "ዓሚል"},
           {"t": 2.2, "text": "መጀመርያ"}, {"t": 2.78, "text": "ድለ"}]}
```
`badge` = episode/lesson number (optional). Each word appears at its `t` (time the
speaker says it). Keep it to the first 2 to 5 seconds.

### chapter (white card, big blue number, at each change of topic)
```json
{"type": "chapter", "start": 15.45, "end": 17.6, "number": 1, "total": 2,
 "words": ["ገንዘብ", "ዘለዎ", "ዓሚል", "ምረጽ"]}
```
`total` = number of chapters in the video (draws the progress dots). 2 to 3 seconds is enough.
The speaker keeps talking underneath; place it where he starts the new point.

### flow (2 to 4 boxes joined by arrows, optional strike-through)
```json
{"type": "flow", "start": 10.15, "end": 15.3, "cross_at": 14.6,
 "items": [{"t": 10.26, "text": "ቢዝነስ"}, {"t": 12.28, "text": "ዓሚል"}, {"t": 13.76, "text": "ገንዘብ"}]}
```
Use for an order of steps. `cross_at` (optional) strikes the whole flow through, for
"not this way".

### list (numbered recap with a title, items appear one by one)
```json
{"type": "list", "start": 185.6, "end": 999, "title": ["ገንዘብ", "ዘለዎ", "ዓሚል"], "hl": [0, 1, 2],
 "items": [{"t": 185.9, "text": "ገንዘብ ዘለዎም ሰባት ምረጽ"}, {"t": 187.5, "text": "ጸገሞም ኣለሊ"},
           {"t": 195.95, "text": "ፍታሕ ኣምጽእ"}]}
```
`end` may be past the end of the video (999) to hold to the end. Max 4 items.

### broll (stock footage, full screen or in a card beside the speaker)
```json
{"type": "broll", "mode": "card", "start": 23.3, "end": 33.9,
 "clips": [{"t": 23.3, "id": "px_123456", "ss": 2},
           {"t": 30.6, "id": "mk_23525", "ss": 1, "label": "ሓብታማት"}]}
```
- `mode`: `"full"` (whole screen, for strong visual moments, 2 to 6 s) or `"card"`
  (clip in a rounded card, speaker stays visible on the right, for longer stretches).
- Each clip plays from its `t` until the next clip's `t` (or the event end).
  `ss` = where to start inside the stock clip (seconds). Make sure the clip is long
  enough: `ss` + time on screen must be less than the clip length printed by `stock.py get`.
- `label` (optional): short Tigrinya word in a white box. Use sparingly.
- Change clip every 2 to 4 seconds; hold no single clip longer than about 5 seconds.

### lower_third (name bar, once near the start)
```json
{"type": "lower_third", "start": 4.2, "end": 8.9}
```
Defaults to the presenter's name and website from `brand.json`. For a guest:
`"name": "<Tigrinya name>", "sub": "<role or site>"`.

### callout (caption-style key sentence: white text on a dark box, one word in blue)
```json
{"type": "callout", "start": 120.8, "end": 123.6, "hl": [0, 1],
 "lines": [["መጀመርያ", "ገንዘብ", "ዘለዎ"], ["ዓሚል", "ምረጽ።"]]}
```
Max 2 lines, 5 to 7 words per line, on screen at least 1 second. `hl` = [line, word].
Keep punctuation (። ፣ ፤ ፧) attached to the word before it.

### counter (key number counting up on a blue box)
```json
{"type": "counter", "start": 67.4, "end": 72.3, "t": 67.5, "value": 500000, "prefix": "$"}
```
Use Western numerals. `suffix` is also allowed (e.g. "%").
