#!/usr/bin/env bash
# Runs the weekly X reader with the token from ~/.config/x-weekly-reader/env (chmod 600).
set -euo pipefail
ENV_FILE="$HOME/.config/x-weekly-reader/env"
[ -r "$ENV_FILE" ] || { echo "missing $ENV_FILE (run setup-remote.sh)" >&2; exit 1; }
set -a; . "$ENV_FILE"; set +a
export X_DATA_DIR="${X_DATA_DIR:-$HOME/.local/state/x-weekly-reader}"
echo "--- $(date -u +%Y-%m-%dT%H:%M:%SZ)"
exec /usr/bin/python3 "$(dirname "$(readlink -f "$0")")/x_weekly_reader.py" "$@"
