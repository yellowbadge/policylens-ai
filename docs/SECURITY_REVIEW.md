# Security review — 2026-12-13

A point-in-time review against the P0–P2 checklist below. Re-run this
checklist periodically (or after any infra change) rather than treating it
as done once — see "Repeatability" at the bottom.

## P0 — Secrets and git history

**Scan.** `gitleaks` (v8.30.1, default ruleset) against every commit on
every branch and tag (`git log --all`, both `main` and
`supabase-migration`, 51 of 52 commits — the one not scanned is unreachable
from any ref and holds no history of its own). **0 leaks found.**

Also checked manually:

- `.env`/`.env.local` files exist locally but are gitignored at the right
  scope (root `.gitignore` for `backend/.env`, `frontend/.gitignore` for
  `frontend/.env*.local`). Only `backend/.env.example` is tracked, and it
  contains placeholders/blanks only, no real values.
- No filenames matching secret/credential/key patterns are tracked
  (checked for `*secret*`, `*credential*`, `*.pem`, `*.key`, service-account
  JSON, `id_rsa`, etc.).
- `render.yaml` has no literal secret values — `DATABASE_URL`/`REDIS_URL`
  are wired via `fromDatabase`/`fromService`, `JWT_SECRET`/`ADMIN_API_KEY`
  via `generateValue: true`, everything else via `sync: false` (prompted
  for in Render's dashboard, never written to the repo).
- Frontend only reads `NEXT_PUBLIC_API_URL` client-side (the API's public
  base URL — not a secret). No server-only env var is referenced from
  client code. `productionBrowserSourceMaps` is unset (defaults off), so no
  source maps are shipped publicly.
- No Jupyter notebooks in the repo. `test-documents/` (real/sample policy
  PDFs) is gitignored and confirmed untracked.

**Fixed (2026-12-14):** GitHub secret scanning and push protection were
disabled on this now-public repo; both are now enabled via the API
(confirmed: `security_and_analysis.secret_scanning.status: enabled`,
`secret_scanning_push_protection.status: enabled`).

## P0 — Real credential found

**Yes.** During this session (2026-12-11), the production Render Postgres
connection string (including its password) was pasted directly into this
conversation to run a one-off row-count check ahead of the Supabase
migration. It was used once, in a single local shell command, and was
never written to any file in this repo, committed, or otherwise logged —
but it is sitting in this conversation's transcript in plain text, which is
more exposure than intended.

**Action needed from you:** rotate that database's password in Render
(Dashboard → `policylens-db` → the connection settings) — I flagged this
once already at the time, repeating it here as the formal record. I can't
do this myself (it's a credential-management action in a third-party
dashboard).

## P1 — Dependencies and static analysis

**Frontend** (`npm audit`): `cross-spawn` (critical), `minimatch`
(moderate), `ts-morph`/`@ts-morph/common`/`shadcn` (moderate) — all
transitive dependencies of the `shadcn` CLI (a dev-time component
generator, invoked manually via `npx shadcn add ...`), which was listed
under `dependencies` instead of `devDependencies`. **Fixed:** moved
`shadcn` to `devDependencies`; `npm audit --omit=dev` now reports **0
vulnerabilities** in the production dependency graph.

**Backend** (`pip-audit` against `requirements.txt`, 91 packages): only
`filelock==4.2.10` flagged (30 known CVEs, fixed in 4.3.0+). **Fixed:**
bumped to `4.5.3` (its only consumer, `huggingface_hub`, requires just
`>=3.10.0`, so this is compatible).

**Fixed (2026-12-14):** Dependabot alerts and security updates were
disabled; both are now enabled via the API.

**Added:** a `dependency-audit` job in CI (`npm audit --omit=dev
--audit-level=high` + `pip-audit`) so a newly-introduced vulnerable
dependency fails the build instead of going unnoticed.

## P1 — GitHub Actions and releases

- One workflow, `.github/workflows/ci.yml`. No deploy-via-Actions workflow
  exists — Render and Vercel deploy via their own auto-deploy hooks outside
  GitHub Actions, so there's no Actions-held deploy secret to isolate from
  fork PRs in the first place.
- The workflow never references `secrets.*` and triggers on `pull_request`
  (not `pull_request_target`), so a fork PR already runs with a read-only
  token and no access to repo secrets regardless of anything below.
- **Fixed:** added an explicit `permissions: contents: read` at the
  workflow level (previously relying on the default, which can be broader
  than read-only depending on the repo/org setting), and pinned every
  `actions/*` step to a full commit SHA (resolved via GitHub's API against
  each action's actual latest tag, not guessed) with a version comment.
- No releases have been published yet, so there's nothing to verify there.
- No `CODEOWNERS` file.

**Fixed (2026-12-14):** `main` had no branch protection at all — anyone
with write access could push directly to it or force-push/delete it, with
no required CI. Now protected: all four CI jobs (`frontend`, `backend`,
`migrations`, `dependency-audit`) must pass and be up to date with `main`
before a merge, force-pushes and deletion are blocked. No required review
count is set (not enforced via required_pull_request_reviews), since this
is currently a single-maintainer repo — revisit if that changes.

## P1 — App and data boundaries

- **Auth:** OTP-based (no passwords). Codes are SHA-256-hashed (salted
  with the email) before storage, single-use, invalidated on re-request,
  rate-limited per-email and per-IP via Redis. Admin API key comparison
  uses `secrets.compare_digest` (constant-time, not `!=`). Both
  `JWT_SECRET` and `ADMIN_API_KEY` ship obvious "change me" dev defaults
  that are documented as must-override before any real deployment (and
  `render.yaml` does override both via `generateValue: true`).
- **Authorization across accounts:** every policy/chat/simulation endpoint
  (`policies.py`, `chat.py`, `simulations.py`) scopes its query by
  `current_user.id` and returns the same 404 for "doesn't exist" and
  "exists but isn't yours" — checked for the IDOR/enumeration pattern
  explicitly; didn't find one.
- **Uploads:** content-type allowlist, a 25MB cap enforced server-side (not
  just in the UI), and `Path(filename).name` strips any path-traversal
  component from the uploaded filename before it's used as a storage key.
- **Logging:** no OTP codes, JWTs, or API keys found in any log statement.
  One low-severity nit: a Brevo delivery-failure log line includes the raw
  API error body, which in some failure modes could include the
  recipient's email address — not a secret, but worth knowing it's there.
- **Retention:** no explicit data-retention policy exists in the codebase
  one way or the other. Not a vulnerability by itself, but a gap worth a
  decision if/when the product handles more real user data.

## P2 — Repeatability

- This document is the record: findings, severity, and what's fixed vs.
  still needs your action, to diff against on the next pass.
- Dependency checks are now in CI (`dependency-audit` job, above) rather
  than a manual one-off.
- Secret scanning is better handled by GitHub's native feature (once
  enabled — see P0 above) than a bespoke Action in this workflow: it scans
  continuously and on every push with no third-party Action to trust or
  pin.
- `SECURITY.md` added, pointing at GitHub's private vulnerability
  reporting flow. **Fixed (2026-12-14):** that flow is now enabled
  (confirmed via API: `private-vulnerability-reporting` → `enabled: true`).

## Still needs your action

Every repo-settings toggle from this review (secret scanning, push
protection, Dependabot, branch protection on `main`, private vulnerability
reporting) is now enabled — see the "Fixed" notes above, all applied via
the GitHub API on 2026-12-14 and confirmed by reading each setting back.

The one item that still needs you specifically: **rotate the Render
database password** that was pasted into this chat session on
2026-12-11 (Dashboard → `policylens-db` → connection settings). That's a
third-party credential-management action I can't do on your behalf.
