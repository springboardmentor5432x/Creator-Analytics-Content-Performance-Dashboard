# Changelog

All notable changes to CreatorIQ are documented here. The project does not yet use semantic release tags; entries are grouped by deliverable milestone.

## [Unreleased] — delivery hardening pass

### Added
- **Live API / Demo data toggle:** analytics pages (Content, Audience, Growth — including forecast and hashtags) can read either live provider data or the seeded sample creator dataset; the choice persists across reloads. There is no permanent switch in the UI: when a live-mode view returns no metrics, a compact empty-state banner explains that live data is empty and offers a one-click "Load sample dataset" fallback, and while sample data is active a small removable topbar chip marks the mode and returns to live with one click. Nothing is fabricated in live mode — the sample dataset is opt-in and clearly labelled. Covered by `frontend/src/__tests__/AnalyticsMode.test.jsx`.
- **Content Comparison (frontend):** the Content analytics table gains a COMPARE checkbox column (max 4 posts) with a side-by-side comparison card: grouped bar chart of Views/Likes/Comments/Shares plus a full metrics table (including Saves and engagement rate) showing N/A wherever the provider data is unavailable.
- **Reach forecast + hashtag analysis (backend + frontend):** new `GET /api/analytics/forecast` fits a deterministic least-squares linear trend to stored daily views with a widening ~80% confidence band (`available: false` below 5 data points, never an invented trend); the Growth page renders it as a banded composed chart. The existing `/api/analytics/hashtags` endpoint now also returns `performance` (average stored engagement per tag with sample counts) and `co_occurrence` tag pairs, visualized in a new hashtag performance card.
- **Content Manager (backend + frontend):** new creator-only `GET /api/content-manager` derives each post's publish state strictly from its stored timestamp (published / scheduled / no timestamp) with status, platform, and title-search filters plus stored views/engagement; new "Content manager" sidebar page. CreatorIQ reports state only — publishing and rescheduling remain native platform actions, so no write endpoint exists.
- **External notification dispatcher:** new notifications are mirrored best-effort to a webhook (`NOTIFICATION_WEBHOOK_URL`) or SMTP email (`SMTP_HOST`/…) when configured; any delivery failure is logged and swallowed, and with neither channel configured a structured log line records the in-app-only decision. In-app storage is unaffected.
- **Demo Mode toggle:** optional `DEMO_MODE` setting (falls back to `SEED_DEMO_DATA` when unset) controls startup seeding, and `python -m app.scripts.seed_demo` runs the idempotent seeder on demand. Demo mode (`mode=demo`) now serves the shared sample creator dataset to **any** signed-in creator (previously only the seeded demo account saw it); the sample dataset itself was expanded to the full plan: five platforms (YouTube, Instagram, Facebook, X, LinkedIn) × 3 posts × 30 days of daily metrics (450 rows), all five revenue streams with two records each, per-platform audience demographics, three notifications, and a sample report — all idempotently topped up on existing databases without touching user or OAuth data. Covered by `backend/tests/test_demo_mode_shared.py`.
- **Frontend smoke tests:** Vitest + React Testing Library with jsdom (`npm test`), covering the one-click demo login screen and the Recommendations page's available/missing-data/error states.
- **Recommendation Engine:** new deterministic engine (`app/recommendation_service.py`, `GET /api/recommendations`, creator role only) built exclusively from the creator's own stored records. It ranks best posting hours by the average engagement rate of the creator's own published posts (falling back to provider-reported audience active-hours), suggests top-performing hashtags/topics, and produces growth-strategy cards from follower deltas, engagement levels, publishing cadence, and audience-insight coverage. Missing inputs are reported as unavailable ("N/A") rather than fabricated. Ships with a new creator sidebar page ("Recommendations") and regression tests (`tests/test_recommendations.py`).
- **One-click demo sign-in:** the login screen offers Creator / Agency / Marketing / Admin demo buttons that sign in to the seeded demo accounts without typing credentials.
- **`/health/ready` readiness probe:** verifies the application database is reachable with a live query (the existing `/health` remains a liveness check); returns 503 with a `degraded` status when the database is unavailable.
- **X API 429 resilience:** the X adapter now retries rate-limited requests with bounded exponential backoff plus jitter, honouring the provider's `Retry-After` header when present (capped at 2 s to keep requests responsive); gives up with the mapped 429 error after the retry budget is exhausted. Covered by `tests/test_x_backoff.py`.
- **Methodology notes in the UI:** Content analytics and the Instagram/Facebook provider cards now explain the views-based engagement methodology and Meta's 2026 media-view reach change (legacy impression/unique-reach metrics retired in Graph API v25+).
- **GitHub Actions CI:** `.github/workflows/ci.yml` runs the backend pytest suite and the frontend Vite build on every push and pull request.
- **Agency workspace pages (frontend):** Team management, Campaigns, Content, and Reports, wired to the existing agency API with sortable/searchable tables, status filters, confirm dialogs, and inline error banners.
- **Granular shared-access permissions (frontend):** Creators now choose exactly which summaries (profile, content, audience, growth) a collaborator receives when approving, and can tighten or expand permissions for an approved connection. Approval and permission edits show the current selection and a confirm step; approved rows show last-accessed time and view count.
- **Role-agnostic Notifications page:** one page component serves Creator, Agency, and Marketing Team roles with deep links to the relevant workspace section.
- **Account settings expansion:** notification preferences (timezone, date format, per-category in-app alerts), login-activity table, session-generation summary, and a "log out other sessions" control.
- **Security hardening (backend):** new `app/notify.py` preference-aware notification helper; login rate limiting (5 failed attempts per IP+email per 10 minutes → HTTP 429); password change rotates the session token version, revoking all other sessions and returning a fresh token; CSV formula-injection neutralization in report exports; role-scoped `/api/notifications` for Creator, Agency, and Marketing Team with per-user preferences.
- **New test coverage:** `backend/tests/test_hardening.py` (login rate limiting, session revocation, notification scoping/preferences, CSV injection) and `backend/tests/test_agency_workspace.py` (role guarding, team lifecycle, campaigns with consent-gated assignment, authorized content, report generate/download/delete with ownership checks).
- `creator_profile_id` added to `/api/workspace/clients` so campaign assignment can target approved creators.
- `CHANGELOG.md` and this repository-cleanup pass (removed milestone zip, review notes, scratch logs, and stale database files).

### Changed
- Sidebar navigation regrouped into Workspace / Team / Account captions; Agency sidebar now lists Campaigns, Content, Reports, Notifications, and Team management; Admin keeps Overview, User management, and Access governance. Creator sidebar adds "Content manager".
- `.env.example` documents `DEMO_MODE` and the optional webhook/SMTP notification channels.
- Growth page Refresh now reloads growth, forecast, and hashtag data together.
- Content analytics table is sortable and searchable.
- README rewritten to document the agency workspace, granular permissions, account/session endpoints, hardening behavior, and accurate limitations.

### Fixed
- **Integration errors were undiagnosable:** OAuth callbacks for YouTube, Instagram, Facebook, X, and LinkedIn discarded the provider's actual error response, so every failure surfaced as a generic "provider rejected the request" toast. The real provider error (e.g. redirect-URI mismatch, ungranted scope, app access blocked) is now logged to the backend console and shown in the UI toast via a sanitized `detail` parameter; provider-side `error_description` values returned with the callback are surfaced as well. Graph/X/LinkedIn/Google request adapters now include the provider's error message in raised exceptions.
- **Social integrations failed for newly registered creators:** the account-conflict check in `_upsert_connected_account` matched **disconnected** rows owned by other creators, so reconnecting a channel/handle that a different creator account had previously connected (then disconnected) returned "already connected to another profile" even though no active connection existed. Inactive rows without a stored credential are now reclaimed instead of blocking, while accounts still actively connected on another profile remain protected (409). Five regression tests cover reclaim, active-block, self-reconnect, and credential-holding cases.
- Instagram's callback is configured independently through `INSTAGRAM_REDIRECT_URI` and must match the Meta OAuth redirect URI exactly.
- Connector error messages in the UI no longer claim a channel "is already connected to this creator workspace" when it is held by a different one.
- Environment-dependent connector test failed when `x_client_id`/`x_client_secret` were set locally; the test now clears them.
- Defensive CSS keeps Recharts containers from collapsing inside flex/grid parents (`.main-chart`, `.revenue-chart`, `.m2-growth-chart` get `min-width:0`); the chart audit confirmed all chart wrappers already had explicit heights and `min-width:0` cards.
- New regression tests (`backend/tests/test_round2_features.py`) cover hashtag performance/co-occurrence math, forecast determinism + widening band + below-threshold unavailability, content-manager status derivation/filters/role guarding, and webhook delivery with graceful fallback.
- Replaced a dead `trycloudflare.com` default redirect URL in backend config with the local callback URL.
- The Facebook OAuth redirect default pointed at a nonexistent `localhost:8000/api/v1/...` route; it now matches the real callback (`localhost:8001/api/integrations/facebook/callback`), and the Instagram redirect default was aligned with the URL the README instructs users to register (exact-match requirement).
- Removed the obsolete Instagram standalone-login credentials and documented the Instagram Graph API Facebook Login for Business configuration in `backend/.env.example`.
- **Instagram OAuth used the wrong Meta login product:** it sent an Instagram-specific client ID and `instagram_business_*` scopes to `instagram.com/oauth/authorize`. It now uses the shared `META_APP_ID`/`META_APP_SECRET`, the explicitly named `INSTAGRAM_API_CONFIG_ID`, Facebook's authorization-code dialog/token exchange, and `graph.facebook.com` for Instagram profile, media, and Insights calls. Facebook Pages keeps its independent configuration ID and callback.
- Removed hardcoded localhost URLs from the integrations page UI.

## Milestone 3 — Revenue, reporting, collaboration

- Creator-owned revenue tracking with trends, source breakdowns, inline editing, and currency-separated totals (mixed currencies are never summed).
- PDF/Excel/CSV report generation and downloads without external services; weekly/monthly saved schedules with an in-process hourly runner.
- Consent-based collaboration between Creators and Agency/Marketing Team workspaces with server-side permission gating and revocation.
- In-app notifications and a topbar notification menu with read-state management.

## Milestone 2 — Integrations and discovery

- OAuth 2.0 connectors for YouTube, Instagram Graph API via Facebook Login for Business, Facebook Pages, X (PKCE), and LinkedIn with hashed one-time `state`, encrypted token storage, and manual sync.
- Public YouTube Creator Discovery with tracking and timestamped snapshots distinct from OAuth analytics.
- Content, audience, and growth analytics with per-metric availability metadata; unavailable metrics are shown as N/A, never fabricated.

## Milestone 1 — Foundation

- FastAPI/SQLAlchemy backend with JWT auth, role-based access control (Creator, Agency, Marketing Team, Administrator), Fernet token encryption, Alembic migrations, and a React/Vite workspace shell with audit logging and admin user management.
