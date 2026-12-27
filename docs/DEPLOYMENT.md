# Phase 12 deployment plan and verification

The OAuth preflight below supersedes earlier deployment estimates. On 27 December
2026 the public backend advertised an authorization server that returned 404.
The local release candidate was tested with a separate PostgreSQL 16 cluster.
Production settings, the deployed commit and the frontend origin still need
confirmation in Render. This preflight made no production changes.

## Provider review

| Option | Current published limits | Fit for Twiggy Genie |
|---|---|---|
| Render Free web service + Render Free Postgres | The web process sleeps after 15 minutes without inbound traffic and takes about a minute to wake. Free Postgres expires 30 days after creation. | Reject for the required end date: a database started on 26 December expires before 31 January. |
| Railway Free | $0/month, no card, $5 monthly usage. Containers and databases sleep when idle and wake on requests/connections. Services stop after the monthly credit is exhausted. | Could serve a low-traffic demo with cold starts, but the combined app and Postgres usage is capped and has no uptime guarantee. It cannot promise availability through 31 January. |
| Render Static Site + Render Free web service + Neon Free Postgres | Static site is on a global CDN. The API sleeps after 15 idle minutes. Neon Free is permanent at $0, with 100 compute-hours and 5 GB public transfer per project each month, 1 GB database storage, and scale-to-zero after five idle minutes. Quota exhaustion suspends database compute until reset or upgrade. | **Recommended no-cost candidate** if “available” means reachable on demand and cold starts/quota suspension are acceptable. Keep API and Neon in Singapore; the frontend is global. No SLA. |
| Render Static Site + Render Starter web service + Render paid Postgres | Web service starts at $7/month; Postgres compute starts at $6/month plus $0.30/GB-month provisioned storage. Paid web services do not spin down; paid Postgres does not expire after 30 days. | **Recommended for stronger continuity**, subject to explicit spending approval. A 36-day window is roughly $16 USD at minimum list rates plus tax/usage. No platform SLA at these entry tiers. |

Sources: [Render free services](https://render.com/docs/free), [Render regions](https://render.com/docs/regions), [Render API/SSE support](https://render.com/hosting/apis), [Render web pricing](https://render.com/hosting/web-apps), [Render Postgres pricing and expiry](https://render.com/hosting/postgresql), [Railway Free plan](https://docs.railway.com/pricing/free-plan), and [Neon plans and quotas](https://neon.com/docs/introduction/plans).

Render supports FastAPI web services, HTTPS termination, SSE responses and
Streamable HTTP over its HTTP ingress. Render documents an HTTP response ceiling
of 100 minutes. Twiggy's LLM turn limit is 120 seconds, and the browser reconnects
to order tracking with `Last-Event-ID`. Those are compatible on paper; public
MCP, SSE and CORS behaviour still require a live smoke test.

### Recommendation

Use Render for the static frontend and FastAPI API, with Neon Postgres in
Singapore, if a strict $0 limit matters more than cold starts and a firm uptime
commitment. If availability without idle sleep is required, use Render's paid
Starter API and paid Postgres; confirm the estimate and authorize it first. Do
not create a service or database until the user selects the option and supplies
or authorizes the necessary account access.

Render Free and Neon Free are not a promise of continuous uptime. Free quota
limits, maintenance, provider policy changes and account eligibility can make
the service unavailable. Render's own documentation labels Free services for
testing/hobby use, not production.

## Production environment

Set secrets in the backend host's secret/environment-variable UI, never in the
frontend build or Git. Required values:

```text
APP_ENV=production
DATABASE_URL=<PostgreSQL connection string>
JWT_SECRET=<unique output of secrets.token_urlsafe(48)>
GROQ_API_KEY=<server-side Groq key>
GROQ_MODEL=openai/gpt-oss-120b,openai/gpt-oss-20b,qwen/qwen3.8-27b
FRONTEND_URL=https://<static-site-host>
CORS_ORIGINS=https://<static-site-host>
MCP_PUBLIC_URL=https://<api-host>/mcp
MCP_INTERNAL_URL=http://127.0.0.1:<port>/mcp
FORWARDED_ALLOW_IPS=<verified platform ingress IPs/CIDRs>
```

The example `MCP_INTERNAL_URL` is illustrative: use the host's documented
service URL and port. Do not use `FORWARDED_ALLOW_IPS=*` unless the platform
proves the application process cannot receive any direct client connection and
the ingress sanitizes forwarded headers. Uvicorn trusts that list for the client
IP used by IP-based abuse limits. `CORS_ORIGINS` must be the exact frontend
origin, with no path or trailing slash. The frontend build argument
`VITE_API_BASE_URL` is public and should contain only the HTTPS API base URL.

Production startup fails if the database is not PostgreSQL, the JWT secret is
weak/default, Groq configuration is missing, the public URLs are not HTTPS, the
frontend origin is absent from CORS, or proxy trust is not configured.

## OAuth MCP deployment

No additional OAuth secret is required: the authorization server stores opaque
codes and tokens as hashes and uses the existing Twiggy account login. The
following existing variables are authoritative:

- `MCP_PUBLIC_URL` must be the exact public HTTPS resource URL ending in `/mcp`.
- `FRONTEND_URL` must be the exact HTTPS frontend origin used for the consent
  page redirect.
- `CORS_ORIGINS` must include the frontend origin so the consent page can call
  the API.

### Release procedure

1. In **both** Render services check Settings → Repository, Branch and
   Auto-Deploy. This checkout tracks `fresh/main` (Twiggy-Genie). The
   `origin` remote uses a different spelling (Twiggie-genie). The GitHub API
   resolved both URLs to repository ID 1507786185 during preflight. Its public
   main commit was `b632c9d`, matching local HEAD. The cached `fresh/main` was
   stale. Verify the actual linked repository before pushing. If deploying manually,
   set auto-deploy to Off before pushing. A push to a tracked branch can
   immediately start a release. See [Render deploys](https://render.com/docs/deploys).
2. Verify the Neon project, branch and a recovery point before upgrading.
   Keep the existing production DATABASE_URL, JWT_SECRET, Groq variables and
   verified FORWARDED_ALLOW_IPS private. Never set TEST_DATABASE_URL to Neon.
   Keep the existing catalogue. This migration requires no seed or reset.
3. Use the following backend values, replacing the frontend placeholder with
   the exact origin the user logs into. If PORT differs from Render's default,
   use the same actual port in MCP_INTERNAL_URL.

```dotenv
APP_ENV=production
FRONTEND_URL=https://<frontend-host>
CORS_ORIGINS=https://<frontend-host>
MCP_PUBLIC_URL=https://twiggy-genie-backend.onrender.com/mcp
MCP_INTERNAL_URL=http://127.0.0.1:10000/mcp
```

4. For the Docker web service, set root directory `backend`, Dockerfile
   `./Dockerfile`, context `.`, health path `/ready` and leave **Docker
   Command** empty. [Render runs the Dockerfile CMD](https://render.com/docs/docker)
   unless it is overridden. Here CMD runs `sh ./scripts/start.sh` which runs
   `alembic upgrade head` before Uvicorn and exits on failure. This repeats on
   each restart. For a native Python service use root `backend`, build command
   `pip install -r requirements.txt` and start command `sh ./scripts/start.sh`.
   A plain Uvicorn command skips the upgrade unless a separate migration step
   is configured. Use one migration runner during the release. There is no
   Render Blueprint in this checkout to establish the dashboard settings.
5. For the static frontend use root `frontend`, build `npm ci && npm run build`,
   publish directory `dist` and set
   `VITE_API_BASE_URL=https://twiggy-genie-backend.onrender.com` **at build time**.
   Under Redirects/Rewrites add `/*` → `/index.html` with action **Rewrite**.
   Direct loads of `/oauth/consent`, `/login` and `/integrations` must keep
   their path and query string. Add `X-Frame-Options: DENY` and
   `Referrer-Policy: no-referrer` for `/*` in static site Headers to protect
   the consent UI. The Docker frontend already uses an nginx SPA fallback and
   denies framing. See [Render rewrites](https://render.com/docs/redirects-rewrites).
6. After approval, stage the reviewed release including the untracked OAuth
   files, commit, and push to the verified branch. In Render select **Manual
   Deploy → Deploy latest commit** on the backend first. Confirm the SHA,
   the migration log from `5f3a9d2c1b7e` to `8c4f1e2a9b6d` on first upgrade
   and healthy startup. If a service shell is available, `alembic current`
   should show `8c4f1e2a9b6d (head)`. Stop on migration failure or a different
   head. Deploy the frontend at the same SHA. Avoid granting new connections
   until both versions are serving.

### Git commands for this release

Run these only after release approval. Use PowerShell at the repository root.
The first block reviews the working tree and stages only the listed release
files. Check for any intervening changes before running it.

```powershell
git status --short --branch
git fetch fresh main
git log --oneline --left-right fresh/main...HEAD
git diff --check
git add -- .env.example ARCHITECTURE.md README.md docker-compose.yml docs/API_CONTRACT.md docs/DEPLOYMENT.md docs/PROGRESS.md docs/TESTING.md
git add -- backend/alembic/versions/20261227_8c4f1e2a9b6d_oauth_server.py backend/app/api/router.py backend/app/api/routes/integrations.py backend/app/api/routes/oauth.py
git add -- backend/app/core/config.py backend/app/core/middleware.py backend/app/core/rate_limit.py backend/app/main.py backend/app/mcp_server/auth.py backend/app/mcp_server/server.py
git add -- backend/app/models/__init__.py backend/app/models/user.py backend/app/models/oauth.py backend/app/schemas/integrations.py backend/app/schemas/oauth.py
git add -- backend/app/services/mcp_access_service.py backend/app/services/oauth_service.py backend/app/services/recommendation_service.py
git add -- backend/tests/e2e_server.py backend/tests/integration/test_mcp_integrations.py backend/tests/integration/test_migrations.py backend/tests/integration/test_oauth.py backend/tests/integration/test_recommendations.py backend/tests/security/test_auth_security.py backend/tests/security/test_production_config.py
git add -- backend/tests/unit/test_config.py
git add -- frontend/e2e/integrations.spec.ts frontend/e2e/oauth.spec.ts frontend/src/api/integrations.ts frontend/src/features/home/ContextSuggestions.tsx frontend/src/pages/IntegrationsPage.tsx frontend/src/pages/OAuthConsentPage.tsx frontend/src/pages/ProfilePage.tsx frontend/src/routes.tsx frontend/tests/genie/voice.test.tsx
git diff --cached --check
git diff --cached --stat
git diff --cached
```

Stop if the remote has commits absent locally or the staged diff contains
unrelated files, credentials or test databases. After review, if the verified
Render branch is `fresh/main` and you are on local `main`, run

```powershell
git commit -m "feat: secure per-user MCP OAuth and verify Codex authorization"
git push fresh HEAD:main
git rev-parse HEAD
```

Wait for CI to pass and compare this SHA with both Render deploys. For an
application rollback, restore the previous images and leave the additive
tables intact. Downgrading this migration discards OAuth credentials.

### Post-deployment checks

```powershell
$apiOrigin = 'https://twiggy-genie-backend.onrender.com'
Invoke-RestMethod "$apiOrigin/ready"
Invoke-RestMethod "$apiOrigin/.well-known/oauth-authorization-server"
Invoke-RestMethod "$apiOrigin/.well-known/oauth-protected-resource/mcp"
curl.exe -i "$apiOrigin/mcp"
```

Expect ready, both documents with HTTP 200, the exact HTTPS issuer and
resource above, S256, and endpoints `/authorize`, `/token`, `/register`
and `/revoke`. An unauthenticated `/mcp` must return 401 with a Bearer
challenge pointing to the protected-resource document. A 404 at discovery
means check the deployed SHA, service host, start command and route mapping.
Token copying cannot repair missing metadata.

Open `/oauth/consent` directly in a signed-out browser. Expect the login page.
After both services are ready, use a dedicated test account with a recognizable
budget, check that browser API requests use the expected origin and that there
are no blocked CORS requests, then test with the [Codex CLI](https://developers.openai.com/codex/mcp/).

```powershell
codex mcp add twiggy-genie --url https://twiggy-genie-backend.onrender.com/mcp
# Only if add did not already complete authorization, or to reconnect
codex mcp login twiggy-genie
```

If auto-launch fails, open the URL printed by the CLI on the same machine.
Sign in, verify the account, callback destination and scopes, then approve.
Keep the terminal open for the local callback. In a new Codex session, use
`/mcp` to inspect discovery and ask for `view_cart` only. Check the budget
against the account. Revoke the grant under Profile → AI Integrations and
repeat the read. Expect authentication to be required. A second test account
must retain its own cart and grant. Denial must return access_denied without
issuing a code. Check logs for unexpected 5xx responses. Keep authorization
URLs and credentials out of screenshots and logs. Verify other clients
individually before claiming compatibility.

## Neon setup

FastAPI and Alembic share the same SQLAlchemy settings. The backend accepts
a PostgreSQL URL and selects psycopg 3. Use TLS and keep `DATABASE_URL` in
the root `.env.local` or the backend host's secret store. The root
`.env.local` takes precedence over `.env`, and process variables override
both. Keep database credentials out of the frontend.

The root `neon.ts` configures the Neon CLI. It directs environment pulls to
`.env.local` and keeps the seven-day expiry for new non-default branches.
The app continues to use its existing FastAPI authentication and `/mcp`
server. The Neon MCP server installed for Codex is a separate development tool.

For a new checkout, follow [Neon's setup guide](https://neon.com/get-started/prompt.md)
to install and sign in to the CLI. If the backend already has a working
`DATABASE_URL`, these PowerShell commands link a verified branch without
overwriting environment variables. Run them from the repository root.

```powershell
npm ci
$orgId = Read-Host "Neon organization ID"
$projectId = Read-Host "Neon project ID"
$branchId = Read-Host "Neon branch ID"
neon link --org-id $orgId --project-id $projectId --branch $branchId --no-env-pull
```

The local `.neon` file records the organization, project and branch. Git
ignores it and the environment files. Keep test databases isolated from the
linked branch, especially for tests that drop tables or run downgrades.

## Safe database release procedure

1. Verify the provider project, region, database name and connection target.
2. Take and confirm a provider snapshot/backup. Never point a migration command
   at an existing database until the operator has checked its identity.
3. Keep a single backend instance during migration and checkout operations.
   Do not use `--allow-production` for a dry run against an unknown target.
4. Run `alembic upgrade head`, then `alembic check`.
5. Compare `alembic current` with the repository head. Inspect constraints,
   indexes and immutable-order triggers before seeding.
6. Fetch/prepare the licensed source data through the repository scripts, run
   `seed_database.py --dry-run --allow-production`, inspect counts and IDs, then
   run the actual seed once. Run it a second time; the second report must be
   zero inserted, zero updated. The seed updates dataset fields by their official
   primary IDs and does not delete records, users, carts or orders.
7. Run API/MCP smoke tests with a fresh evaluation identity. Never run a test
   order against a real payment system; Twiggy's orders are simulated.

The processed dataset is intentionally absent from Git and Docker images
because the source has no redistribution licence. The person operating the
release must make the verified source available to the one-off seeding command.

## Verification gates

| Gate | Evidence required | Status |
|---|---|---|
| Local SQLite, backend/frontend suites | Actual command output and exit codes | 1,947 backend tests, 140 frontend unit tests and 9 focused browser tests passed. Local Codex CLI discovery and revocation passed. |
| Neon PostgreSQL | Verify project and branch, Alembic state, catalogue and schema | Earlier checks predate the OAuth migration. The new revision has not been applied to production during preflight. |
| PostgreSQL migration and concurrency tests | Isolated disposable test database | 34 focused checks passed on PostgreSQL 16. Full PostgreSQL suite remains open. |
| Docker images and Compose health/startup | Both image builds and a Compose up/health check | Blocked: Docker Desktop engine is not running/accessible |
| Groq configured model and tool calls | Real provider response using the owner's credential | Backend key and model preserved. The Neon checks did not call Groq. |
| Public repo and creation date | GitHub API/repository page, checked against the official rules | Main commit and repository ID verified. Competition eligibility was outside this preflight. |
| Public deployment and browser walkthrough | HTTPS URL, incognito UI test, API/eval-token checks and MCP client smoke | Backend ready and protected metadata live. Authorization-server discovery returned 404. Frontend origin, active service configuration and release verification remain open. |

The challenge rules currently say to create a fresh repository after the brief
unlocks on 21 December 2026, submit by 26 December at 11:59 PM IST, and keep the
live link through 31 January. Local commit history begins 23 December 2026 at
03:21 IST and is intact; do not rebase, backdate or replace it. The repository's
GitHub creation timestamp and public visibility cannot be established offline.
See the [official rules](https://acciojob.com/aiopen/rules).

## Commands after an approved deployment

From the repository root, use an actual Streamable HTTP MCP client against the
API URL:

```powershell
cd backend
.\.venv\Scripts\python.exe scripts\mcp_smoke.py https://<api-host>
```

The script checks unauthenticated rejection, the exact eval-token response,
MCP initialization/tool discovery, all eight required tools, preview, one-use
confirmation, placement, tracking and cancellation. It creates one disposable
evaluation user and a simulated order, then cancels that order. Browser tests
must separately verify a fresh registration, preferences, restaurant search,
Genie editing/confirmation, tracking, CORS and responsive layouts.

Do not report a URL or production check as verified until those commands and
browser steps have actually completed against the live deployment.
