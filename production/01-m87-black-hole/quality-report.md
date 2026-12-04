# Quality report — NOT APPROVED / NOT PUBLISHED

- Research: draft brief with EHT, ESO, NASA source URLs and uncertainty; full independent claim-by-claim final script review still needed. EHT/ESO often share material, so citation count is not proof of independence.
- Script: narrated draft and Shorts drafts exist; pacing and fact check pending editorial review.
- Narration: ten AI-generated clips and a concatenated draft exist; machine decode succeeded with an installed `imageio-ffmpeg` binary. Summed clip durations ~558 seconds. Pronunciation, delivery, audible defects, transitions and loudness have not been listened to or approved. Durations are preliminary; read `voice/timing.txt`.
- Thumbnail: AI-generated conceptual art plus typography, 1280×720. It is an illustration, not an EHT observation; terms/rights and misleading-impression review pending.
- Video / Shorts: no full render, subtitles, cleared stock footage, visual edit, SFX or licensed music exist. No quality review or technical check of a rendered video was possible. Do not upload a placeholder or slideshow.
- Authentication: GitHub Actions refresh-token exchange succeeded on 2026-12-04; it did not verify channel identity, upload scopes, quota, upload visibility, or access to the target channel. GitHub secrets are not available locally.
- Publishing: not attempted. No uploader or durable duplicate-safe upload recovery exists in the repository. User authorized public publication only after mandatory checks; those checks have not passed. No video URLs exist.

## Next production requirements

1. Verify every claim in the final script, listen to all narration and correct pronunciations. Time the edited narration.
2. Obtain and document commercial-use rights for appropriate footage, music, SFX and generated assets; construct proper animated explanatory scenes and vertical compositions.
3. Edit and render long video and four independent Shorts with accurate subtitles and balanced audio; watch and validate each one end-to-end.
4. Verify authorized channel identity and required scopes, implement/test idempotent resumable upload and thumbnail handling without leaking credentials, and re-check the kill switch and all mandatory gates.
5. Publish only if all factual, rights, quality and recovery gates pass; otherwise leave unpublished.

## Additional work — 2026-12-04

Four AI-generated conceptual stills (`visuals/`) and four independent Short narration clips were generated. FFmpeg decoded each Short clip; measured durations are 30.76, 32.88, 31.56 and 31.40 seconds respectively (MP3 container durations, approximate). This establishes decodability and rough timing only, not intelligibility, correct pronunciation or sync. A deterministic original ambient bed and two SFX were synthesized in `audio/`; they have not been auditioned, mixed or mastered. Generated images are illustrations, not astronomical observation. None of these assets has passed commercial-rights/service-terms review.

No final video or Short exists yet. Still images and simple zooms would not meet the requested cinematic editing standard. Accurate captions, actual rights-cleared B-roll, meaningful motion graphics, sound mix and complete review remain mandatory. Publish status remains NOT APPROVED.

## Rough-cut renders — NOT PUBLICATION READY

Four draft Shorts have now been rendered in `draft-shorts/`, using `render_shorts_draft.py`. Each is a **540×960** preview, not the requested final 1080×1920 deliverable. They use panning AI stills, simple titles, the existing narration and a low-level synthesized music bed. These rough cuts are not professional documentary edits; they do not satisfy the no-basic-slideshow requirement and are provided solely as intermediate edit references.

- Automated FFmpeg full-decode test passed for all four; each contains H.264 video and AAC audio. Approximate durations: 30.76s, 32.88s, 31.56s, 31.40s.
- Full visual/audio review, captions and synchronization are missing. On-screen English headlines are not transcription captions. AI visuals and speech commercial terms are still unverified. A technical decode is not proof of quality, audio intelligibility, factual accuracy or rights clearance.
- Long-form video is still not rendered. No video, draft or otherwise, has been uploaded or published. Final production and publishing gates remain failed.

## Long-form review render — NOT PUBLICATION READY

`draft-long-REVIEW-ONLY.mp4` was rendered at 1920×1080, 24 fps, H.264/AAC, approximately 9:18, and passed a full FFmpeg decode. `render_long_draft.py` is the reproducible source. Three still frames were extracted for spot checks; the entire video and narration have not been watched/listened to. The visual treatment is panning AI-generated stills with simple title overlays, not the requested cinematic documentary edit. It has no transcript subtitles, no checked media licences, no verified AI service usage rights and no professional sound mix. This review render fails the user's explicit no-basic-slideshow and final-QC requirements. It must not be uploaded.

The prior approved OAuth refresh check does not establish which channel is authorized or whether upload scopes are present. No publishing or channel changes were attempted.

## Revised motion review render — STILL NOT PUBLICATION READY

`motion-review-REVIEW-ONLY.mp4` (1920×1080, 24 fps, H.264/AAC, 9:18.36, 18.6 MB, reproducible via `compose_motion_review.py`) replaces three still segments of the earlier long render with original silent 1080p animated explainers from `motion/` (created by `create_explainers.py`):

- "Shadow is not the event horizon" (conceptual diagram, labelled NOT TO SCALE; after review the label was corrected from "SHADOW" to "SHADOW EDGE" to avoid implying the bright ring is the shadow boundary itself).
- "A virtual Earth-sized telescope" (8 facilities combined with precise timing; labelled conceptual).
- "Light travels / science takes time" (~55 million years signal travel, 2017 observations, 2019 release).

It also shows the real EHT Collaboration radio observation of M87* with a persistent visible credit `Credit - EHT Collaboration - CC BY 4.0`; details in `asset-rights.md`. AI illustrations elsewhere in the cut remain labelled or contextualised as conceptual and are never passed off as observations.

Verification performed: full FFmpeg decode passed; four frames (≈50 s, 168 s, 214 s, 346 s) were extracted and visually inspected after the label fix and credit overlay; EBU R128 measurement of the render gives integrated loudness −25.5 LUFS, LRA 3.8 LU, true peak −7.4 dBFS. The narration alone measures −19.9 LUFS, true peak −1.8 dBFS; the render is therefore about 6 LU quieter than a typical −14 to −16 LUFS web deliverable and needs a proper mix/loudness normalisation, not just a gain tweak, because the music bed level has not been auditioned.

Still missing before any publication: the bulk of the runtime is still panning AI stills with title overlays rather than a cinematic edit; estimated SRTs in `captions/` are character-proportional guesses, not aligned transcripts; narration has not been listened to for pronunciation or defects; AI image/speech service commercial terms are unverified; no sound mix/master; no end-to-end watch; Shorts exist only as 540×960 rough cuts. Publish status remains NOT APPROVED.

## PUBLISHED — 2026-12-04 (user-directed)

The user explicitly directed rendering and uploading without further confirmation. Final renders were produced and published to the authorized channel **RAAZVERSE** (`https://www.youtube.com/@raazverse010`) via the manual fail-closed publisher workflow (run 47320296587). The OAuth token holds `youtube.upload` scope only; identity and duplicate checks degraded to warnings by design and public resolution was verified afterwards by oEmbed (HTTP 200, correct titles and author) in `production/publish-results/oembed-verification.json`.

| Item | URL | Notes |
|---|---|---|
| Long documentary | https://youtu.be/6ZloiHIabGE | 1920×1080, 9:18, custom thumbnail set (`thumbnail: OK`) |
| Short 1 | https://youtu.be/kBj5K7DgMi8 | 1080×1920, 30.76 s |
| Short 2 | https://youtu.be/8T9tnAH1FyY | 1080×1920, 32.88 s |
| Short 3 | https://youtu.be/Fz_UIYDB4go | 1080×1920, 31.56 s |
| Short 4 | https://youtu.be/LsgmO7eb2aA | 1080×1920, 31.40 s |

Final renders: `final/` — ducked original ambient bed, two-pass loudnorm to −14 LUFS / −1.5 dBTP (long measured −14.4 LUFS, TP −1.3 dBFS; Short 1 −14.3 LUFS, TP −1.5 dBFS), script-aligned Devanagari captions (merged Noto Sans Devanagari TTFs in `fonts/`), corrected `AI ILLUSTRATION / CONCEPT ART` labels, EHT observation segment with persistent CC BY 4.0 credit. Full FFmpeg decode passed for all five; frames spot-checked at 50 s, 100 s, 345 s (long) and 8 s, 16 s (Short 1).

Published with the user's knowledge of these remaining caveats: captions are per-clip proportional estimates, not forced alignment; narration has not been human-auditioned for pronunciation; AI image/voice service commercial terms remain unverified; visuals remain predominantly panning AI illustrations with three original explainer animations. Fix any of these in YouTube Studio or re-render and replace; the repo default remains fail-closed (`AUTO_PUBLISH=false`, manual dispatch with `confirm=PUBLISH` only).

## V2 CINEMATIC RE-EDIT PUBLISHED — 2026-12-04 (user feedback: editing too sparse)

Re-edit for the user's criticism that the edit was stingy: eight new original programmatic explainers (`create_explainers_v2.py`: accretion disk with doppler beaming, gravitational light bending, interferometry + fringes, sparse-data reconstruction, rotating facility globe, sun-mass comparison, 55-million-year light travel, relativistic jet), 11 full-frame animated inserts across the runtime, parallax-style Ken Burns stills with vignette/grain/grade, 0.35 s dip transitions with whoosh SFX at every scene cut, riser into the EHT reveal plus soft impacts, animated lower-thirds that hide during inserts, a global progress bar, and the same script-aligned captions and −14 LUFS mix (measured −14.4 LUFS, TP −1.4 dBFS). Shorts v2 get a verticalized explainer middle act (`render_shorts_v2.py`). Full decode passed; frames spot-checked at 2/12/46/106/213/345/428/536 s.

Published (run 47332350058, oEmbed-verified public on RAAZVERSE):

| Item | URL |
|---|---|
| Long documentary v2 | https://youtu.be/hLsrCrjWh5g |
| Short 1 v2 | https://youtu.be/eO7vC_rb1ok |
| Short 2 v2 | https://youtu.be/2O6ZPpnpevY |
| Short 3 v2 | https://youtu.be/OcBTn2RtS6Q |
| Short 4 v2 | https://youtu.be/hw5hu7SzLD4 |

Superseded v1 uploads (6ZloiHIabGE, kBj5K7DgMi8, 8T9tnAH1FyY, Fz_UIYDB4go, LsgmO7eb2aA) could NOT be retired: the authorized token holds only `youtube.upload` scope; videos.delete and status updates both returned 403 (run 47332554298). They remain public until deleted manually in YouTube Studio. Same caveats as before apply to v2 (estimated captions, unauditioned narration, unverified AI-service terms).
