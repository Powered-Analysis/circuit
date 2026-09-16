# Circuit auth email templates

Circuit-voiced HTML for the Supabase **authentication** emails, plus a one-shot
script that uploads the logo and applies subjects + bodies to a project.

## Why a script instead of Claude applying it directly

Claude Code's auto-mode classifier blocks Supabase **Management API writes**
(the `config/auth` PATCH) and **secret reads** (the service-role key needed to
upload the logo to Storage). So the apply step is packaged as `apply.sh` for a
human to run in a normal terminal. Everything Claude *can* do — writing and
visually verifying the templates — is already done and lives here.

## Apply

```bash
export SUPABASE_ACCESS_TOKEN=sbp_...      # https://supabase.com/dashboard/account/tokens
bash supabase/email-templates/apply.sh    # circuit-app (prod, ref xkidvpgtuvjcgmgcdkgh)

# staging first, if you prefer:
PROJECT_REF=ldlchswnettsqyttvcrg bash supabase/email-templates/apply.sh
```

The script is idempotent and re-runnable: ensures a public `email-assets`
bucket, upserts the logo, regenerates the templates against the live logo URL,
PATCHes the six auth templates, then reads the config back and prints a
verification line per template.

## The thirteen templates

Six **auth** templates: `confirmation`, `recovery` (password reset),
`magic_link`, `email_change`, `invite`, `reauthentication` (6-digit code).

Seven **security-notification** templates: `password_changed`, `email_changed`,
`phone_changed`, `identity_linked`, `identity_unlinked`, `mfa_factor_enrolled`,
`mfa_factor_unenrolled` (each `*_notification`). These carry no link or button —
they state what changed, then put the "if this wasn't you" guidance in a calm
teal callout.

Rendered HTML is in `templates/` (regenerated on every apply); paste those into
the dashboard by hand as a fallback (Authentication -> Emails).

## Design source of truth

`gen_templates.py` holds the shared HTML shell and per-template copy. Edit the
copy or design there and re-run `apply.sh` (which regenerates before PATCHing).
Brand rules encoded, from `refs/design_guidelines.pdf`:

- Voice: addresses "you", describes what happened plainly, skeptical-not-cynical.
  Sentence case; no exclamation points; no emoji; verb-first buttons.
- Type: Figtree (headings/UI), Newsreader (prose), IBM Plex Mono (links, OTP code).
- Color: teal `#009299` as the only saturated accent (mark, rule, links);
  slate-900 buttons to match the in-app buttons; no alarm-red anywhere.
- Link expiry copy tracks `mailer_otp_exp` (currently 3600s = "1 hour").
- Logo: `refs/logos/circuit_horizontal_light.png`, hosted in the project's
  public `email-assets` bucket. Emails can't rely on SVG or web fonts; the logo
  is a hosted PNG with `alt="Circuit"`, and `color-scheme: light` is locked so
  dark-mode clients don't invert the black wordmark away.
