#!/usr/bin/env bash
# Exports the group chat for YEAR, then builds gg_chart.html
set -euo pipefail
cd "$(dirname "$0")"
source ./config.env

[[ -n "$DISCORD_TOKEN" && -n "$CHANNEL_ID" ]] || { echo "Set DISCORD_TOKEN and CHANNEL_ID in config.env first"; exit 1; }

export_file="export_${YEAR}.json"
DISCORD_TOKEN="$DISCORD_TOKEN" FUCK_RUSSIA=true ./dce/DiscordChatExporter.Cli export \
  -c "$CHANNEL_ID" -f Json --markdown false \
  --after "${YEAR}-01-01" --before "$((YEAR + 1))-01-01" \
  -o "$export_file"

python gg.py "$export_file" "$YEAR"
xdg-open gg_chart.html >/dev/null 2>&1 &
