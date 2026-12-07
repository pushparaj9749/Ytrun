# Quality report - Episode 04 (Europa Clipper Earth flyby)

Render run 47725500789 (`render-unit.yml`: audio pack, 15/15 NASA slots fetched, whisper medium
for the long and all four Shorts, long via `scripts/render_long.py`, Shorts via
`scripts/render_short.py`). Two earlier runs (47721677564, 47723678065) stopped on the
3-second rule inside the automatic shot list; the patterns and the frame plan were fixed and
the failure is now a parametrised test.

## Gates

| Gate | Long | Shorts |
|---|---|---|
| No still longer than 3 s | pass (2.54 s over 116 shots) | pass (max 2.58 s) |
| Every slot resolves to real footage | pass (0 missing) | pass (0 missing) |
| Captions word-timed | pass (aligned, 6/6 scenes) | pass (aligned, 4/4) |
| Callouts land on the spoken phrase | pass (6/6) | pass (12/12) |
| Hook text on frame one, no fade in/out | n/a (long) | pass (title bar from frame 1, loop ending) |
| Sound: mood bed, effects only where the picture moves | pass (mystery; whoosh 5 at scene changes, impacts on callouts) | pass (tense/mystery/hope/dark; 11-14 effects each, hard cuts silent) |
| Packaging (title <= 60, keyword first, 5 hashtags, subject in line 1) | pass | pass |
| Full decode | pass | pass |

| Short | Length | Shots | Longest still | Captions | Mood | Callouts | Missing slots | Effects |
|---|---|---|---|---|---|---|---|---|
| short-01 | 44.36 s | 21 | 2.54 s | aligned | tense | 3/3 | 0 | 13 |
| short-02 | 45.48 s | 21 | 2.58 s | aligned | mystery | 3/3 | 0 | 13 |
| short-03 | 40.84 s | 19 | 2.58 s | aligned | hope | 3/3 | 0 | 12 |
| short-04 | 40.92 s | 19 | 2.58 s | aligned | dark | 2/2 | 0 | 11 |

## What was looked at
`final/qc/long-sheet.jpg` (18 frames), `short-01-sheet.jpg` (13 frames) and the three full
frames per Short. Real footage throughout: Falcon Heavy on the pad, the cleanroom and the
solar wings, Jupiter (Juno), Europa and Ganymede, Earth, a DSN dish, the Earth-flyby artist
concept (credited per shot). No plates.

## Facts
Status date 4 December 2026. Future dates (Jupiter orbit April 2030, 49 flybys from 2031)
are narrated as NASA's plan. The speed gain is not narrated (NASA published none). "Heavy"
claims about Europa's ocean are narrated as NASA's "may contain".

## Known limitations
- No custom thumbnail on the long yet (YouTube's auto frame until one is set).
- Captions in the long use the shared 42 px style; a larger size is queued for the next
  renderer change.

## Scheduled (private until the slot, then public)
| Item | Link | Slot (IST) |
|---|---|---|
| long-01 | https://youtu.be/('mUw2DqextJ8', 'Wed 9 Dec 16:00') | Wed 9 Dec 16:00 IST |
| short-01 | https://youtu.be/('5A5cSnS6w8E', 'Thu 10 Dec 17:30') | Thu 10 Dec 17:30 IST |
| short-02 | https://youtu.be/('JpPbx7FUWC8', 'Thu 10 Dec 18:30') | Thu 10 Dec 18:30 IST |
| short-03 | https://youtu.be/('1QzsMUzK-nc', 'Fri 11 Dec 17:30') | Fri 11 Dec 17:30 IST |
| short-04 | https://youtu.be/('uThCKHYCfJE', 'Fri 11 Dec 18:30') | Fri 11 Dec 18:30 IST |

## Decision
QC pass; published scheduled per the owner's policy of 7 December 2026.
