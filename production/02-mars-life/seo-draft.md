# SEO draft — Episode 02: Kya Mars Par Kabhi Zindagi Thi?

Status: draft for the channel owner. Metadata is supplied to the publisher by
`scripts/publish_episode.py`, which is the single source of truth for what actually gets
uploaded — this document explains the choices and records alternatives.

## Title

**Kya Mars Par Kabhi Zindagi Thi? Ek Pathar, Aur Ek Raaz Jo Mars Par Phansa Hai**

Why: the question is the search intent ("kya mars par zindagi hai" is how the audience
actually asks it), and the second half promises a story rather than a fact list. It stays
under 100 characters so nothing is truncated in search results.

Alternatives:
1. Mars Par 'Cheetah Ke Dhabbe' — Kya Yahan Jindagi Thi?
2. NASA Ne Pathar Mein Kya Dekha? Mars Ka Sabse Bada Raaz
3. Jo Sample Earth Par Nahi Aa Saka
4. Jezero Crater: Mars Ki Dafan Hui Kitaab

## Thumbnail

`thumbnail.jpg`, 1280x720. AI-generated artwork (leopard-spot mudstone in the foreground,
Perseverance in the mid-ground, delta cliffs behind) with a composited headline:
**MARS PAR ZINDAGI?** plus the qualifier strip **POTENTIAL BIOSIGNATURE**.

The qualifier is deliberate. The headline asks a question; the strip makes sure the
thumbnail cannot be read as a claim that life was found. See `quality-report.md` for the
honesty caveats that apply to the whole episode.

## Description

Written in `publish_episode.py` (`LONG_DESC`). Structure:

1. Three-sentence summary of the story, including the cancellation twist.
2. **FOOTAGE AND IMAGERY CREDITS** — NASA Image and Video Library, NASA media usage
   guidelines, and a pointer to `broll/manifest.json` where every clip's NASA ID, source
   URL and credit string is recorded. The on-screen "FOOTAGE / …" credit per shot is the
   visible attribution; this block is the durable record.
3. **DISCLOSURE** — AI-generated narration, original animations labelled on screen, the
   Mars Sample Return lander image identified as concept art of an unflown mission, and an
   explicit statement that NASA has *not* announced life on Mars.
4. **SOURCES** — seven URLs: the NASA release, the Nature paper, the Planetary Society
   explainer, NASA MAVEN, Science/AAAS on the cancellation, the NASA MSR page, Reuters on
   the buried delta, and the UCLA lake confirmation.

## Tags

`Mars`, `Perseverance rover`, `Jezero Crater`, `Cheyava Falls`, `potential biosignature`,
`Mars Sample Return`, `RIMFAX`, `life on Mars`, `space documentary`, `Hinglish`,
`RAAZVERSE`, `Mars in hindi`, `NASA Mars`

## Shorts

| Key | Title | Hook |
|---|---|---|
| short-01 | Mars Ke Pathar Par "Cheetah Ke Dhabbe" #Shorts | the spotted rock |
| short-02 | Mars Par Pehle Nadiyan Behthi Thin? #Shorts | a wetter past, then the loss |
| short-03 | Mars Ke Samples Wapas Aane Wale Nahi #Shorts | the cancellation twist |
| short-04 | Zameen Ke Neeche Chhupa Doosra Delta #Shorts | the 2026 radar result |

Each Short description repeats the imagery credit, the AI-narration disclosure, and links
the long video through the `{LONG_URL}` placeholder, which the publisher fills with the
long video's real URL once that upload has succeeded.

## Chapters (draft — re-time from `final/render-report.json` after the render)

1. Ek Pathar, Kuch Dhabbe
2. Aaj Ka Mars
3. Jab Mars Par Nadiyan Behthi Thin
4. Jezero — Mittee Ki Kitaab
5. Rover With A Drill
6. Cheyava Falls
7. Fact, Hypothesis, Speculation
8. Zameen Ke Neeche Doosra Delta
9. Jo Mission Cancel Ho Gaya
10. Raaz Abhi Dafan Hai

## Deliberate omissions

- No claim that life was found, no "confirmed" language anywhere.
- No mention of Ingenuity's flight count (single-source risk, not needed for the story).
- Lithopanspermia (Mars life seeding Earth) appears in one outlet only and is left out.
- No background music from a library: the bed and SFX are the original synthesized files
  from episode 01, so nothing here needs a separate licence.
