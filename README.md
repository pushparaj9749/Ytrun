# RAAZVERSE — research-first scriptwriting engine

A zero-budget, Python standard-library toolkit for researching, drafting and reviewing original Hinglish mystery/facts videos. Supports standalone 30–60 second Shorts and 6–10 minute long-form packages. The default workflow requires a human researcher and writer or an optional local model: it does **not** automatically browse the web, verify sources, invent prose or call an AI API. Nothing here uploads or renders videos.

## Requirements and quick start

Python 3.10+; no pip packages or API keys. Run from the repository root:

```sh
python -m unittest discover -s tests -v
python -m raazverse new-brief outputs/brief.json --topic "Your topic"
# Research sources, complete fields, independently review and set review_status to approved.
python -m raazverse validate-brief outputs/brief.json
python -m raazverse prompt outputs/brief.json --format short --output outputs/prompt.md
# Write a complete script yourself or give prompt.md to your chosen model.
# Save the script as outputs/script.md, following templates/short_script.md.
python -m raazverse new-review outputs/brief.json outputs/script.md --output outputs/review.json
# Human reviewer fills in checks, scores and both explicit pass gates.
python -m raazverse check outputs/brief.json outputs/script.md outputs/review.json --format short
python -m raazverse analytics examples/analytics.csv --output outputs/analytics.md
```

Use `--format long` for long scripts. `--wpm 130` changes the configurable spoken-words-per-minute estimate; actual Hinglish delivery varies. Read aloud and time it. Narration must follow `[NARRATOR]` and end before the next `[TAG]` or Markdown heading. Provide a `[HUMOUR]` note even if no joke is appropriate.

Optional provider: `python -m raazverse draft outputs/brief.json --format short --output outputs/script.md --command 'your-local-provider --options'`. The command receives the full prompt on standard input and must emit only Markdown to standard output. It runs locally without a shell, with a 10-minute timeout. Install/configure your chosen local model separately; hardware, licence and model-specific command vary. Do not use untrusted commands. A provider can be remote only if you deliberately configure one; that can cost money and send your brief externally. An AI-generated draft is never automatically approved. The `prompt` command is also provider-independent.

## Research and safety gates

See [workflow](docs/WORKFLOW.md) for the brief schema, review checklist, CSV format and limits, and [storytelling research](docs/SCRIPTWRITING_RESEARCH.md) for source-backed techniques. `examples/venus_brief.json` is an intentionally **unapproved** illustrative example; `examples/venus_short.md` is an unapproved example script. Verify them before production use. The brief separates facts, hypotheses, disputed claims and speculation. Important claims require two source IDs, but software cannot determine source independence or verify support; the reviewer must do this. Offline links are not fetched or verified by the CLI.

Quality scores are human-assigned: hook 15, storytelling 20, factual accuracy 25, entertainment 10, natural Hinglish 10, pacing 10, ending 10. All checklist items and both factual accuracy and originality gates must pass, regardless of score. A review records SHA-256 hashes of both input files; edits require a fresh review. This is an integrity aid, not authentication or a guarantee of correctness. Format checks catch missing headings and tags, not whether the content actually fulfills them.

The GitHub Actions workflow runs tests, not scheduled research or publishing. Public/private Actions limits depend on your GitHub plan. No secrets are needed. Never store access tokens or sensitive audience data in the repo.

## Factory foundation

The additional factory foundation is **not yet a fully automated factory**. It provides configuration, SQLite state and safe CI scaffolding, while preserving the research-first scriptwriter above. Live discovery is not wired into the pipeline; optional read-only API and basic media utilities are described below. No automated fact-checking or upload is implemented.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m raazverse.factory                 # local database in outputs/
python -m unittest discover -s tests -v
```

Settings are in `config/settings.json`. `AUTO_PUBLISH=false` by default; testing is enabled and automatic publishing disabled in config. Even if policy is enabled, this milestone has no upload implementation. Scheduled/manual GitHub Actions runs only tests and a safe local smoke check, and stores temporary artifacts; the SQLite database is not persistent across workflow runs. See [architecture](docs/ARCHITECTURE.md), [roadmap](docs/ROADMAP.md), and [zero-budget strategy](docs/ZERO_BUDGET_STRATEGY.md) for safety, limitations and next steps.

## Fixture-first discovery and prompt pipeline

The sample candidates are **synthetic fixtures**, not real trends. This demo uses the existing unapproved Venus brief and will correctly defer until a human actually verifies and approves it; no files are published.

```sh
python -m raazverse.factory.pipeline --fixture templates/fixture_candidates.json \
  --brief examples/venus_brief.json --db outputs/demo.sqlite3 --output outputs/demo \
  --now 2026-12-04T00:00:00Z
```

For a real run, create your own research brief with the existing CLI, independently check claims, set reviewer and approval, and use a fixture title that exactly matches its topic. The pipeline writes ranking and prompts only; it does not automatically research, write scripts or make videos. Use `python -m raazverse prompt` / `draft` and the existing review workflow for the next step.

`raazverse.factory.youtube_discovery.YouTubeDiscovery` can query the official read-only Data API if supplied a key by the caller; it has only been tested using a mock and is not wired to the fixture pipeline. It does not obtain baseline statistics or interest scores automatically. Never log keys or exceptions containing them. No GitHub Secrets are needed for fixture mode. Future live discovery could use `YOUTUBE_API_KEY` as a GitHub Secret, but the current workflow does not consume it; future upload requires an authorized OAuth setup, not just this key.

Optional original thumbnail generator: install `python -m pip install -r requirements-media.txt`; `raazverse.factory.thumbnail.create_thumbnail("Venus Ka Raaz", "outputs/thumb.png")` needs Pillow and a suitable licensed font. `factory.media` has optional espeak-ng TTS and FFmpeg/FFprobe tools, neither installed here. Minimal static rendering is not production-ready and no media has been rendered here. See architecture for safety limitations.

## Katran-style loop: daily topic scan, page brain, word-timed captions

`docs/FACTORY-SOP.md` is the operating procedure. Three zero-budget pieces implement it:

- `scripts/find_topics.py` (run daily by `topic-brief.yml`) searches the niche in `brand/topics.json`, measures every hit against its own channel's median views, and writes `production/topic-briefs/latest.md`. Outliers first, brand-fit rows on top. Uses `YOUTUBE_API_KEY` or the publisher's OAuth refresh token, counts quota, never exceeds `quota_budget_units`.
- `brand/raazverse.md` is the page brain: identity, style rules, hard constraints, topic filters, performance log, approvals. Read it before research; update it after publishing.
- `scripts/align_captions.py` aligns the narration to the script with faster-whisper (CPU, int8) and writes `captions/long-ALIGNED.ass`; the renderers use it only when its hash matches the script and voice files, otherwise the estimate. `publish_youtube.build_metadata` rejects leaked generator text, bracketed alternatives, over-long tags.

## YouTube OAuth refresh-token check

The manually triggered **Check YouTube OAuth** workflow exchanges the three repository secrets `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` and `YOUTUBE_REFRESH_TOKEN` for an access token without printing or storing it. It makes no YouTube channel or upload requests. A successful exchange validates the refresh-token exchange only, not the channel identity, OAuth scopes, publishing access, or quota.

After these changes have been committed and pushed, GitHub must have the workflow file on the default branch for `workflow_dispatch` to be available. In GitHub, open **Actions → Check YouTube OAuth → Run workflow**, select the branch containing the workflow, then choose **Run workflow**. A green run means the exchange succeeded; a failure reports a sanitized error without the endpoint response. GitHub Actions repository secrets must be configured before running. No secrets are needed for the mocked unit tests.
