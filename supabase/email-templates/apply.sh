#!/usr/bin/env bash
#
# Apply Circuit-voiced auth email templates to a Supabase project.
#
# Claude Code's auto-mode classifier blocks Supabase Management API writes and
# secret reads, so this is meant to be run by a human in their own terminal.
#
#   export SUPABASE_ACCESS_TOKEN=sbp_...        # https://supabase.com/dashboard/account/tokens
#   bash supabase/email-templates/apply.sh       # defaults to circuit-app (prod)
#   PROJECT_REF=ldlchswnettsqyttvcrg bash supabase/email-templates/apply.sh   # circuit-staging
#
# What it does, idempotently:
#   1. reads the project's service-role key
#   2. ensures a public bucket 'email-assets' exists
#   3. uploads the horizontal logo (upsert)
#   4. regenerates the templates against that public logo URL (expiry 1h = mailer_otp_exp 3600)
#   5. PATCHes the six auth email subjects + bodies
#   6. reads the config back and prints a verification line per template
#
set -euo pipefail
cd "$(dirname "$0")"

: "${SUPABASE_ACCESS_TOKEN:?set SUPABASE_ACCESS_TOKEN (https://supabase.com/dashboard/account/tokens)}"
PROJECT_REF="${PROJECT_REF:-xkidvpgtuvjcgmgcdkgh}"   # circuit-app (prod)
BUCKET="email-assets"
FILE="circuit_horizontal_light.png"
LOGO_SRC="../../refs/logos/${FILE}"
EXPIRY="1 hour"

MGMT="https://api.supabase.com/v1/projects/${PROJECT_REF}"
STORE="https://${PROJECT_REF}.supabase.co/storage/v1"
LOGO_URL="https://${PROJECT_REF}.supabase.co/storage/v1/object/public/${BUCKET}/${FILE}"

echo "project: ${PROJECT_REF}"
echo "logo url: ${LOGO_URL}"

echo "==> reading service-role key"
SVC=$(curl -fsS -H "Authorization: Bearer ${SUPABASE_ACCESS_TOKEN}" "${MGMT}/api-keys?reveal=true" \
  | python3 -c 'import sys,json; d=json.load(sys.stdin); print(next(k["api_key"] for k in d if (k.get("type")=="service_role") or ("service_role" in (k.get("name") or ""))))')

echo "==> ensuring public bucket '${BUCKET}'"
curl -sS -o /dev/null -w "    bucket: %{http_code}\n" -X POST "${STORE}/bucket" \
  -H "Authorization: Bearer ${SVC}" -H "apikey: ${SVC}" -H "Content-Type: application/json" \
  -d "{\"id\":\"${BUCKET}\",\"name\":\"${BUCKET}\",\"public\":true}" || true

echo "==> uploading logo (upsert)"
curl -fsS -o /dev/null -w "    upload: %{http_code}\n" -X POST "${STORE}/object/${BUCKET}/${FILE}" \
  -H "Authorization: Bearer ${SVC}" -H "apikey: ${SVC}" -H "x-upsert: true" \
  -H "Content-Type: image/png" --data-binary "@${LOGO_SRC}"

echo "==> verifying logo is publicly reachable"
curl -sS -o /dev/null -w "    public GET: %{http_code}\n" "${LOGO_URL}"

echo "==> regenerating templates against the live logo url"
uv run --no-project gen_templates.py --logo-url "${LOGO_URL}" --expiry "${EXPIRY}" --out templates

echo "==> PATCHing auth config + verifying"
SUPABASE_ACCESS_TOKEN="${SUPABASE_ACCESS_TOKEN}" uv run --no-project python3 - "${PROJECT_REF}" <<'PY'
import json, os, sys, urllib.request
ref = sys.argv[1]; tok = os.environ["SUPABASE_ACCESS_TOKEN"]
url = f"https://api.supabase.com/v1/projects/{ref}/config/auth"
payload = json.load(open("templates/auth_config_payload.json"))
req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                             headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json"},
                             method="PATCH")
with urllib.request.urlopen(req) as r:
    print("    PATCH:", r.status)
d = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": f"Bearer {tok}"})))
keys = ["confirmation", "recovery", "magic_link", "email_change", "invite", "reauthentication",
        "password_changed_notification", "email_changed_notification", "phone_changed_notification",
        "identity_linked_notification", "identity_unlinked_notification",
        "mfa_factor_enrolled_notification", "mfa_factor_unenrolled_notification"]
for k in keys:
    s = d.get(f"mailer_subjects_{k}"); c = d.get(f"mailer_templates_{k}_content") or ""
    print(f"    {k:34} subj={s!r:52} {len(c)}c logo_ok={'email-assets' in c}")
print("done.")
PY

echo "Applied. Send yourself a password reset from the app to see it live."
