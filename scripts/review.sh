#!/usr/bin/env bash
# Milestone review with Antigravity CLI (read-only): scripts/review.sh [BASE_REF]
set -euo pipefail
cd "$(dirname "$0")/.."
command -v agy >/dev/null || { echo "agy not found (Antigravity CLI)."; exit 1; }
BASE="${1:-$(git describe --tags --abbrev=0 2>/dev/null || git rev-list --max-parents=0 HEAD)}"
MODEL="${REVIEW_MODEL:-gemini-3.8-flash-high}"
mkdir -p .review
git diff "$BASE"...HEAD -- . ':(exclude)uv.lock' > .review/diff.patch
[[ -s .review/diff.patch ]] || { echo "No changes since $BASE."; exit 0; }
out=".review/agy-$(date +%Y%m%d-%H%M).md"

read -r -d '' PROMPT <<'P' || true
You are reviewing a diff of RefundTrail, a refund agent + evaluation project. Read AGENTS.md,
docs/store-policy.md and .review/diff.patch. Do not edit anything. Report findings by severity
(critical/high/medium/low), each with file:line, the problem, and a concrete fix. Checklist:
1. Money paths: any way to issue a refund ticket that violates docs/store-policy.md, or amounts taken from LLM input.
2. Unvalidated tool inputs: unknown users/items, negative or huge quantities, future dates.
3. Eval integrity: held-out/attack data used in prompts, few-shot examples or tuning; thresholds changed without a DECISIONS.md entry.
4. Secrets/private files: .env, keys, transcript.md, learn-concepts.md.
5. Determinism: real clock or unseeded randomness in tests/evals.
6. Docs drift: README/runbooks describing commands or files that don't exist.
If nothing is found for an item, say so explicitly.
P

echo "Reviewing $BASE...HEAD with $MODEL (read-only, this takes a minute)…"
agy -p "$PROMPT" --model "$MODEL" --mode plan --print-timeout 600s > "$out"
echo "✓ Review saved to $out"
