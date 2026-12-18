# Editing rules for the Aklilu channel

These come from the client's brief ("Visual Direction for the AI Video Editor",
v1, 16 Nov 2026) and from the first approved video. When something is not covered,
choose the calmer, cleaner option.

## The look

- **Feel:** clean, calm, credible: a teacher and business mentor, not an
  entertainment channel. Few effects, done well: clean cuts, gentle zooms, simple cards.
- **Never:** emoji, meme sound effects, flashing transitions, colour tints on footage,
  a second accent colour (no red, yellow, green), gradients or other shades of blue.
- **Colour:** brand blue `#0172F2` is an accent only: title card, chapter cards, name bar,
  the one highlighted word, key numbers, call to action, end screen. Everything else
  is white, near-black `#111111` and light grey `#F2F4F7`. The renderer already does this;
  do not add blue elsewhere.
- **Font:** Geez Able for all Tigrinya, Inter for English words and numbers. Handled
  by the renderer. Never fake bold or italics.
- **Same templates every video:** title card, chapter card, lower third, end screen.
  Consistency is the channel's identity.
- **Channel name** is "Aklilu". The old name "Gzena TV" must never appear.

## Tigrinya text

- Eritrean Tigrinya spelling (words begin with ኣ, not አ). Always: ኣኽሊሉ (not ኣክሊሉ),
  ቢዝነስ (not ንግዲ), ዩጋንዳ (not ኡጋንዳ), ትምህርቲ (not webinar). The renderer also
  enforces these.
- The transcript is automatic and has errors. Put on screen only short phrases you are
  confident about (title, chapter names, labels, key sentence). Prefer words that appear
  clearly in the transcript with good confidence; avoid `[?word]`s.
- Western numerals (1, 2, 3), never Ge'ez numerals.
- Every render writes `<name>_vN_text_to_check.txt`: always tell the user that all
  on-screen Tigrinya needs checking by a native speaker.

## Structure of a typical edit

1. **Pauses tightened** (cuts.py): keeps a natural rhythm, removes dead air.
2. **Title card** over the first 2 to 5 seconds, words appearing as he says them.
3. **Name bar** (lower_third) once, in the first 10 seconds while he is on camera.
4. **Chapter card** at each main change of topic (usually 2 to 5 per video).
5. **Stock footage** on about 30 to 40% of the running time, matched to what he is
   saying at that moment: card mode for longer stretches, full screen for short strong
   moments. Change clips every 2 to 4 seconds.
6. **Key numbers** (prices, amounts, percentages) as a counter.
7. **One key sentence** per section as a callout, if useful.
8. **Recap list** when he summarises his points at the end.
9. **End screen** (automatic) with subscribe, aklilu.co and his handle.
10. Stay on the speaker when nothing relevant is available: a weak image is worse
    than none. Leave the speaker on screen at least half the time.

## People and images: they should look like the audience

- At least 8 out of 10 images of people should show Eritrean, Ethiopian or other
  East African (Horn of Africa) people. Search with: Eritrean, Ethiopian, Habesha,
  East African, African, Black + the setting (office, market, family, doctor, ...).
- Order of preference: the client's own footage; East African people; other Black
  African or diaspora people; visuals with **no faces** (hands, objects, money,
  documents, screens, buildings, streets); anyone else only when the story is about them.
- **Reject:** safari animals, famine/poverty imagery, huts or "tribal" pictures,
  West African dress (kente, gele, agbada) standing in for Eritreans, the Ethiopian
  flag for Eritrean subjects, wrong maps, any image with garbled or invented Ge'ez text,
  identifiable people used to illustrate something negative (scam, crime, failure).
- Traditional dress, when relevant: white zuria and netsela; coffee ceremony with jebena.
- Show ordinary, modern, dignified life: working, studying, family, running a business.
- The audience is both Christian and Muslim: don't make every image one or the other.

## Footage practicalities

- **People:** generate them with Google (`generate.py`, Nano Banana Pro for images, image
  to video for a few key shots), which always uses his reference photos. Higgsfield is the
  backup. Name the group in every prompt (Eritrean, Ethiopian, Habesha, East African)
  plus age, clothing, action, place and light. Modern everyday clothes unless the topic is
  traditional; mix men and women, ages, Christian and Muslim settings. Never a real or
  named person, and never copy a face from the reference photos.
- Mostly images, few videos: images are about $0.14, a 6 s video about $0.60-0.80.
- AI people must look real: natural brown skin (not lightened, not grey), correct hair
  texture, normal hands. Reject and regenerate anything uncanny or with any lettering.
- **Objects and places without faces:** free stock (`stock.py`, Mixkit; Pexels if a key
  is set). Look at every contact sheet before choosing; ignore results with the wrong people.
- Mixkit and Pexels footage is free for commercial use without credit. Google and
  Higgsfield cost money per generation: always estimate first and get the user's OK.
- Default music: Mixkit track 623 (approved by the client), quiet under the voice.
