#!/usr/bin/env bash
# Set one key in the repo's .env without echoing it or leaving it in shell history.
#
#   scripts/set-env-key.sh                     # OPENROUTER_API_KEY
#   scripts/set-env-key.sh TYPESAFE_API_KEY    # any other name
#
# Paste the key at the hidden prompt and press Enter. An existing line for the name is replaced; otherwise one is
# added. Nothing else in .env changes, and the key is never printed.
set -euo pipefail

name="${1:-OPENROUTER_API_KEY}"
[[ "$name" =~ ^[A-Z_][A-Z0-9_]*$ ]] || { echo "not a valid variable name: $name" >&2; exit 1; }

env_file="$(cd "$(dirname "$0")/.." && pwd)/.env"
touch "$env_file"
chmod 600 "$env_file"

read -r -s -p "Paste $name (input hidden), then Enter: " value
echo
value="${value//$'\r'/}"
value="$(printf '%s' "$value" | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
[[ -n "$value" ]] || { echo "empty value; .env unchanged" >&2; exit 1; }

tmp="$(mktemp "${env_file}.XXXXXX")"
trap 'rm -f "$tmp"' EXIT
NAME="$name" VALUE="$value" awk '
  BEGIN { n = ENVIRON["NAME"]; v = ENVIRON["VALUE"]; done = 0 }
  $0 ~ "^(export[ \t]+)?" n "=" { if (!done) print n "=" v; done = 1; next }
  { print }
  END { if (!done) print n "=" v }
' "$env_file" > "$tmp"
chmod 600 "$tmp"
mv "$tmp" "$env_file"
trap - EXIT

echo "$name set in .env (${#value} characters)"
