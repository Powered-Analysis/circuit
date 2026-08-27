#!/usr/bin/env bash
# Fetch Slack history + thread replies since the last briefing, filter out the
# bot's own messages, and write them to team-output/slack-replies.json for
# claude -p to read. Read-only against Slack.
#
# Requires: curl, jq. Env: SLACK_BOT_TOKEN, SLACK_CHANNEL_ID,
# LAST_BRIEFING_TS (Slack ts of the last posted briefing; empty on first run).
set -euo pipefail

OUT_DIR="${OUT_DIR:?set OUT_DIR to the team-output directory}"
mkdir -p "$OUT_DIR"

if [ -z "${SLACK_BOT_TOKEN:-}" ] || [ -z "${SLACK_CHANNEL_ID:-}" ]; then
  echo "slack-fetch-replies.sh: SLACK_BOT_TOKEN and SLACK_CHANNEL_ID must be set" >&2
  exit 1
fi

slack_get() {
  curl -sS -H "Authorization: Bearer ${SLACK_BOT_TOKEN}" "$1"
}

all_replies="[]"

if [ -n "${LAST_BRIEFING_TS:-}" ]; then
  thread=$(slack_get "https://slack.com/api/conversations.replies?channel=${SLACK_CHANNEL_ID}&ts=${LAST_BRIEFING_TS}")
  ok=$(echo "$thread" | jq -r '.ok')
  if [ "$ok" = "true" ]; then
    # Drop the parent briefing message itself and anything posted by a bot
    # (our own briefing/alerts) - only human replies matter here.
    all_replies=$(echo "$thread" | jq --arg parent_ts "$LAST_BRIEFING_TS" \
      '[.messages[] | select(.ts != $parent_ts) | select(.bot_id == null)]')
  fi
fi

# Also pick up any non-threaded channel messages since the last briefing, in
# case Nicky replied in-channel rather than in-thread.
oldest="${LAST_BRIEFING_TS:-0}"
channel_msgs=$(slack_get "https://slack.com/api/conversations.history?channel=${SLACK_CHANNEL_ID}&oldest=${oldest}" \
  | jq '[.messages[]? | select(.bot_id == null)]')

jq -n --argjson thread_replies "$all_replies" --argjson channel_messages "$channel_msgs" \
  '{thread_replies: $thread_replies, channel_messages: $channel_messages}' \
  > "${OUT_DIR}/slack-replies.json"

echo "Wrote ${OUT_DIR}/slack-replies.json"
