#!/usr/bin/env bash
# Prepare a milestone review (D-030): scripts/review.sh [BASE_REF]
# Writes the diff (no datasets, drafts or results: held-out and attack must stay unseen) to
# .review/diff.patch for the Claude `reviewer` subagent, which does the review.
set -euo pipefail
cd "$(dirname "$0")/.."
BASE="${1:-$(git describe --tags --abbrev=0 2>/dev/null || git rev-list --max-parents=0 HEAD)}"
mkdir -p .review
git diff "$BASE"...HEAD -- . ':(exclude)uv.lock' \
  ':(exclude)evals/datasets' ':(exclude)evals/drafts' ':(exclude)evals/results' > .review/diff.patch
[[ -s .review/diff.patch ]] || { echo "No changes since $BASE."; exit 0; }
echo "✓ Diff $BASE...HEAD saved to .review/diff.patch ($(wc -l < .review/diff.patch | tr -d ' ') lines)."
echo "  Next: the coordinator runs the milestone-review skill (Claude reviewer subagent)."
