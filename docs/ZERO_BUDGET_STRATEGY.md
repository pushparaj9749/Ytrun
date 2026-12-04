# Zero-budget-first strategy

The foundation uses Python's standard library, local SQLite and GitHub Actions (subject to current plan limits). No key or paid service is needed to run its tests. FFmpeg/FFprobe are external tools and not installed by Python; Pillow is an optional future thumbnail dependency, not installed or used today.

- **Discovery and publishing:** YouTube Data API has quotas and requires a Google Cloud project; uploads require OAuth channel authorization, not just an API key. Policies and verification/audit status may constrain visibility. A key or quota is not guaranteed. Local fixtures are free for development.
- **Research:** freely accessible authoritative sources are preferred; fetch only with permission and observe terms/rate limits. Free access isn't universal and duplicate summaries aren't independent evidence.
- **Writing:** templates and human writing cost no API fees. An optional local model may require significant CPU/RAM/storage and may be too slow on free CI; hosted models may charge or impose limits. Outputs require verification.
- **Voice/visuals:** local open TTS and FFmpeg can avoid per-request fees but Hindi quality/Devanagari shaping must be tested. Use original or verified appropriately licensed media and music; free access does not automatically mean reusable commercially. Pillow can generate original graphic thumbnails when added later.
- **Storage/compute:** Actions usage, runtime and artifact retention vary by GitHub plan and repository visibility. Hosted runners are ephemeral. Durable state, backups, inference or media storage may require infrastructure or payment; no unlimited free resources assumed. Scheduled workflows may be delayed or disabled for repository inactivity.

Credentials go in environment variables/Actions Secrets, never committed. This foundation needs none. If quotas, compute, verification or licensing are insufficient, stop rather than publish unsafe content.
