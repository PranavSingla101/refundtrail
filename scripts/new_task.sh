#!/usr/bin/env bash
# Create a git worktree + branch for a task card: scripts/new_task.sh T-012 [worktree_root]
set -euo pipefail
T="${1:?usage: make task T=T-XXX}"
ROOT="${2:-../refundtrail-wt}"
[[ "$T" =~ ^T-[0-9]{3}$ ]] || { echo "Card id must look like T-012"; exit 2; }

git rev-parse --git-dir >/dev/null 2>&1 || { echo "Not a git repo yet (T-000 does git init)."; exit 1; }
card=$(ls tasks/"$T"-*.md 2>/dev/null | head -1 || true)
[[ -n "$card" ]] || { echo "No card file tasks/$T-*.md. Write it from tasks/_TEMPLATE.md first."; exit 1; }
# Untracked or modified cards wouldn't reach the worktree (it branches from main's last commit).
if ! git ls-files --error-unmatch "$card" >/dev/null 2>&1 || ! git diff --quiet HEAD -- "$card"; then
  echo "Commit $card first, so the worker sees it."; exit 1
fi

repo=$(git rev-parse --show-toplevel)
dest="$ROOT/$T"
mkdir -p "$ROOT"
if [[ -d "$dest" ]]; then echo "Worktree already exists: $dest"; exit 0; fi

git worktree add -b "task/$T" "$dest" main
# Secrets aren't in git: link the main folder's .env (it stays out of the worktree's git).
[[ -f "$repo/.env" ]] && ln -s "$repo/.env" "$dest/.env"

abs=$(cd "$dest" && pwd)
echo
echo "✓ Worktree ready: $abs   (branch task/$T)"
echo "  Card: $card"
echo "  Next: open that folder in the card's suggested tool and paste the prompt from"
echo "        docs/runbooks/worker-start.md (replace T-XXX with $T)."
