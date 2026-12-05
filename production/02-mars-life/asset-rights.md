# Asset rights and provenance — Episode 02 (Mars)

Every asset in this episode, where it came from, and what licence or permission it rests
on. "Verified" means the claim was checked against the cited page in this session;
"unverified" means it could not be checked and the channel owner accepted publication with
that caveat stated.

## Moving footage and still imagery

| Asset | Source | Licence basis | Status |
|---|---|---|---|
| All clips/stills in `broll/` | NASA Image and Video Library (`images-api.nasa.gov`, files from `images-assets.nasa.gov`) | NASA media usage guidelines: NASA content is generally not subject to copyright in the United States; credit is requested. Recorded per clip in `broll/manifest.json` with `nasa_id`, `source_url`, `page_url` and the credit string. | Verified as to source and credit; see caveat below |
| On-screen credit | Rendered by `render_long.py` / `render_shorts.py` | — | A "FOOTAGE / <credit>" line is burned into every shot, top-right, for exactly that shot's duration |

**Caveat.** NASA's guideline covers NASA-produced material; the library also hosts items
credited to outside partners. The fetcher records whatever `center` and
`secondary_creator` the API returns, and that string is what appears on screen, so the
credit always matches the item actually used. Two resolved items carry non-NASA partner
credits (`…/MSSS`, `…/ASU`, `…/University of Arizona`, `FFI`); those credits are shown
verbatim. This is attribution diligence, not a legal opinion — if any partner asserts
rights, the affected shot must be replaced.

`broll/manifest.json` is committed; the normalised clips themselves are gitignored and are
re-downloaded by `scripts/fetch_broll.py`, so the manifest is the reproducible record of
exactly which NASA item each slot resolved to.

`broll/preview/*.jpg` are committed QC frames extracted from each normalised clip so the
footage can be reviewed without re-downloading.

## Original work made for this episode

| Asset | How it was made | Rights |
|---|---|---|
| `motion/*.mp4` — five motion-graphic explainers (magnetic-field, delta-deposition, leopard-spots, radar-section, cold-scale) | Drawn from scratch with numpy + Pillow in `create_explainers.py`, piped to ffmpeg. Labelled "ORIGINAL ANIMATION" on screen. | Original to this project |
| `audio/` bed and SFX (`mystery-bed.mp3`, `whoosh.mp3`, `soft-impact.mp3`, `riser.wav`) | Reused from episode 01, where they were synthesized from scratch by `create_sound.py` | Original to this project |
| `voice/*.mp3` narration | AI speech generation from the original script in `script.md` | Service commercial-use terms **unverified**; disclosed in every video description |
| `thumbnail-art.png` | AI image generation, then composited with the headline in `make_thumbnail.py` | Service commercial-use terms **unverified**; disclosed in the quality report |

## Explicitly labelled on screen

- **ORIGINAL ANIMATION** — on all five explainers, plus "CONCEPT" wording in the
  description for the Mars Sample Return lander imagery (NASA art of a mission that was
  never flown).
- **FOOTAGE / <credit>** — per shot, from the manifest.
- **ORIGINAL GRAPHIC PLATE** — only appears if a slot failed to resolve; the plate names
  the missing slot so the gap is visible rather than hidden.

## What is *not* used

- No third-party stock footage, no copyrighted music, no film or television clips.
- No image presented as an observation when it is a reconstruction, a concept, or an
  animation. The radar cross-section and the redox-front close-up are both labelled as
  animations and the narration says so.
- The Cheyava Falls result is never described as confirmed life. The word "potential"
  appears in the thumbnail, the description, the on-screen cards and the narration.

## Publication

Published at the owner's explicit direction to channel RAAZVERSE (@raazverse010) by
`scripts/publish_episode.py` from `.github/workflows/publish-episode.yml`, gated on a
manual `confirm=PUBLISH` dispatch input and on `AUTO_PUBLISH` being unset. Video IDs are
recorded in `publish-results/` after each run.
