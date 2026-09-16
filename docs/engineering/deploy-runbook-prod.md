# Deploy runbook — Fly.io production

Copy-pasteable provisioning steps for the Circuit **production** app,
`circuit-app`, serving `beta.getcircuit.app`. This is **Nicky-run**, for the
same reason `deploy-runbook.md` (staging) is: the engineer has no Fly
credentials. Governing spec:
`refs/circuit-prds/v1/technical_architecture_spec.md` § "Hosting and
Deployment" and § "Required Secrets and Environment Variables".

`getcircuit.app` / `www.getcircuit.app` are the separate Framer marketing
landing page, not this app — `circuit-app` lives at the `beta` subdomain so
the two can be deployed and DNS-managed independently.

Unlike staging, `circuit-app` is **already provisioned** — Nicky pre-created
it before C15 (#25, decision D-7): shared IPv4 `66.241.125.121`, dedicated
IPv6 `2a09:8280:1::17e:fffd:0`. Registrar DNS for `beta.getcircuit.app` (`A`
to the shared IPv4, `AAAA` to the dedicated IPv6, per `fly certs add`'s
recommended setup) and the Fly cert for that hostname are provisioned
separately — see § 0. So there is no `fly apps create` step here — everything
below is what's left: the `beta` cert/DNS, pinning the Machine count,
secrets, and the first deploy.

## 0. DNS and cert for `beta.getcircuit.app`

```bash
fly certs add beta.getcircuit.app -a circuit-app
```

This prints the DNS records to add at the registrar — currently:

```
A    beta.getcircuit.app → 66.241.125.121
AAAA beta.getcircuit.app → 2a09:8280:1::17e:fffd:0
```

Add both records, then poll until the cert validates:

```bash
fly certs check beta.getcircuit.app -a circuit-app
```

`getcircuit.app` / `www.getcircuit.app` DNS and any Fly certs for those
hostnames belong to the Framer landing page, not `circuit-app` — don't point
them at Fly, and remove any stale Fly certs for them
(`fly certs remove getcircuit.app -a circuit-app`, same for `www`) once the
landing page is live there.

## 1. Pin the Machine count

Unlike staging (`deploy-runbook.md` § 1), `circuit-app` has never been
deployed yet, so `fly scale count 1 -a circuit-app` has nothing to scale —
it reads existing Machine config to know the process group, and errors with
"No machines configured for this app" when none exist. There's nothing to
run in this section by itself; instead, the first deploy in § 4 passes
`--ha=false`, which is Fly's flag for forcing a single Machine on an app's
very first deploy rather than the default 2-Machine HA provisioning.

Same reasoning as staging: Circuit's session store
(`app/dispatcher/session_store.py`) is in-memory and process-local, so a
second Machine can receive a Stream B chat request for a submission it never
ran. After the first deploy, confirm the count actually landed at 1 with
`fly status -a circuit-app` (see § 5); if it's ever more than 1 on a later
deploy, `fly scale count 1 -a circuit-app` works fine at that point, since a
Machine now exists to read config from.

## 2. A dedicated production Supabase project

Production needs its **own** Supabase project — not `circuit-staging`'s and
not the CI-only `circuit-ci` project (#70) — for the same isolation reason
#70 gave for keeping those two apart: real user accounts and submissions
must never mix with staging demo data or agent-run test writes. If it
doesn't exist yet, create it now the same way the staging and CI projects
were created.

Set `DATABASE_URL` before the first deploy — the container warms its
Postgres pool at startup and won't boot without it:

```bash
fly secrets set DATABASE_URL='<prod-supabase-postgres-connection-string>' -a circuit-app
```

| Secret | Where the value comes from |
|---|---|
| `DATABASE_URL` | The **production** Supabase project → Settings → Database → Connection string — use the Session pooler string (host `...pooler.supabase.com`, port 5432), same reasoning as `deploy-runbook.md` § 2: Circuit is one long-lived process with its own connection pool, not a burst of short-lived stateless callers. |

Apply the schema to that same database before the first deploy:

```bash
psql "$DATABASE_URL" -f backend/app/db/schema.sql
```

`schema.sql` is idempotent and additive-only — safe to re-run on every later
deploy that adds columns or tables, same as staging.

### 2a. Anthropic auth — two modes, pick one

Same two modes as staging (`deploy-runbook.md` § 2a). Repeat whichever one
you chose there, targeting `-a circuit-app` instead of `-a circuit-staging`:

**Mode A — static API key:**

```bash
fly secrets set ANTHROPIC_API_KEY='<anthropic-api-key>' -a circuit-app
```

**Mode B — Workload Identity Federation:** if staging already has a
federation rule, its Subject (`sub`) claim matcher is scoped to
`<org>:circuit-staging:*` and will **not** match tokens minted by
`circuit-app` — Fly's `sub` claim is `org:app:machine_name`, so a rule
pinned to one app doesn't cover a different one. In the Claude Console
(Settings → Workload identity), either add a second federation rule scoped
to `<org>:circuit-app:*`, or widen the existing rule's subject prefix to
`<org>:*` to cover every app in the org. Then:

```bash
fly secrets set \
  ANTHROPIC_FEDERATION_RULE_ID='fdrl_…' \
  ANTHROPIC_ORGANIZATION_ID='<org-uuid>' \
  ANTHROPIC_SERVICE_ACCOUNT_ID='svac_…' \
  -a circuit-app
# Only if the federation rule covers more than one workspace:
fly secrets set ANTHROPIC_WORKSPACE_ID='wrkspc_…' -a circuit-app
```

Do **not** set `ANTHROPIC_API_KEY` in this mode — see `deploy-runbook.md`
§ 2a step 4 for why (a set `ANTHROPIC_API_KEY`, even empty, outranks
federation and silently shadows it).

### 2b. Supabase keys

```bash
fly secrets set SUPABASE_URL='<prod-supabase-project-url>' -a circuit-app
fly secrets set SUPABASE_PUBLISHABLE_KEY='<sb_publishable_…>' -a circuit-app
fly secrets set SUPABASE_SECRET_KEY='<sb_secret_…>' -a circuit-app
```

Values from the **production** Supabase project → Settings → API keys — not
staging's. Create the same two Storage buckets in that project, for the same
reason as `deploy-runbook.md` § 2b: a missing bucket silently no-ops
attachment uploads and 404s report permalinks, with no runtime error.

```bash
fly secrets set SUPABASE_STORAGE_BUCKET='submission-attachments' -a circuit-app  # optional; matches the default
fly secrets set SUPABASE_REPORTS_BUCKET='reports' -a circuit-app  # optional; matches the default
```

### 2c. Google OAuth provider

The SPA sign-in screen (`frontend/src/auth/`) offers Google sign-in via
Supabase Auth (`supabase.auth.signInWithOAuth({ provider: 'google' })` in
`AuthProvider.tsx`). Because § 2 stands up a **new, separate** Supabase
project for production, none of `circuit-staging`'s Google OAuth
configuration carries over — this has to be set up fresh here.

1. **Google Cloud Console** (OAuth 2.0 Client ID, Web application type — reuse
   staging's client or create a new one): under "Authorized redirect URIs",
   add the **production** Supabase project's callback URL:

   ```
   https://<prod-project-ref>.supabase.co/auth/v1/callback
   ```

2. **Supabase dashboard, production project** → Authentication → Providers →
   Google: enable it and paste in that Client ID and Client Secret.

3. **Supabase dashboard, production project** → Authentication → URL
   Configuration: set **Site URL** to `https://beta.getcircuit.app` and add it
   to **Redirect URLs**. Without this, a completed Google login redirects
   back to Supabase's default (or staging's) URL instead of production.

Skipping this doesn't break the build or the `/health` check — the SPA loads
fine and email/password sign-in may still work if configured, but clicking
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

## 3. CORS needs no change

`CORS_ALLOWED_ORIGINS` (`app/config.py`) already fails closed to
`https://beta.getcircuit.app` — the real production app origin. Nothing to
set here.

## 4. First deploy

This first deploy is a one-time manual bring-up, not routed through the
existing `.github/workflows/deploy.yml` — that workflow's `flyctl deploy`
targets `fly.toml` (`app = "circuit-staging"`) and reads staging's
`VITE_SUPABASE_*` GitHub Actions secrets, so running it as-is would rebuild
the frontend against staging's Supabase project and deploy it to staging,
not production. A dedicated `fly.prod.toml` now lives at the repo root —
identical Machine spec to `fly.toml` (the tech spec mandates the same v1
single-Machine, 512 MB, no-HA config for both environments), just
`app = "circuit-app"` — so the one-time deploy is:

```bash
flyctl deploy --config fly.prod.toml --remote-only --ha=false \
  --build-arg GIT_SHA="$(git rev-parse HEAD)" \
  --build-arg VITE_SUPABASE_URL='<prod-supabase-project-url>' \
  --build-arg VITE_SUPABASE_PUBLISHABLE_KEY='<prod-sb_publishable_…>'
```

`--ha=false` is what actually pins the Machine count to 1 on this first
deploy (see § 1) — without it, Fly's default first-deploy behavior stands up
2 Machines for HA, which Circuit's in-memory session store can't tolerate.

Run this from a checkout of the exact commit on `main` you want live in
production — `git rev-parse HEAD` records that commit as `GIT_SHA`, the same
value `app/version.py` stamps on every submission. Use the **production**
Supabase project's URL/publishable key here, not staging's: Vite inlines
these into the JS bundle at build time, so they must arrive as build args
rather than Fly secrets (see `deploy-runbook.md` § 2c for why).

**Automating this going forward is a separate, still-open decision.** C15's
closing comment (#25) already flagged whether production should auto-deploy
on every push to `main` (like staging does today) or stay on a manual /
`workflow_dispatch` trigger, and Nicky hasn't picked one yet. Resolving it
means adding or editing a `.github/workflows/*.yml`, which per the operating
agreement's "Workflow files are Nicky-applied" rule can't be pushed by the
engineer regardless of which way it's decided. This runbook only covers the
one-time manual bring-up; pick a trigger strategy separately when ready to
wire up continuous deploys.

## 5. Verify

```bash
curl -s https://beta.getcircuit.app/health
fly status -a circuit-app
fly certs check beta.getcircuit.app -a circuit-app
```

Expect `{"status":"ok"}` from the health check, exactly one Machine listed
as `started` in `fly status` (see § 1 — more than one means the
single-Machine session-store assumption no longer holds), and the cert
reporting the domain now resolves and validates — it only reaches that state
once a Machine is actually serving traffic (#25's D-7 note: showing `Issued`
before this point is expected, not a bug). If `/health` doesn't respond,
`fly logs -a circuit-app` is the first place to look, same as staging's § 4 —
a missing `DATABASE_URL` shows up there as a pool-creation failure at
startup.

Separately, verify the Framer landing page is live at `getcircuit.app` /
`www.getcircuit.app` — that's outside this runbook's scope (Framer handles
its own DNS/cert setup), but both domains resolving to something is worth a
quick sanity check while you're here.
