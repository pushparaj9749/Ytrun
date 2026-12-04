# Roadmap

1. **Foundation (this milestone):** configuration, SQLite schema, exact duplicate guard, stage transitions, gate skeleton, safe scheduled CI and tests. No integration or publishing.
2. **Next: discovery and durable state.** Define provider interfaces and a quota-aware YouTube Data API candidate adapter (credentials via environment only), original-topic derivation, exact and near-duplicate strategy, tests with recorded fixtures/mocks, and durable store/locking design. Start with test-only fixtures, never claim live integration until tested with authorized credentials. Runner-local SQLite alone cannot provide cross-run state.
3. **Research and scripting:** evidence retrieval and source provenance, independent cross-checks and claim-level uncertainty; integrate existing scriptwriter behind a provider interface. Replace the current manual approval only after measurable, fail-closed automated verification exists; there is no general guarantee of fully automated factual reliability.
4. **Production:** pluggable offline TTS, captions, licensed visuals, FFmpeg rendering, thumbnail and metadata, integrity/copyright checks, explicit licences and artifact provenance.
5. **Publishing:** private/testing-only integration first; durable idempotency/reconciliation and remote kill switch, credentials and quota management. Public scheduling only after safety gates and operational safeguards are validated; never in this milestone.
6. **Analytics:** authenticated API or explicit export import; compare similar cohorts with sample sizes and uncertainty, use multiple videos and avoid making causal claims from spikes or a single viral video.

Each milestone requires tests, operational documentation and cost/rate-limit review. Automatic, no-human-approval production is a target, not a current promise: reliable verification, originality, rights and safety remain hard unsolved engineering/operational risks.
