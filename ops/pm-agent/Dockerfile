# PM agent image: git, gh, the claude CLI, sqlite3, jq. Runs as a Fly.io
# scheduled Machine (see fly.toml) - boots, runs entrypoint.sh once, exits.
FROM node:22-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
      git curl ca-certificates jq sqlite3 gnupg util-linux \
    && mkdir -p -m 755 /etc/apt/keyrings \
    && curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg \
         -o /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && chmod go+r /etc/apt/keyrings/githubcli-archive-keyring.gpg \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" \
         > /etc/apt/sources.list.d/github-cli.list \
    && apt-get update && apt-get install -y --no-install-recommends gh \
    && rm -rf /var/lib/apt/lists/*

RUN npm install -g @anthropic-ai/claude-code

# Claude Code refuses --permission-mode bypassPermissions when running as
# root (a deliberate safety restriction) - the PM needs it for unattended
# operation, so entrypoint.sh drops to this user for just that invocation.
# Everything else (repo clones, sqlite, Slack) stays root, since Fly mounts
# /data as root:root.
RUN useradd --create-home --shell /bin/bash pmuser

WORKDIR /app
COPY entrypoint.sh ./entrypoint.sh
COPY bin/ ./bin/
RUN chmod +x ./entrypoint.sh ./bin/*.sh

# /data is the persistent volume (pm_data) mounted by fly.toml - the PM's
# sqlite ledger and repo clones live there, not in the image.
VOLUME ["/data"]

ENTRYPOINT ["/app/entrypoint.sh"]
