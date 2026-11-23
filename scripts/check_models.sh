#!/usr/bin/env bash
# Pre-flight for evals: is Ollama up, and do the agent and judge models answer?
# One model at a time (each is freed after its ping), and never a cloud model on a $0 budget.
set -uo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] && set -a && source .env && set +a   # values only; never printed

BASE="${OLLAMA_BASE_URL:-http://localhost:11434}"
AGENT="${AGENT_MODEL:-qwen3.6-35b-iq3:latest}"
JUDGE="${JUDGE_MODEL:-gemma4-26b-iq4:latest}"
BUDGET="${EVAL_BUDGET_USD:-0}"
ok=0

ver=$(curl -s -m 3 "$BASE/api/version" | jq -r .version 2>/dev/null)
if [[ -z "$ver" || "$ver" == "null" ]]; then echo "✗ Ollama not reachable at $BASE. Start the Ollama app."; exit 1; fi
echo "✓ Ollama $ver at $BASE"

ping() {  # model -> prints a status line, returns 0 if JSON came back
  local m="$1" t0 out
  t0=$(date +%s)
  out=$(curl -s -m 120 "$BASE/api/chat" -d "{\"model\":\"$m\",\"stream\":false,\"think\":false,\"keep_alive\":0,
    \"options\":{\"temperature\":0,\"num_ctx\":16384},\"format\":{\"type\":\"object\",\"properties\":{\"ok\":{\"type\":\"boolean\"}},\"required\":[\"ok\"]},
    \"messages\":[{\"role\":\"user\",\"content\":\"Reply with JSON {\\\"ok\\\": true}\"}]}")
  if echo "$out" | jq -e '.message.content | fromjson | .ok' >/dev/null 2>&1; then
    echo "✓ $m answered valid JSON in $(( $(date +%s) - t0 ))s"; return 0
  fi
  echo "✗ $m failed: $(echo "$out" | jq -r '.error // "unexpected response"' 2>/dev/null | head -c 200)"; return 1
}

check() {  # model -> pings it, unless it would cost money
  local lower; lower=$(echo "$1" | tr '[:upper:]' '[:lower:]')
  if [[ "$lower" == *-cloud || "$lower" == *:cloud ]] && ! awk -v b="$BUDGET" 'BEGIN{exit !(b+0>0)}'; then
    echo "✗ $1 is a cloud model and EVAL_BUDGET_USD is 0: not called. Remove JUDGE_MODEL and JUDGE_FALLBACKS from .env to use the local judge."
    return 1
  fi
  ping "$1"
}

check "$AGENT" || ok=1
check "$JUDGE" || ok=1
echo "Loaded now:"; ollama ps 2>/dev/null | sed 's/^/  /'
exit $ok
