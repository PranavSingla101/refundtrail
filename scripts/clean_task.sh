#!/usr/bin/env bash
# Remove a task's worktree after merge (keeps the branch for history): scripts/clean_task.sh T-012
set -euo pipefail
T="${1:?usage: make task-clean T=T-XXX}"
ROOT="${2:-../refundtrail-wt}"
dest="$ROOT/$T"
[[ -d "$dest" ]] || { echo "No worktree at $dest"; exit 0; }
if [[ -n "$(git -C "$dest" status --porcelain --untracked-files=no)" ]]; then
  echo "⛔ $dest has uncommitted changes. Commit them or discard them first."; exit 1
fi
git worktree remove "$dest"
echo "✓ Removed $dest (branch task/$T kept)"
