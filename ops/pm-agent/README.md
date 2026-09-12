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

## Volume maintenance

The scheduled machine is the only thing that can mount `pm_data`, and it
only ever runs `entrypoint.sh` — there is no way to look at the ledger or the
repo clones without either starting it (a full PM run, which also re-anchors
the daily schedule) or working on a copy. Two procedures, by what you need:

**Read, or act on GitHub/Slack from the volume's contents** (recover a
briefing from `/data/runs/`, open the PRD PR from an edit the PM left
uncommitted in `/data/repos/circuit-prds`, inspect `state.sqlite`): fork the
volume and mount the fork on a throwaway machine in the same app, which
therefore has the app's secrets in its environment.

```bash
fly volumes fork <pm_data-volume-id> -a circuit-pm --name pm_maint
fly machine run registry.fly.io/circuit-pm:<current-label> -a circuit-pm -r iad \
  -v pm_maint:/data --vm-memory 1024 --restart no --name pm-maint \
  --entrypoint "sleep 7200"
fly ssh console -a circuit-pm --machine <pm-maint-id>   # or -C "<command>"
# ... when done:
fly machine destroy <pm-maint-id> -a circuit-pm --force
fly volumes destroy <pm_maint-volume-id> -a circuit-pm --yes
```

The scheduled machine and its anchor are untouched. Nothing written to the
fork reaches the real volume, so this cannot repair the ledger.

**Write to the real volume** (re-apply a rejected `ledger-updates.sql` from
`/data/failed-ledger-updates/`, fix a row by hand): swap the scheduled
machine's entrypoint for a hold, start it, work over SSH, then restore the
entrypoint. That start re-anchors the daily schedule to the moment you ran
it, so finish by re-anchoring exactly as for the DST case in
`docs/team/ops.md` — `~/.circuit-pm-reanchor.sh` (cron'd for 6:00am ET)
destroys and recreates the machine at the right wall-clock time.

```bash
fly machine update <machine-id> -a circuit-pm --entrypoint "sleep 7200" --vm-memory 1024 --yes
fly ssh console -a circuit-pm
# ... when done:
fly machine stop <machine-id> -a circuit-pm
fly machine update <machine-id> -a circuit-pm --entrypoint /app/entrypoint.sh \
  --image registry.fly.io/circuit-pm:<current-label> --vm-memory 1024 --skip-start --yes
# then schedule ~/.circuit-pm-reanchor.sh for the next 6:00am ET
```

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
