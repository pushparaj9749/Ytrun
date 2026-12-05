# Quality report — Episode 02: Kya Mars Par Kabhi Zindagi Thi?

Compiled 2026-12-04 (UTC). This report states what was actually checked and what was not.
Nothing here asserts a result that was not produced.

## Deliverables

| Item | File | Spec |
|---|---|---|
| Long documentary | `final/mars-life-FINAL-1080p.mp4` | 1920x1080, 24 fps, H.264, 525.06 s (8:45), ~103 MB, AAC 192 kbps stereo 48 kHz |
| Short 01 | `final/short-01-FINAL-1080x1920.mp4` | 1080x1920, 24 fps, 58.5 s |
| Short 02 | `final/short-02-FINAL-1080x1920.mp4` | 1080x1920, 24 fps, 54.5 s |
| Short 03 | `final/short-03-FINAL-1080x1920.mp4` | 1080x1920, 24 fps, 58.9 s |
| Short 04 | `final/short-04-FINAL-1080x1920.mp4` | 1080x1920, 24 fps, 42.2 s |
| Thumbnail | `thumbnail.jpg` | 1280x720, AI-generated artwork + composited headline |
| Captions | `captions/long-ESTIMATED.ass`, `captions/short-0N-ESTIMATED.ass` | Noto Sans Devanagari, burned in |

The long render is delivered as a GitHub Actions artifact rather than committed: real
NASA footage pushes it past GitHub's 100 MB per-file limit. `.github/workflows/
publish-episode.yml` downloads it by render-run id before uploading to YouTube.

Scene durations (measured from the rendered narration, then padded by 0.55 s each):
37.80, 39.90, 55.06, 54.38, 54.57, 62.02, 64.65, 42.74, 64.80, 49.14.

## Footage: real, licensed, credited

- All 22 B-roll slots resolved from the NASA Image and Video Library (`broll/manifest.json`
  records each slot's NASA ID, source URL, details-page URL, credit string, duration and
  pixel dimensions). **Zero slots fell back to a placeholder plate.**
- Per-clip provenance was reviewed visually: preview frames were pulled from the normalised
  clips and inspected on a contact sheet. Three rounds of query corrections were needed
  because NASA video search also returns briefings, presenter footage, laboratory footage
  and data plots; seven slots were repointed and three more after a second review. The
  final set is Mars imagery and hardware only — no people, no clean-room shots, no charts.
- Every shot carries a burned-in `FOOTAGE / <credit>` line, top-right, for exactly that
  shot's duration, switched as shots change. The credit string comes from the NASA API
  metadata for the item actually used.
- Five motion-graphic explainers are original work, drawn from scratch with numpy and
  Pillow, and are labelled `ORIGINAL ANIMATION` on screen. The Mars Sample Return lander
  image is NASA concept art of an unflown mission and is described as such in the video
  description.

## Fact discipline

The episode's spine is the distinction NASA itself draws. On screen and in narration:

- **Fact** — the minerals, the organic carbon, the absence of heating evidence; all measured
  by the rover's own instruments.
- **Hypothesis** — that the reaction fronts could be microbial in origin; the leading
  interpretation, not a result.
- **Speculation, explicitly rejected** — "life was found on Mars". NASA has not said this.

`research.md` carries 21 claims, each labelled `established`, `hypothesis` or `speculation`
with source IDs, plus four claims marked as rejected. The word "potential" appears in the
thumbnail, the title card, the narration and every description.

## What was verified

| Check | Result |
|---|---|
| Full decode of every deliverable (`-xerror` to null) | Pass, all five |
| Frame inspection of the final long render | 5 QC frames pulled from the delivered file and viewed: real NASA footage, correct per-shot credit, lower-third, captions above the brand bar, progress bar |
| Frame inspection of all four Shorts | 3 QC frames each, pulled from the delivered files and viewed |
| Caption collision with the lower-third | Found on the first render, fixed (MarginV 86 → 196 landscape, 400 → 450 vertical), re-rendered and re-checked |
| Caption font | Verified as Noto Sans Devanagari by rendering a controlled test frame |
| Audio loudness | Two-pass `loudnorm` to −14 LUFS / −1.5 dBTP. The same filter chain measured **−14.1 LUFS, true peak −1.1 dBFS** on the local verification render; the delivered render uses the identical chain but its own measurement was not captured in the report file |
| Tests | 29 tests + 8 subtests pass (`python -m pytest tests/ -q`) |
| Duplicate guard | Publisher checks the channel's existing upload titles before each upload |

## Not verified — stated plainly

1. **The narration has not been listened to.** It is AI-synthesised from the original
   script. Pronunciation of "Cheyava", "Jezero", "vivianite", "greigite", "RIMFAX" and
   "Neretva Vallis" is unverified, as is overall delivery quality.
2. **Captions are estimates, not forced alignment.** Cue times are derived from character
   counts distributed across each measured narration segment. They are close but not
   word-accurate.
3. **The Shorts reuse long-form narration.** The session's speech-synthesis budget was
   exhausted after the ten long-form segments, so each Short takes one complete long
   narration segment, with a pitch-preserving tempo change where a segment exceeded 60 s
   (short-01 at 1.05, short-03 at 1.09). Each Short still has its own shot list, explainer
   insert, caption file and mix. See the note in `shorts-scripts.md`.
4. **AI service commercial terms are unverified** for both the narration voice and the
   thumbnail artwork. Disclosed in every video description.
5. **The five explainers are schematic.** The leopard-spot close-up and the radar
   cross-section are deliberately simplified and labelled as animations; neither is a
   reproduction of the actual PIXL or RIMFAX data.
6. **NASA partner credits** are shown as the API returns them (including MSSS, ASU,
   University of Arizona and FFI). Attribution diligence is not a legal opinion; if any
   partner asserts rights, that shot must be replaced.

## Publication

Published at the owner's explicit direction to channel RAAZVERSE (@raazverse010) through
`.github/workflows/publish-episode.yml`, gated on a manual `confirm=PUBLISH` dispatch input
and on `AUTO_PUBLISH` being unset. The repo default remains fail-closed
(`config/settings.json`: `auto_publish: false`, `testing_mode: true`).

Publish run 47573780618 (success). All five uploads returned `UPLOADED_UNVERIFIED` from
the upload call itself and were then confirmed public by oEmbed (HTTP 200, author
RAAZVERSE) in `production/publish-results/oembed-verification-ep02.json`:

| Item | URL |
|---|---|
| Long documentary | https://youtu.be/yl3r4YP-w7g |
| Short 01 — "Cheetah Ke Dhabbe" | https://youtu.be/rQYLXmkMBXI |
| Short 02 — "Mars Par Pehle Nadiyan" | https://youtu.be/BnfulR-_0a8 |
| Short 03 — "Samples Wapas Aane Wale Nahi" | https://youtu.be/1PXmC1sP1dw |
| Short 04 — "Chhupa Doosra Delta" | https://youtu.be/YLDPRUaqEIk |

A first publish attempt (run 47573617958) failed before any upload: `actions/download-artifact`
roots the archive at the least common ancestor of the uploaded paths (`final/`), so the
renders landed one directory too shallow and the publisher correctly refused to publish
nothing. Fixed in PR #30; the re-run uploaded all five.

Known gap carried from episode 01: the five v1 M87 videos (6ZloiHIabGE, kBj5K7DgMi8,
8T9tnAH1FyY, Fz_UIYDB4go, LsgmO7eb2aA) are still public. The YouTube API cannot delete
them with the upload-only scope; the owner removes them manually in YouTube Studio.
