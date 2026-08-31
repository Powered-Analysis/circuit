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

## 2. Secrets

Set every secret the running app reads before the first deploy — the
container warms its Postgres connection pool at startup (`app/db/connection.py`)
and will fail to boot without `DATABASE_URL`.

```bash
fly secrets set DATABASE_URL='<supabase-postgres-connection-string>' -a circuit-staging
fly secrets set ANTHROPIC_API_KEY='<anthropic-api-key>' -a circuit-staging
```

| Secret | Where the value comes from |
|---|---|
| `DATABASE_URL` | Supabase project → Settings → Database → Connection string (the pooled/session connection string for the staging Supabase project). Required — the app calls `asyncpg.create_pool` on startup and won't boot without it. |
| `ANTHROPIC_API_KEY` | Anthropic Console → API keys. Used for every context/critique/chat LLM call. |

The following are declared in `app/config.py` for the forward-looking
Supabase auth/storage integration (PRD 1) but **nothing in the runtime
reads them yet** — do not block the first deploy on sourcing these; set
them once that work lands:

```bash
fly secrets set SUPABASE_URL='<supabase-project-url>' -a circuit-staging
fly secrets set SUPABASE_ANON_KEY='<supabase-anon-key>' -a circuit-staging
fly secrets set SUPABASE_SERVICE_ROLE_KEY='<supabase-service-role-key>' -a circuit-staging
```

`GIT_SHA` is **not** a secret — it's supplied at build time via
`deploy.yml`'s `flyctl deploy --build-arg GIT_SHA=${{ github.sha }}`, not
through `fly secrets`.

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
```

Expect `{"status":"ok"}`. If it doesn't respond, `fly logs -a circuit-staging`
is the first place to look — a missing `DATABASE_URL` will show up there as
a pool-creation failure at startup.
