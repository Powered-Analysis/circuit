# Deploy runbook — Fly.io staging

Copy-pasteable provisioning steps for the Circuit staging app. This is
**Nicky-run**: the engineer has no Fly credentials, so app creation and
secrets are a manual, one-time step tracked here rather than anywhere in
CI. Governing spec: `refs/circuit-prds/v1/technical_architecture_spec.md`
§ "Hosting and Deployment" and § "Required Secrets and Environment
Variables". The Fly org already exists (D-1, answered 2026-08-28).

## 1. One-time app creation

```bash
fly apps create circuit-staging --org <org>
```

Replace `<org>` with the Fly org slug (`fly orgs list` if you need to look
it up). If `circuit-staging` doesn't match the actual org's naming
convention, adjust the name here and in `fly.toml`'s `app` field together —
they must match.

```bash
fly scale count 1 -a circuit-staging
```

Pin the app to exactly one Machine. The spec mandates a single
`shared-cpu-1x` Machine with no HA in v1 (`technical_architecture_spec.md` §
"v1 Machine Specification"), and it's not just a cost choice here: Fly's
default first-deploy provisioning stands up 2 Machines for HA, and Circuit's
session store (`app/dispatcher/session_store.py`) is in-memory and
process-local, so a second Machine can receive a Stream B chat request for a
submission it never ran. Fly only creates Machines at the first deploy, so
this sets the target count rather than acting immediately — § 4's verify
step confirms exactly one came up.

## 2. Secrets

Set every secret the running app reads before the first deploy — the
container warms its Postgres connection pool at startup (`app/db/connection.py`)
and will fail to boot without `DATABASE_URL`.

```bash
fly secrets set DATABASE_URL='<supabase-postgres-connection-string>' -a circuit-staging
```

| Secret | Where the value comes from |
|---|---|
| `DATABASE_URL` | Supabase project → Settings → Database → Connection string — use the **Session pooler** string (host `...pooler.supabase.com`, port 5432) for the staging Supabase project. This is **not** the same reasoning `docs/team/ops.md` gives for CI's `DATABASE_URL` — that rule is about GitHub-hosted runners specifically lacking IPv6 egress, and doesn't transfer here: a Fly Machine gets its own dedicated IPv6 address and can reach an IPv6-only host fine, so Direct connection (port 5432, `db.<ref>.supabase.co`) isn't ruled out by IPv6 the way it is in CI. The reason to prefer Session pooler on Fly is connection *shape*: Circuit runs as one long-lived process that already owns its own connection pool (`asyncpg.create_pool(min_size=2, max_size=10)`), which is exactly what Supabase's Session pooler (and Direct connection) are for — a stable, dedicated backend per pooled connection. Supabase's Transaction pooler (port 6543) is aimed at the opposite shape, many short-lived stateless callers (e.g. serverless functions) with no connection pooling of their own; Circuit doesn't have that shape, so switching to it would only add the statement-cache and session-GUC caveats fixed in #251 for no actual benefit. The app is safe under the transaction pooler as of #251 as a fallback, but Session pooler remains the default recommendation. Required — the app calls `asyncpg.create_pool` on startup and won't boot without it. |

Provision (or upgrade) the schema against that same database, with
`DATABASE_URL` set in your own shell to the value above:

```bash
psql "$DATABASE_URL" -f backend/app/db/schema.sql
```

`get_pool()` only opens the connection pool at startup — it runs no DDL — so
the app boots clean without this step and the first *write* becomes the
first failure, surfacing much later as an `UndefinedTableError`. Run this
same command again on every later deploy that adds columns or tables:
`schema.sql` is idempotent and additive-only (`ALTER TABLE ... ADD COLUMN IF
NOT EXISTS`), so re-running it against an already-provisioned database is
safe and brings it up to date.

### 2a. Anthropic auth — two modes, pick one

Every context/critique/chat LLM call needs Anthropic credentials. The app
supports two auth modes and picks between them automatically at startup
(`app/llm_client.py`): if `ANTHROPIC_API_KEY` is set it uses the static key;
otherwise, if the federation env vars are present, it uses Workload Identity
Federation (WIF).

**Mode A — static API key (simplest).** One long-lived secret, same value
local dev uses:

```bash
fly secrets set ANTHROPIC_API_KEY='<anthropic-api-key>' -a circuit-staging
```

Value from Anthropic Console → API keys. This works today with no further
setup, but the key never expires and must be rotated by hand if leaked.

**Mode B — Workload Identity Federation (recommended).** No static secret
lives anywhere: the app mints a short-lived Fly OIDC token at runtime and
exchanges it for a minutes-long Anthropic token that auto-refreshes. A leak's
blast radius shrinks from "forever" to "minutes," and there is nothing to
rotate. Setup is a one-time Console step (yours) plus three `fly secrets`:

1. **Register the workload in the Claude Console** (needs org admin/owner):
   Settings → Workload identity → **Connect workload** → **Custom OIDC**. This
   guided flow creates three resources — a *federation issuer* (registers Fly
   as a trusted OIDC provider), a *service account* (the non-human identity the
   app acts as), and a *federation rule* (maps Fly's JWT claims → that service
   account). Fill in:
   - **Issuer URL** — Fly's OIDC issuer (the `iss` claim on the tokens Fly
     mints). Confirm the exact value from Fly's OIDC docs
     (https://fly.io/docs/security/openid-connect/) or by decoding a token
     minted from a Machine; do not guess it. JWKS source: `discovery`.
   - **Audience matcher** — either leave it unset, or set it to exactly
     `https://api.anthropic.com` to match this app's default
     `FLY_OIDC_AUDIENCE` (see step 3). If you choose a different audience,
     override `FLY_OIDC_AUDIENCE` in `fly.toml` to the same string.
   - **Subject (sub) claim** — set this to `<org>:<app>:*`, e.g.
     `circuit-296:circuit-staging:*`, **not** the exact `sub` string off a
     single decoded token. Fly's `sub` claim is `org:app:machine_name`, and
     `machine_name` is different on every deploy (each deploy creates a new
     Machine with a new name), so a rule pinned to one literal `sub` value
     stops matching the next time the app redeploys. The Console's Subject
     field is Anthropic's `subject_prefix` matcher, which natively supports a
     trailing `*` for a prefix match — see [Federation
     rules](https://platform.claude.com/docs/en/manage-claude/workload-identity-federation#federation-rules)
     — so no CEL condition is needed here.
   - Names for the service account and rule; leave the default
     `workspace:developer` scope.

   The wizard prints a rule ID (`fdrl_…`), a service account ID (`svac_…`), and
   your organization ID; note them (and your workspace ID, `wrkspc_…`, only if
   the rule spans more than one workspace).

2. **Set the federation IDs as `fly secrets`** — these are *identifiers*, not
   credentials (none of them authenticates on its own; the actual secret is the
   short-lived JWT minted inside the Machine), but keeping them out of the
   committed `fly.toml` is tidier:

   ```bash
   fly secrets set \
     ANTHROPIC_FEDERATION_RULE_ID='fdrl_…' \
     ANTHROPIC_ORGANIZATION_ID='<org-uuid>' \
     ANTHROPIC_SERVICE_ACCOUNT_ID='svac_…' \
     -a circuit-staging
   # Only if the federation rule covers more than one workspace:
   fly secrets set ANTHROPIC_WORKSPACE_ID='wrkspc_…' -a circuit-staging
   ```

3. **Non-secret WIF config lives in `fly.toml`'s `[env]`** already — no action
   needed: `ANTHROPIC_IDENTITY_TOKEN_FILE` (where the app writes the minted Fly
   JWT for the SDK to read) and `FLY_OIDC_AUDIENCE` (the audience from step 1).

4. **Do NOT set `ANTHROPIC_API_KEY` in this mode.** A set `ANTHROPIC_API_KEY`
   — even an empty string — outranks federation in the SDK's credential
   precedence and silently shadows it. If you previously ran Mode A, unset it:
   `fly secrets unset ANTHROPIC_API_KEY -a circuit-staging`.

No token refresher to run separately: the app keeps the Fly OIDC token file
fresh from an in-app background task (`app/fly_oidc.py`) that mints a new JWT
every few minutes over the Machine's `/.fly/api` socket — WIF treats each
identity token as single-use, so it must always be a fresh one. On any host
without that socket (local dev, CI) the task is a no-op.

To confirm which credential won after deploy, the federated exchanges show up
on the Console's Workload identity → history tab; a successful run there means
the JWT → Anthropic-token exchange is working.

### 2b. Supabase keys

These are read at runtime and must be set before deploy: auth token
verification (PRD 1) uses `SUPABASE_URL` + `SUPABASE_PUBLISHABLE_KEY`, and
attachment Storage uploads (PRD 9a) use `SUPABASE_URL` + `SUPABASE_SECRET_KEY`.
If they're unset, auth fails closed and attachment uploads silently no-op
(`submission_attachments.storage_url` stays NULL) — no error is surfaced.

```bash
fly secrets set SUPABASE_URL='<supabase-project-url>' -a circuit-staging
fly secrets set SUPABASE_PUBLISHABLE_KEY='<sb_publishable_…>' -a circuit-staging
fly secrets set SUPABASE_SECRET_KEY='<sb_secret_…>' -a circuit-staging
```

Values from Supabase project → Settings → API keys. These are the current,
non-legacy key types (https://supabase.com/docs/guides/getting-started/api-keys):
the **publishable** key (`sb_publishable_…`, client-side, replaces the legacy
`anon` key) and the **secret** key (`sb_secret_…`, server-side, replaces the
legacy `service_role` key; it also rejects browser `User-Agent`s).

Attachment uploads land in a Storage bucket named by `SUPABASE_STORAGE_BUCKET`
(defaults to `submission-attachments`; only set it to use a different name).
Create that bucket in the Supabase project's Storage first — uploads to a
missing bucket fail and leave `storage_url` NULL:

```bash
fly secrets set SUPABASE_STORAGE_BUCKET='submission-attachments' -a circuit-staging  # optional; matches the default
```

Pre-rendered report HTML (the permalink recovery copy, PRD 9b) lands in a
**second** bucket named by `SUPABASE_REPORTS_BUCKET` (defaults to `reports`).
Create it too — the report write is best-effort and never fails a review, so a
missing bucket silently 404s every report permalink (`GET /r/<request_id>`)
with no runtime error:

```bash
fly secrets set SUPABASE_REPORTS_BUCKET='reports' -a circuit-staging  # optional; matches the default
```

`GIT_SHA` is **not** a secret — it's supplied at build time via
`deploy.yml`'s `flyctl deploy --build-arg GIT_SHA=${{ github.sha }}`, not
through `fly secrets`.

### 2c. Frontend Auth build args

The SPA sign-in screen (`frontend/src/auth/`) needs `VITE_SUPABASE_URL` and
`VITE_SUPABASE_PUBLISHABLE_KEY` — the same project URL and publishable key as
§ 2b, just re-supplied under a `VITE_` prefix. Vite inlines these into the JS
bundle at build time (`import.meta.env`), so they can't be Fly secrets (those
only exist inside the running container, after the image is already built) —
they're **GitHub Actions secrets** instead, threaded through as Docker build
args by `deploy.yml` and consumed by the `frontend` stage in `Dockerfile`:

```bash
gh secret set VITE_SUPABASE_URL -R Powered-Analysis/circuit
gh secret set VITE_SUPABASE_PUBLISHABLE_KEY -R Powered-Analysis/circuit
```

Use the same values as § 2b's `SUPABASE_URL`/`SUPABASE_PUBLISHABLE_KEY`. If
left unset, the build still succeeds (Vite bakes in empty strings) and the
deployed SPA falls back to `supabase` being `null` in `frontend/src/lib/supabase.ts` — sign-in reports "not configured" instead of erroring.

### 2d. Google OAuth provider

The SPA sign-in screen (`frontend/src/auth/`) offers Google sign-in via
Supabase Auth (`supabase.auth.signInWithOAuth({ provider: 'google' })` in
`AuthProvider.tsx`). This is separate from § 2c's build args — it's
configuration on the Supabase project itself, not the frontend build:

1. **Google Cloud Console** (OAuth 2.0 Client ID, Web application type):
   under "Authorized redirect URIs", add the staging Supabase project's
   callback URL:

   ```
   https://<staging-project-ref>.supabase.co/auth/v1/callback
   ```

2. **Supabase dashboard, staging project** → Authentication → Providers →
   Google: enable it and paste in that Client ID and Client Secret.

3. **Supabase dashboard, staging project** → Authentication → URL
   Configuration: set **Site URL** to `https://circuit-staging.fly.dev` and
   add it to **Redirect URLs**.

This Google Cloud OAuth client is separate from production's
(`deploy-runbook-prod.md` § 2c) — each Supabase project needs its own
redirect URI registered, though the same Google Cloud project can hold both
clients. Skipping this doesn't break the build or the `/health` check, but
"Sign in with Google" will fail or redirect to the wrong place.

**Publishing status can stay "Testing."** Google exempts OAuth clients that
request only the basic identity scopes (`openid`, `email`, `profile`) from the
Testing-mode restrictions entirely — no 100-user cap, no test-user allowlist,
no 7-day token expiry, no "unverified app" warning. Supabase's default
`signInWithOAuth({ provider: 'google' })` (what `AuthProvider.tsx` calls)
requests exactly that scope set, so any Google account can sign in as-is.
This exemption evaporates the moment this OAuth client's scopes grow beyond
identity — adding a Calendar/Gmail/Drive/etc. scope here puts it back under
the 100-test-user Testing cap, at which point Publishing (or a separate
OAuth client for that integration, so login stays unaffected) becomes
necessary.

## 3. CI token

`deploy.yml` needs a Fly deploy token as a GitHub Actions secret to run:

```bash
fly tokens create deploy -a circuit-staging
```

Add the printed token as the `FLY_API_TOKEN` secret on the `circuit` repo
(Settings → Secrets and variables → Actions).

## 4. Deploy and verify

Trigger the first deploy manually (don't wait on a push to `main`):

```bash
gh workflow run deploy.yml
```

or push to `main` once `deploy.yml` is merged — it deploys automatically
on every push to `main` in addition to manual dispatch.

Once the run completes, confirm the app booted:

```bash
curl -s https://circuit-staging.fly.dev/health
fly status -a circuit-staging
```

Expect `{"status":"ok"}` from the health check, and exactly one Machine
listed as `started` in `fly status` — see § 1's `fly scale count 1`; more
than one means the session store's single-Machine assumption no longer
holds — run `fly scale count 1 -a circuit-staging` to drop back to one. If
it doesn't respond, `fly logs -a circuit-staging`
is the first place to look — a missing `DATABASE_URL` will show up there as
a pool-creation failure at startup. In WIF mode, the same logs show whether
the Fly OIDC refresher started (`Minted initial Fly OIDC identity token…`) or
no-op'd (`Anthropic WIF not configured…` / `Fly socket … absent`).
