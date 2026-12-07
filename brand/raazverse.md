# RAAZVERSE — page brain

The per-page memory. Every episode reads this before research and updates it after
publishing. Modelled on the "one brain per page, one central brain" layout; the central
brain (how the factory runs, gates, cadence) is `docs/FACTORY-SOP.md`. Facts here were
checked against the repo and the channel, not recalled from chat.

## Identity

- Channel: RAAZVERSE, https://www.youtube.com/@raazverse010, id `UCabMZF8t1FZmhTff7Zy3x8g`.
- Tagline: "Har Raaz Ke Peeche Ek Sach Hai."
- Language: Hinglish. Hindi/Urdu sentence structure in Roman script; technical nouns stay
  in English (NASA, rover, delta, biosignature). Never Sanskritised Hindi, never English
  sentences with Hindi words sprinkled in.
- Niche: space and science mysteries, amazing discoveries, unsolved mysteries, explained
  with evidence. One concrete object or event per episode, not a theme.
- Audience: India, 18 to 40, mobile-first, watches Shorts and 6 to 10 minute explainers.
- Personality: mysterious, intelligent, cinematic. Never childish, never preachy, never
  breathless "shocking" clickbait.

## What we make

| Format | Spec |
|---|---|
| Long | 6 to 10 min, 1920x1080, 24 fps, 10 scenes, researched narration, real licensed footage (NASA / ESA / ESO / Wikimedia CC), original motion explainers, burned-in word-timed captions, -14 LUFS, thumbnail from AI art plus a 2 to 4 word headline |
| Shorts | 30 to 60 s, 1080x1920, standalone (own script, own narration, own shot list) or cut from an episode's strongest beats; a cut every 3 s at most, kinetic number callouts, word-timed captions, original animation inserts |

## Voice and style rules

1. Hook in the first 2 s: a concrete, verifiable oddity. "Ek pathar. Kuch dhabbe. Aur ek
   sawaal jo NASA tak pareshan kar raha hai." Not "aaj hum baat karenge...".
2. Short sentences. One rhetorical question per scene at most. Numbers rounded for speech
   ("chaar point do billion saal"), exact in the description.
3. Fact discipline: every claim is labelled `established`, `hypothesis` or `speculation`
   in `research.md`; the narration must carry the hedge out loud ("potential", "ho sakta
   hai", "scientists kehte hain"). The word "potential" is not optional when the source
   uses it.
4. Humour every 45 to 90 s: gentle, never about victims, never undercutting a finding.
5. Ending: the honest open question, then "aage kya", then the CTA. No fake cliffhangers.
6. Lower-third titles: 2 to 4 words, caps. Thumbnail: 2 to 4 words plus one status strip.
7. Video title: curiosity gap plus the subject, at most 70 characters, one question mark.

## Hard constraints (never traded away)

- Zero budget. No paid APIs, no subscriptions.
- Only licensed footage, credited on screen per shot. AI art only for thumbnails and
  clearly labelled concept plates.
- No fabricated outcomes, trends, renders or numbers. No "life found on Mars".
- Fail-closed publishing: `AUTO_PUBLISH` false, manual `confirm=PUBLISH`, duplicate-title
  check, metadata hygiene checks, oEmbed verification after upload.
- Every description discloses AI narration and the AI-generated thumbnail.

## Publishing policy (owner, 2026-12-07)

"Private kyu kar rahe ho, abse schedule karna" - nothing is uploaded as a private draft any
more. Every finished video is scheduled: private until its IST evening slot, then public on
its own (`publish.json` `publish_at`, set by `scripts/schedule.py`). The QC gate before the
dispatch stays; the owner's manual flip does not. Fact re-check for news-dependent topics
happens before the dispatch, not before the slot.

## Topic filters

Fits: a specific object, finding or event with primary sources; a "potential / pending"
result where the hedge is the story; a cancellation or policy twist (MSR); a number that
surprises; a subject with real public footage to licence.

Does not fit: theory without sources; anything needing leaked or paid data; tragedies;
predictions; medical advice; politics; "top 10" lists.

Topic source: `production/topic-briefs/latest.md`, the daily outlier scan written by
`scripts/find_topics.py` (videos doing several times their own channel's normal views in
the Hinglish science/space niche). The brief ranks; this brain decides fit. A topic that
fails the filters is skipped even at 20x.

## Performance log

The channel is new; numbers are too small to draw conclusions from. Record, do not
interpret, until a video passes ~1,000 views.

| Date | Video | Format | Topic | Views on date | Note |
|---|---|---|---|---|---|
| 2026-12-05 | hLsrCrjWh5g | long | M87 black hole image (v2) | 7 | AI-still plates; "kanjoosi" edit rejected by the owner, format retired |
| 2026-12-05 | yl3r4YP-w7g | long | Mars potential biosignature | fresh | first real-footage episode; the format to keep |
| 2026-12-05 | 4 Shorts (rQYLXmkMBXI, BnfulR-_0a8, 1PXmC1sP1dw, YLDPRUaqEIk) | short | episode 02 beats | fresh | reused long narration; replace with dedicated 30 to 60 s scripts when the speech budget allows |
| 2026-12-06 | TSY1oT_vIGo (private; v1 Pbljsgcp9LQ) | short | Voyager 1 one light-day, data silent | fresh | v2: sound fix (mood bed + motion-matched effects, whoosh 26 -> 5); owner review pending |

What the owner has ruled on: real B-roll, not stills; no stingy edits; new topics each
time, no re-edits of the same subject; publish first, report after; Shorts must cut
every 3 seconds at most and never be boring (2026-12-06); the agent picks standalone
Short topics from the brief itself and uploads them as private drafts for review
(2026-12-06).

## Hook shapes that fit the brand (write a fresh line each time)

1. Object plus mystery plus authority: "Ek pathar. Kuch dhabbe. Aur ek sawaal jo NASA
   tak pareshan kar raha hai."
2. Time paradox: "Jo tasveer aap dekh rahe hain, wo 5 crore saal pehle ki hai, lekin 2019
   mein bani."
3. Impossible measurement: "Jo cheez wapas nahi aa sakti, use scientists ne kaise tola?"
4. Cancellation twist: "Jo mission in namoonon ko wapas lana tha, wo ab nahi hai."

## Approvals (ask-first ladder)

Mode: **ask-first**. Publishing is authorised by the owner's standing instruction
(2026-12-04, "publish to YouTube when done, then tell me"), but the QC pass stays
manual for every episode: frames inspected, captions checked, report written. Autopilot
(publish without a QC pass) is not enabled and unlocks only on an explicit instruction.

| # | Date | Item | QC | Published |
|---|---|---|---|---|
| 1 | 2026-12-05 | Episode 02 long plus 4 Shorts | 17 QC frames, oEmbed 5/5 | yes |
