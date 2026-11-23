#!/usr/bin/env bash
# Run a command while holding the RefundTrail eval lock, shared by all worktrees.
# Only one eval runs at a time: one Mac, and one 14 GB local model in memory at a time.
set -euo pipefail

if common=$(git rev-parse --git-common-dir 2>/dev/null); then
  lock="$(cd "$common" && pwd)/refundtrail-eval.lock"
else
  lock="$(cd "$(dirname "$0")/.." && pwd)/.eval.lock"
fi

if ! mkdir "$lock" 2>/dev/null; then
  holder=$(cat "$lock/pid" 2>/dev/null || echo "?")
  if [[ "$holder" != "?" ]] && ! kill -0 "$holder" 2>/dev/null; then
    echo "Removing stale eval lock (pid $holder is gone)."
    rm -rf "$lock"
    mkdir "$lock"
  else
    echo "⛔ Another eval is running (pid $holder, since $(cat "$lock/started" 2>/dev/null || echo '?'))."
    echo "   Wait for it to finish, or check: ps -p $holder"
    exit 75
  fi
fi

echo $$ > "$lock/pid"
date '+%Y-%m-%d %H:%M:%S' > "$lock/started"
trap 'rm -rf "$lock"' EXIT INT TERM

"$@"
