# Asset rights and provenance — Short 03 (Voyager 1, one light-day)

Every asset in this Short, where it came from, and what licence or permission it rests on.
"Verified" means the claim was checked against the cited page or API in this session.

## Moving footage and still imagery

| Asset | Source | Licence basis | Status |
|---|---|---|---|
| All clips/stills in `broll/` | NASA Image and Video Library (`images-api.nasa.gov`, files from `images-assets.nasa.gov`) | NASA media usage guidelines: NASA content is generally not subject to copyright in the United States; credit is requested. Recorded per clip in `broll/manifest.json` with `nasa_id`, `source_url`, `page_url` and the credit string. | Verified as to source and credit (queries checked against the live API on 2026-12-06) |
| On-screen credit | Rendered by `scripts/render_short.py` | - | A "FOOTAGE / <credit>" line is burned into every shot, top-right, for exactly that shot's duration; artist concepts are additionally labelled "ARTIST CONCEPT" |
| Audio from the NASA videos | not used | - | The ISS message and the JPL team B-roll are used silently; the only audio is the narration, the sound bed and the effects |

Queries and the items they are expected to resolve to are listed in `research.md`
("Footage plan"). `broll/manifest.json` is committed and is the authority for what actually
resolved; `broll/preview/*.jpg` are committed QC frames of each normalised clip. A slot that
does not resolve renders as a labelled ORIGINAL GRAPHIC plate instead of an unverified substitute.

## Original work made for this Short

| Asset | Made by | Notes |
|---|---|---|
| Narration script (`script.md`) | written for this episode | every claim mapped to a source in `research.md`; fact / hypothesis / speculation labelled |
| Narration voice (`voice/short-01.mp3`) | AI speech synthesis of that script | disclosed in the description |
| Four motion-graphic sequences (`lightday`, `silence`, `fivemonths`, `roundtrip`) | drawn frame by frame by `scripts/render_short.py` (Pillow), no stock imagery | labelled "ORIGINAL ANIMATION - schematic, not to scale" on screen; the 24 h figure is NASA's, the drawings are diagrams |
| Kinetic number callouts | ASS events rendered by the same renderer | the numbers are the narrated, sourced numbers |
| Sound bed and effects (`mystery-bed.mp3`, `whoosh.mp3`, `soft-impact.mp3`, `riser.wav`) | synthesised for episode 01 by `production/01-m87-black-hole/audio/create_sound.py` | reused; no third-party audio |
| Thumbnail artwork (`thumbnail-art.png`) | AI image generation, 2026-12-06 | thumbnail only; disclosed in the description |
| Thumbnail text (`thumbnail.jpg`) | composited with a real font by `scripts/make_thumbnail.py` | "VOYAGER 1 / CHUP HAI" + status strip "SILENT SINCE 14 NOV 2026" |

## What is not claimed

- The probe is not "dead" or "lost": NASA reports a carrier signal (18 Nov 2026).
- No cause for the November 2026 fault is asserted beyond NASA's own working explanation.
- The October 2026 thruster event is mentioned in research only; NASA has not linked it to the
  November fault, and the Short does not.
- The animations are diagrams: distances, sizes and timings on screen are schematic except the
  stated 24 h / 48 h / 25.9 billion km / five-month figures, which are NASA's.
