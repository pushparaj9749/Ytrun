# Quality report — Short 03 (Voyager 1, one light-day)

## v2 — sound fix (render run 47685291789, uploaded private as TSY1oT_vIGo)

Owner feedback on v1 (Pbljsgcp9LQ): "har jagah whoosh SFX ajeeb lag raha hai, sirf su su su
kar raha hai; thik se SFX lagao aur achhe BGM use karo". Root cause: v1 put the same 1.2 s
noise-only whoosh on all 25 cuts and ran one 60 s sine-chord loop under everything.

What changed (same picture, same narration, same captions):

| | v1 (47659814822) | v2 (47685291789) |
|---|---|---|
| Music bed | `mystery-bed.mp3`, 4 sine chords, 60 s loop | original synth bed `bed-mystery` (74 bpm, four-chord progression, bass, kick, hats, arp, shimmer, reverb), ducked under speech |
| Effects | 32: whoosh 26, impact 4, riser 2 | 20: swell 6, whoosh 5, impact 4, riser 2, whoosh-up 2, tick 1 |
| Policy | whoosh on every cut + opening | effect matches the motion (`TRANSITION_SFX`): dissolve -> swell, lateral move -> whoosh, zoom/iris -> reverse sweep, pixelize -> tick, hard cut -> silent; opening grows into the first cut with a swell; every callout lands on an impact |
| Whoosh | 1.2 s low-passed noise, flat ~2.9 kHz centroid | 0.42 s band-pass sweep 10.9 -> 7.3 kHz, fast decay, panned |
| Loudness | -14 LUFS / -1.4 dBTP | -14 LUFS / -1.0 dBTP (measured on the local check render; the Actions render uses the same two-pass loudnorm) |

Gates re-run on the v2 report: stills <= 3 s (longest 2.62 s), 13/13 slots resolved (zero
plates), captions aligned, 4 callouts placed, full decode passed, packaging check passed
(title 38 characters, keyword first, five hashtags). QC sheet inspected: identical picture to
v1 apart from the keyword highlight (one gold word per caption) and the hook bar, which now
draws from frame one.

Known limitation: the Actions MP4 itself is not downloadable from the sandbox (the artifact
store is blocked); the loudness figure is from the identical local pipeline on plates, and
the thumbnail upload succeeded. The v1 upload stays private and can be deleted in Studio.

## Fact status at re-render

No change as of 3 December 2026: NASA's last statement (27 November, via its X account, as
reported 2 December) is that the situation is unchanged and diagnosis continues. The
narration's hedges still hold. Re-check science.nasa.gov/blogs/voyager before going public.

---

# v1 — first render (47659814822, Pbljsgcp9LQ)

Render run 47659814822 (`render-short.yml`, medium whisper, real NASA B-roll).
Narration 62.68 s, 200 words, 26 shots, 1080x1920, 24 fps. Picture 1504 frames = 62.67 s.

## Gates

| Gate | Result |
|---|---|
| No still longer than 3 s | pass — longest still 2.62 s (checked on the final frame counts, not the plan) |
| Every slot resolves to real footage | pass — 13/13 ok, 13 distinct NASA items, zero plates |
| Captions word-timed | pass — `captions/short-01-ALIGNED.ass`, hash matched against this script and voice |
| Callouts land on the spoken phrase | pass — all 6 placements `aligned-exact` against the whisper cues (49 SAAL 5.74 s, 25.9 BILLION KM 12.40 s, 14 NOV 2026 23.32 s, 48 GHANTE 49.76 s, risers 23.32 s / 39.86 s) |
| Audio balanced | pass — integrated ≈ −14 LUFS, true peak −1.4 dBFS, LRA 3.0 LU (low −16.1, high −13.2) |
| Full decode | pass — renderer decodes the whole file before reporting |
| Credits per shot | pass — a FOOTAGE / <credit> line is burned in for each shot's whole duration; artist concepts additionally say ARTIST CONCEPT, the 1977 Earth-Moon photo says ARCHIVAL 1977, the four animations say ORIGINAL ANIMATION |

## What was looked at

The committed contact sheet (`final/qc/short-01-sheet.jpg`, one frame every 3.5 s) and the
three full-size frames (`short-01-001.0.jpg`, `-031.3.jpg`, `-061.2.jpg`).

Layout problems found and fixed across four render cycles:

1. The xfade chain truncated the picture to the first three shots (ffmpeg 9 cuts the whole
   chain when an offset overshoots the accumulated input by one frame). The plan is now
   solved in exact frame counts with one frame of slack per transition.
2. The slack was missing from the duration maths, so the leftover second landed on the last
   shot and rendered a 2.6 s still as 3.58 s. `frame_plan` now distributes the frames in
   proportion and re-checks the 3-second rule on the final counts.
3. `voyager-antenna-earth` resolved to PIA22921, NASA's *Voyager 2* solar-system-scale
   diagram, in a Short about Voyager 1. Slots can now pin an exact `nasa_id`; this one is
   pinned to PIA04495.
4. The same Goldstone 70 m photograph was on screen in three shots, two of them 4 s apart.
   The Canberra slot is pinned to PIA23797 (DSS-43, the Canberra dish that noticed the
   outage) and the second Goldstone slot to PIA26456 (DSS-23).
5. Callouts collided with the explainer artwork and the probe labels; the brand mark was
   covered by the QC sheet's own timestamp. Callouts moved to y=1120, labels moved out of
   that band, timestamps moved to the top-right.

## Known limitations

- The mix was measured, not listened to: this machine cannot play audio. 26 whooshes (one
  per cut), 4 impacts and 2 risers in 62.7 s is deliberately dense for a Short; if it reads
  as busy on a phone speaker, the whoosh volume is the first thing to lower.
- `earth-from-voyager` is PIA01967, the first picture of Earth and Moon in one frame,
  taken by Voyager 1 on 18 Sep 1977. NASA only holds a 565x790 file, so the shot is a 2.4x
  upscale; it is labelled ARCHIVAL 1977 on screen rather than passed off as sharp.
- `voyager-saturn-1980` is 8109363, an MSFC "Space Science" graphic of the November 1980
  Saturn pass (a montage with the moons arranged), not a single frame. Nothing on screen
  calls it a photograph.
- The animations are diagrams and say so on screen (ORIGINAL ANIMATION - schematic, not to
  scale). The 24 h, 48 h, 25.9 billion km and five-month figures in them are NASA's.

## Fact status at render time

Status date for every current claim: 27 November 2026 (NASA's last statement then: carrier
only, cause not confirmed, "weeks or longer"). Before this is made public, re-check
science.nasa.gov/blogs/voyager: if data has resumed, beats B1-B6 in `research.md` and the
narration both need rewriting.

## Decision

QC pass. Publish as **private** (YouTube's draft): the owner reviews and flips it public.
