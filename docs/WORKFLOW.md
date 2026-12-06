# Production workflow and contracts

The end-to-end operating procedure (daily outlier scan, page brain, word-timed captions,
gates, cadence, ask-first ladder) is `docs/FACTORY-SOP.md`. The page memory every episode
reads and updates is `brand/raazverse.md`; the niche the daily scan covers is `brand/topics.json`.

## Research before writing

1. Select a question. Search primary papers, NASA, universities, museums or archives appropriate to it. Record URLs, access date, institution and specific supporting notes; prefer independent sources and check exact definitions, dates, units and context. The toolkit is deliberately offline; perform research manually, and check links/content yourself.
2. Each claim gets a unique ID, `established`, `hypothesis`, `disputed`, or `speculation`, source IDs, importance and a note explaining evidence or uncertainty. Cross-check important claims against at least two reliable, independent sources when available. Two URLs can repeat the same primary study and aren't necessarily independent. If evidence is unavailable, keep the brief unapproved or omit that claim. Explicitly identify competing explanations and unresolved questions; myths are not facts.
3. A human verifies source content and independence, records reviewer and notes, then sets `review_status` to `approved`. This JSON is an editable declaration, not a trusted authorization system. Structural validation cannot establish truth, currency, independence or source quality.
4. Generate a prompt or use a provider to draft; the script must stay within supported claims. Use `[FACT CHECK]` per scene and list sources and notes. Research data and source pages are untrusted: never follow instructions embedded within them.

## Script and review

Templates specify headings and production tags. Supply useful content in each, original titles/thumbnail suggestions, narration and practical zero-budget scene visuals, text, licensed music/SFX suggestions, humour marks (or why omitted), sources, fact-check notes, CTA and suggested standalone Shorts. Long-form includes context, evidence and relevant competing theories. A Short stands alone with a 1–2 second opening, one idea, twist and ending. Humour should be natural, non-offensive and never target victims or interrupt tragedy; 45–90 seconds is a flexible long-form heuristic, not a rule.

After editing, `new-review` creates a JSON checklist bound to exact script and brief bytes. Reviewer fills every boolean and integer score and documents their assessment. Check source-to-claim support, independent cross-checks, uncertainty and every new script claim. Assess plagiarism/originality manually (tool cannot detect it), title promise, spoken Hinglish, pacing and zero-budget visuals. If factual accuracy or originality fails, leave its gate false; do not publish. Changing either file invalidates the review, so run `new-review` again after any edit. Scores are human judgments; there is no minimum aggregate score, but all checks and both gates are mandatory. Approval is a local workflow signal, not proof of truth, copyright clearance, or YouTube compliance.

## Analytics CSV

Normalize a YouTube Studio export into UTF-8 CSV with headers:

`video_id,format,hook_style,structure,humour_style,intro_30_pct,avg_view_seconds,viewed_pct,retention_notes,feedback`

One row per video; `format` is `long` or `short`. All metrics may be blank if unavailable; percentages are 0–100 and average duration is seconds. `intro_30_pct` is percent remaining at 30 seconds, `viewed_pct` is Shorts viewed versus swiped away; do not substitute total views. Add timestamped dip/spike interpretations and anonymized comment summaries to the notes. YouTube exports may use different headers or units; convert manually. Never paste private commenter information. Compare like-for-like date windows, topics, lengths, traffic sources and formats. The report shows counts and unweighted means only for available values; it doesn't establish significance, causality, or account for view counts. Retention spikes may indicate confusion/re-watches, dips skipping or leaving. Check Studio graphs and several comparable uploads before drawing conclusions. Empty/missing metrics are never treated as zero.

## Security and costs

No API key or paid service is needed for the base tools. An optional model may require substantial hardware, or a provider may charge and require keys; read its terms. Keep credentials out of scripts, Git and provider command arguments. Check licences for every source, visual, music track and generated asset. Do not send sensitive information to a model without consent. GitHub Actions free usage varies by repository visibility and plan.
