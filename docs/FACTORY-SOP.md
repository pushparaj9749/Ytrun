# Factory SOP — the Katran-style loop, adapted to RAAZVERSE

The standard operating procedure for every episode. Written after studying how SoloDac's
Katran runs its pages (daily outlier scan, per-page brain, word-timed captions, ask-first
then autopilot, metadata hygiene). The central brain is this file; the page brain is
`brand/raazverse.md`; the niche definition is `brand/topics.json`.

## The loop

| # | Step | Who / what | Output |
|---|---|---|---|
| 1 | **Scan** | `topic-brief.yml` runs daily (02:30 UTC, 08:00 IST) on `main`: `scripts/find_topics.py`; the brief is also written into the open issue labelled `topic-brief` | `production/topic-briefs/<date>.md`, `latest.md`, the rolling `topic-brief` issue |
| 2 | **Pick** | the owner comments `row N` on the `topic-brief` issue (or `none`); the agent reads that comment, `latest.md` and `brand/raazverse.md`, applies the topic filters, checks the channel's uploads for duplicates, closes the issue once a row is picked | one topic, written at the top of `research.md` with the brief row it came from |
| 3 | **Research** | primary sources first; every claim labelled; two independent sources for load-bearing claims | `production/<ep>/research.md` |
| 4 | **Script** | `script.md` with `[NARRATOR]` blocks, fact-check notes, Shorts beats | `script.md`, `scenes.json` |
| 5 | **Voice** | AI narration, one clip per scene, under the per-turn clip cap | `voice/*.mp3` |
| 6 | **Footage** | licensed B-roll only (`slots.json`), previews inspected on a contact sheet, wrong hits re-queried | `broll/manifest.json`, `broll/preview/` |
| 7 | **Captions** | word-timed: `scripts/align_captions.py` aligns the narration to the script; the renderer uses the aligned file only when its hash matches, otherwise the estimate | `captions/long-ALIGNED.ass` + report |
| 8 | **Render** | `render-unit.yml`: fetch, audio pack, long (`scripts/render_long.py`), shorts (`scripts/render_short.py`), QC frames, artifact | `final/*.mp4`, `final/qc/*.jpg`, `render-report*.json` |
| 9 | **QC** | inspect QC frames (captions above the bar, credits per shot, no overlap), read `render-report.json`, check `captions` source and coverage | `quality-report.md` |
| 10 | **Metadata** | every item gets its own title and description written to `brand/editing-playbook.md` sections 6-7 (searchable phrase first, <= 60 characters, 3-5 specific hashtags, the subject named in the first line); `scripts/packaging.py` checks them; thumbnail from AI art | `publish.json` |
| 10b | **Schedule** | `scripts/schedule.py` gives every item a `publish_at` in IST: Shorts 1-2 h before the 19:00-21:00 peak, Thu/Fri/Sat first, at most two a day; long-form Wed/Fri 16:00 or Sun 10:00, at least three days apart | `publish.json` (`publish_at`) |
| 11 | **Publish** | `publish-short.yml` (`artifact_name=unit-renders`) with `confirm=PUBLISH` and the render run id; a scheduled item is uploaded private with `publishAt`; fail-closed | `production/publish-results/run-<id>.txt` |
| 12 | **Verify** | oEmbed for every id; record URLs in the quality report and the brain | `oembed-verification-ep<N>.json` |
| 13 | **Learn** | append the row to the performance log; note what to repeat and what to avoid | `brand/raazverse.md` |

## The standalone Short (the daily Katran unit)

A Short is produced on its own, not cut from a long: one outlier row, one dedicated 30-60 s
script, one narration clip, its own shot list. Directory `production/<NN>-<slug>/` holds
`research.md`, `script.md`, `voice/`, `slots.json`, `shorts.json`, `publish.json`,
`thumbnail.jpg`, `asset-rights.md`.

| # | Step | Tool | Output |
|---|---|---|---|
| S1 | **Pick** | the agent reads the brief row, applies the brain's filters, checks for duplicates | row copied to the top of `research.md` |
| S2 | **Research** | primary sources, every claim labelled, status date for news-dependent topics | `research.md` |
| S3 | **Script** | one `[NARRATOR]` block, hedges spoken out loud, callout phrases chosen | `script.md`, `shorts.json` |
| S4 | **Voice** | AI narration clip | `voice/short-01.mp3` |
| S5 | **Footage** | `slots.json` queries checked against the NASA library | `broll/manifest.json`, previews |
| S5b | **Mood** | `shorts.json` names the music bed (`mystery`, `tense`, `hope`, `dark`, `upbeat`) that matches the beat; the bed is original synthesis from `scripts/make_audio.py` | `shorts.json` (`mood`) |
| S6 | **Render** | `render-short.yml`: audio pack, fetch, word-time captions, render, QC contact sheet | `final/short-01-FINAL-1080x1920.mp4` (artifact), `final/qc/*-sheet.jpg` (committed) |
| S7 | **QC** | inspect the contact sheet and full frames: cuts every <= 3 s, credits per shot, captions readable, callouts land on the spoken phrase, no plate where footage was expected | `quality-report.md` |
| S8 | **Publish** | `publish-short.yml` with `confirm=PUBLISH`; default `privacy=private`, which is YouTube's draft: the owner reviews and flips it public | `production/publish-results/<slug>-render-<id>.json` |

Pace rule (owner, 2026-12-06): no still image stays on screen longer than 3 seconds and the
edit must not be boring. `scripts/render_short.py` refuses to render a plan that would break
the 3-second rule; explainers are moving pictures and may run longer.

Sound rule (owner, 2026-12-06): a whoosh on every cut is a hiss. Effects are spent only where
the picture moves (`TRANSITION_SFX`: a dissolve grows, a lateral move carries air, a zoom or an
iris pulls the other way, a pixel effect clicks, a hard cut is silent), the opening grows into
its first cut with a swell, every callout lands on an impact, and the mood bed carries the
rhythm in between. The bed and all effects are original synthesis; nothing is licensed.

Edit rules (`brand/editing-playbook.md` sections 1-5, enforced in the renderers): the hook
text is on screen from frame one, no fade in or out so the Short loops, one gold keyword per
caption, captions kept out of the bottom 15% and top 10%, music ducked under speech at -14 LUFS.

## Gates (fail closed)

- Research: no claim without a source label; load-bearing claims need two independent sources.
- Footage: every slot resolved or visibly replaced by a labelled plate; credits burned in.
- Captions: aligned file used only if its hash matches the script and voice files.
- Metadata: `build_metadata` rejects titles outside 3 to 100 characters, descriptions over
  5,000 characters, tags over 500 characters in total, and any leaked pipeline text
  ("Other options", "YOUTUBE_RULES", "angles:", bracketed alternatives).
- Packaging: `scripts/packaging.py` (run by the publish workflow before any upload) rejects a
  title over 60 characters, a title whose searchable phrase is not in the first 40 characters,
  ALL CAPS, clickbait phrasing, a description whose first line does not name the subject,
  angle brackets, more than five hashtags, generic hashtags, and an item with no `publish_at`
  unless it is marked `review_draft`.
- Publishing: `AUTO_PUBLISH` must be falsy, the dispatch input must be `PUBLISH`, renders
  must exist, titles must not duplicate an existing upload.
- After publishing: oEmbed must return 200 for every id.

## Cadence

- Topic scan: daily, automatic.
- Episode: one long plus four Shorts, as often as the agent session allows; the target
  from `config/settings.json` is one long and three Shorts per week.
- Shorts from a published long may be cut on off-days from the strongest beats.

## Ask-first ladder

Every publish so far passed a manual QC gate. If the owner explicitly switches to
autopilot, record it here with the date; until then the QC gate is mandatory.

Topic choice is ask-first too: the daily brief lands in the open `topic-brief` issue and
nothing is produced until the owner comments a row number there. Owner's instruction of
2026-12-06 ("tu bhi mere niche ke reels dekh aur bana reels aur upload kar jaisa wo karta
hai"): the agent may pick the row itself from the brief for standalone Shorts and upload
them, Katran-style, as private drafts that the owner reviews before they go public. The QC
pass stays mandatory for every item.
