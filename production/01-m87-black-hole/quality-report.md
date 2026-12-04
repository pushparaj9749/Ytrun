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
