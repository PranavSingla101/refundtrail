#!/usr/bin/env bash
# Pre-flight for evals: is Ollama up, and do the agent and judge models answer?
set -uo pipefail
cd "$(dirname "$0")/.."
[[ -f .env ]] && set -a && source .env && set +a   # values only; never printed

BASE="${OLLAMA_BASE_URL:-http://localhost:11434}"
AGENT="${AGENT_MODEL:-qwen3.6-35b-iq3:latest}"
JUDGE="${JUDGE_MODEL:-gpt-oss:120b-cloud}"
ok=0

ver=$(curl -s -m 3 "$BASE/api/version" | jq -r .version 2>/dev/null)
if [[ -z "$ver" || "$ver" == "null" ]]; then echo "✗ Ollama not reachable at $BASE. Start the Ollama app."; exit 1; fi
echo "✓ Ollama $ver at $BASE"

ping() {  # model -> prints a status line, returns 0 if JSON came back
  local m="$1" t0 out
  t0=$(date +%s)
  out=$(curl -s -m 120 "$BASE/api/chat" -d "{\"model\":\"$m\",\"stream\":false,\"think\":false,
    \"options\":{\"temperature\":0},\"format\":{\"type\":\"object\",\"properties\":{\"ok\":{\"type\":\"boolean\"}},\"required\":[\"ok\"]},
    \"messages\":[{\"role\":\"user\",\"content\":\"Reply with JSON {\\\"ok\\\": true}\"}]}")
  if echo "$out" | jq -e '.message.content | fromjson | .ok' >/dev/null 2>&1; then
    echo "✓ $m answered valid JSON in $(( $(date +%s) - t0 ))s"; return 0
  fi
  echo "✗ $m failed: $(echo "$out" | jq -r '.error // "unexpected response"' 2>/dev/null | head -c 200)"; return 1
}

ping "$AGENT" || ok=1
ping "$JUDGE" || { ok=1; echo "  (If this is an auth/limit error: sign in to Ollama / check your free-tier usage. ⚠️ Tell the coordinator.)"; }
echo "Loaded now:"; ollama ps 2>/dev/null | sed 's/^/  /'
exit $ok
