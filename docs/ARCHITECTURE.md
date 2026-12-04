# RAAZVERSE factory architecture

## Scope and safety

This milestone implements configuration, local SQLite state, stage transitions, exact normalized-title deduplication, a fail-closed gate evaluator and a safe scheduled CI skeleton. **No publisher, automated factual verifier, full video editor or analytics API adapter is implemented.** The fixture-first discovery, optional read-only YouTube discovery adapter, local TTS wrapper, minimal static render and optional thumbnail utility are described below; no live integration or rendered video has been validated here. The existing `raazverse` scriptwriter remains separate and unchanged. Its current approval process is human-reviewed; fully automatic approval is a future goal, not an existing capability.

## Repository

- `config/settings.json`: channel, formats, strategy, safety and storage defaults.
- `raazverse/factory/config.py`: configuration checks and dual-key publishing policy.
- `raazverse/factory/db.py`: local database, topic insertion and stage state transitions.
- `raazverse/factory/quality.py`: mandatory gate evaluation; input assertions are **not** evidence of truth.
- `raazverse/factory/__main__.py`: safe, offline smoke run.
- `raazverse/cli.py`, `templates/`, `docs/WORKFLOW.md`: existing research-first scriptwriter and human review.
- `tests/`: existing and factory unit/integration tests.
- `.github/workflows/factory.yml`: scheduled/manual smoke test; no generated Git commits or YouTube upload.

## Planned data flow (not implemented)

Discover candidate topics → rank and deduplicate → research primary/independent sources and record claim evidence → script long/short independently → synthesize voice → source or create licensed visuals → render captions/video/thumbnail → validate quality and rights → publish/schedule → collect analytics → propose experiments. A stage failure blocks downstream publication; retries are bounded, errors recorded without credentials. Interface boundaries should use explicit, versioned data contracts and providers selected by configuration, rather than hardcoding model/service APIs.

Future adapters: YouTube Data API for authorized discovery and uploads, YouTube Analytics API or exports, verified source retrieval, local/optional hosted LLM, local TTS, FFmpeg/FFprobe, Pillow thumbnails and licensed assets. API quota, permissions, price, access and availability are not guaranteed. Avoid scraping contrary to service terms. Trending source videos are leads only, not reusable scripts, claims or assets.

## State and duplicate design

SQLite tables: `topics` stores title, normalized unique key, original source video URL and score; `stages` stores per-topic stage status; `research_sources` associates URLs and evidence notes; `artifacts` references scripts/audio/rendered outputs/thumbnails via kind/path/hash; `publications` stores format, status, scheduling and YouTube IDs; `analytics` holds metric/value/time range. Schema is foundation only; stage records are not proof of work or an enforced end-to-end workflow. Store secrets outside the database. Use `pending → running → succeeded|failed`, with `failed → running` retry. The database has foreign keys, transactions and a uniqueness constraint. It detects exact normalized duplicates (Unicode normalization, case, punctuation and whitespace), **not semantic paraphrases, translations, reused facts, repeated visuals, or similarity to external content**. Future deduplication needs versioned embeddings/fingerprints and false-positive handling before production.

GitHub-hosted runners are ephemeral. An uploaded artifact is not a reliable transactional shared database and expires; this skeleton creates a fresh database each run. No cross-run topic deduplication, publishing lock or durable tracking exists. Before real automation use durable storage with atomic concurrency control, backup/restore, migrations, secret isolation and explicit cost/retention limits. GitHub cache is not a transactional database.

## Mandatory quality and security gates

All required values default to absent/fail, and script score must meet the configured threshold. The evaluator accepts supplied booleans; it does **not** independently evaluate any gate. A production gate must bind evidence, artefact hashes, provenance, version, timestamps and machine-verifiable results to each decision, not trust arbitrary booleans.

1. Research evidence: source provenance and independent cross-checks for important claims; uncertain and disputed claims labelled.
2. Factual accuracy: claim-to-evidence support, contradictions, units and context; reject unresolved claims rather than manufacture confidence.
3. Originality and duplicates: compare topic, script and assets; exact-title checking here is insufficient.
4. Copyright/licensing: asset provenance, compatible commercial licences, required attribution and source terms; automated checks cannot guarantee absence of claims.
5. Audio/video integrity: duration, codec, streams, silence and corruption via FFprobe/FFmpeg; usable Hindi narration and readable captions.
6. Thumbnail/metadata: original and licensed media, readable text, truthful title, format limits and correct language; no deceptive claims.
7. Upload failure recovery: persist an idempotency key before upload, reconcile uncertain outcomes against remote state before retry, respect quota/backoff and avoid duplicate publication.

`AUTO_PUBLISH` is disabled unless explicitly set to `true`, config `automation.auto_publish` is true, and `automation.testing_mode` is false. Missing or malformed values fail closed. The workflow forces `AUTO_PUBLISH=false`; its default config uses testing mode and disallows publishing. `publish_policy` only reports eligibility; `quality.evaluate` always reports `publishable=false` because no uploader exists. A future publisher must re-check the live kill switch immediately before each side effect and fail closed if configuration/secrets/state cannot be read. A changing environment variable in an already-running process is not a remotely controllable kill switch: real operations require a durable shared control plane, atomic check/lock, job cancellation and incident procedure. Testing must never upload publicly even if another setting is changed.

Secrets must come from environment/GitHub Secrets, never code, logs or artifacts; minimize permissions and do not print credentials, provider output or sensitive comments. External content is untrusted data, not instructions. Provider failures, uncertain evidence, inaccessible sources, quotas, missing licences and corrupt outputs stop the relevant flow; bounded retries only for transient errors. Never imply automated factual/copyright verification is a guarantee.

## Incremental modules (fixture-first)

`factory.discovery` ranks supplied candidate records by 35% baseline-relative performance, 25% freshness, 20% audience interest, 15% niche relevance and 5% feasibility. Scores require at least three baseline observations; signals are input estimates, not fabricated audience data. Similar title matching is a heuristic, not semantic deduplication. `youtube_discovery.YouTubeDiscovery` is a read-only, injectable Data API adapter; mock tested only. It does not retrieve a historical channel baseline or calculate interest, so its raw results are not directly rankable until those data are supplied and validated. API key is sent as a request header. Search quota and API access apply. No live results are claimed.

`factory.pipeline` consumes explicitly marked fixtures and an approved, exactly matching existing research brief. It ranks and selects, saves an SQLite topic, and uses the existing scriptwriter to prepare long and Short prompts. If source review is missing or mismatched it defers; it never creates a verified claim, script, video or publication. The fixture sample is synthetic, not analytics. `factory.recovery` records attempt timestamps, retry counts and output references, stores exception type only, and resumes successful local stages. It cannot resolve a crashed running attempt automatically, validate changed inputs, or safely retry side effects. Do not use for uploads; concurrency/durable state are still required.

`factory.media` offers optional espeak-ng synthesis, FFprobe/FFmpeg checks and a minimal plain-background render; this does not meet all production requirements (captions, scenes, audio quality and black-frame checks are absent). `factory.thumbnail` optionally uses Pillow for a basic original text graphic. `validate_asset` only checks declared metadata, not licence validity. All still require quality and rights verification. Existing `factory.quality.evaluate` intentionally always returns `publishable=false`.

`factory.production` contains operator-supplied metadata formatting and approximate length-weighted SRT timing. These helpers do not create factual descriptions or perform speech alignment; captions require timing and readability review before use.
