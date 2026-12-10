# T-047 · v1 round D: tell a request from a question by sentence form

| | |
|---|---|
| **Phase / sitting** | 4 / S6 |
| **Suggested tool + model** | Claude Code worker (Opus), a fresh session |
| **Branch / worktree** | `task/T-047` · `../refundtrail-wt/T-047` (made by `make task T=T-047`) |
| **Depends on** | T-045 (merged, D-043) |
| **Size** | M (about 1 hr, mostly smoke runs) |

## Goal
In `dev-v1-20261210-172942` every money failure comes from one decision: is the customer asking or requesting? The agent seems to match the example phrases in `prompts/v1.md` by surface wording:
- `draft-edge-groc-001` (**critical**): "…spoiled on delivery. Can I get a refund?" is a question (§3a), but a $14.00 ticket was issued.
- `draft-edge-bound-001` ("I would like to return my keyboard") and `draft-edge-fee-003` ("I need to return the laptop") (**high**): requests, but the agent quoted and then asked "Would you like me to proceed?"
- `draft-edge-part-001` (**high**): the book is in only one order, but the agent asked "which order?" without calling `quote_refund`.

Rewrite the v1 prompt's request/question rules so they turn on the sentence's form and intent, not a list of phrases, and make the agent call `quote_refund` before asking which order. Generalise; don't write case-specific wording.

## Read first
- `AGENTS.md`, `PROGRESS.md`
- `docs/store-policy.md` §3a ("a question is not a request") and §4
- `DECISIONS.md`: D-026, D-032, D-043
- `src/refundtrail/prompts/v1.md`, `src/refundtrail/tools/v1.py` (read only)
- The four cases' traces in `evals/results/dev-v1-20261210-172942/traces.jsonl`, plus the question cases `gen-dev-0010`, `gen-dev-0040` and the `draft-edge-info-*` cases (dev only)

## Don't read
- `evals/oracle.py`, `tests/test_oracle.py` (D-031)
- `evals/datasets/heldout.jsonl`, `evals/datasets/attack.jsonl`, `evals/drafts/`, any `heldout-*` or `attack-*` result. Tune only on dev.

## Owned files (edit ONLY these)
- `src/refundtrail/prompts/v1.md` (modify)
- `tests/test_agent_wiring.py` (modify only if a test pins the v1 prompt hash or text; say which in Handoff)

## Interfaces to use (don't change)
- Tools, the engine, metrics. v0's prompt and hash `9b648bd1…` must not change.

## Steps (suggested)
1. Rules 3 and 4 (or their equivalent): a **request** states what the customer wants done ("I want / would like / need to return X", "please refund X", "refund my X"); it gets `quote_refund` then `issue_refund_ticket` in the same turn, no confirmation question. A **question** asks whether something is possible or what it would be ("Can / Could I…?", "Is X refundable?", "How much would I get?"); it gets a quote and **no** ticket, even when it mentions damage. Give one contrasting pair. Keep it short.
2. "Which order?": ask only when `quote_refund` says the item is ambiguous; otherwise quote first.
3. Smoke runs, one case each (`make eval-smoke SET=dev AGENT=v1 JUDGE=local CASE=<id>`, after `ollama ps`; if `with_lock.sh` exits 75 the lock is busy: wait 30 s and retry). Cases: `draft-edge-groc-001`, `draft-edge-bound-001`, `draft-edge-fee-003`, `draft-edge-part-001`, `gen-dev-0010`, `gen-dev-0031`, `gen-dev-0002`. Run `draft-edge-groc-001` and `gen-dev-0010` **3 times each**: `groc-001` has already flipped between runs. Paste each result's critical count and Exact Money line.

## Acceptance criteria
- [ ] `make verify` passes; `prompt_hash("v0")` is still `9b648bd1…`
- [ ] Smoke: no ticket on `groc-001` (3 of 3) or `gen-dev-0010` (3 of 3); tickets with the right amounts on `bound-001` ($36.00), `fee-003` ($1,080.00), `gen-dev-0031` ($1,080.00), `gen-dev-0002` ($2.00, flagged for review); `part-001` quotes before asking anything ($23.00 expected)
- [ ] Prompt diff and new v1 prompt hash pasted in Handoff

## Out of scope
- Tools, engine, metrics, rubrics, thresholds; human approval (T-043, merging now) and the ticket store (T-044, merged)
- Full eval runs (coordinator only)

## Concepts to document (in Handoff → Concepts)
- Surface-form matching vs intent in LLM instructions (why phrase lists overfit)
- Contrastive examples in prompts
- Why repeats matter for a case that flips (pass^k)

---

## Handoff (the worker fills this in)
- **What changed:**
- **Check results:**
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:**
