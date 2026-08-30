# circuit-pm ops

The PM agent runs as an **unmanaged** Fly Machine on the `circuit-pm` app —
created once via `fly machine run --schedule daily`, never via `fly launch` /
`fly deploy`. There is no Fly Launch release for this app. That distinction
drives every command below; getting it wrong is what this doc exists to
prevent.

## Redeploying code changes

`entrypoint.sh` and `bin/*.sh` are baked into the image at build time —
editing them locally changes nothing on Fly until you build a new image and
move the running machine onto it.

**Never run plain `fly deploy` against this app.** With no existing release,
it falls back to Fly Launch behavior: it silently creates a *new* app machine
(process group `app`, default restart-on-failure policy, no `--schedule`) and
a **new, empty `pm_data` volume**, leaving the real scheduled machine and its
ledger volume untouched but orphaned-looking. (This happened once, on
2026-08-30 — the errant machine crash-looped 3x on a read-only context-gathering
script before being caught and destroyed; no Slack posts or GitHub writes
escaped because the failure was early, but a later-failing bug could have
reached them.)

Instead, build, push, and swap the image **in place**:

```bash
# 1. Build + push a new image under an explicit label (no release is created).
cd ops/pm-agent
fly deploy --build-only --push --image-label pm-$(date +%Y%m%d-%H%M) -a circuit-pm
#    -> registry.fly.io/circuit-pm:pm-YYYYMMDD-HHMM

# 2. Find the scheduled machine (there should be exactly one).
fly machine list -a circuit-pm

# 3. Swap ONLY the image on that machine. --vm-memory 1024 is mandatory --
#    `fly machine update` ignores fly.toml's [[vm]] block entirely, so
#    omitting this drops the machine to a default that can't run the Claude
#    CLI subprocess. --skip-start leaves it stopped for the next scheduled
#    wake (or a manual `fly machine start` for an on-demand run) instead of
#    booting it immediately.
fly machine update <machine-id> -a circuit-pm \
  --image registry.fly.io/circuit-pm:pm-YYYYMMDD-HHMM \
  --vm-memory 1024 --skip-start --yes

# 4. Confirm image, schedule, restart policy, and volume all landed correctly.
fly machine list -a circuit-pm --json | jq '.[0] | {image: .config.image, schedule: .config.schedule, restart: .config.restart, mounts: .config.mounts}'
```

An in-place `--image` swap preserves the machine's `schedule: daily`,
`restart: no`, and its mounted `pm_data` volume (and the sqlite ledger on
it) — only the image changes. If step 4 ever shows the schedule missing,
reassert it without rebuilding: `fly machine update <machine-id> --schedule
daily --vm-memory 1024`.

**Do not destroy and recreate the machine** for a routine code update — a
fresh `--schedule` machine re-anchors its daily fire to creation time, so
you'd skip (or double up) the next wake. Destroy/recreate is reserved for the
deliberate DST re-anchor described in `docs/team/ops.md`'s § DST re-phase, not
for shipping code.

## Manual on-demand run

`fly machine start <machine-id> -a circuit-pm` boots it once outside the
schedule. Same DST caveat as above: a manual start re-anchors the daily phase
to that wall-clock time going forward.

## Secrets

This app has no release, so plain `fly secrets set`/`unset` fails trying to
deploy against a release that doesn't exist. Use `--stage`, then bake the
values in with the machine update above (secrets are injected at
create/update time, not at boot):

```bash
fly secrets set --stage -a circuit-pm SOME_TOKEN=...
fly machine update <machine-id> -a circuit-pm --skip-start --yes
```

Both steps are required: a staged value the machine hasn't been updated past
is invisible to it, and `fly secrets list` shows everything as "Staged"
regardless (there's no release for them to deploy into), so that status line
can't tell you what the machine actually holds. If GitHub answers a
fetch/push with "Invalid username or token", the machine is presenting a
stale or mangled value — re-stage the current token and update again. Most
GitHub PATs here also live as GHA secrets; rotate them everywhere the secrets
map in `docs/team/ops.md` says they live, not just on Fly.

See `docs/team/ops.md` for the full secrets map, recovery playbook, and cost
notes.
