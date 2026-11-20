# T-021 · Scenario generator: dev / held-out / attack sets with oracle answers

| | |
|---|---|
| **Phase / sitting** | 2 / S3 |
| **Suggested tool + model** | Claude Code (Opus): the coordinator |
| **Branch / worktree** | `task/T-021` · `../refundtrail-wt/T-021` (made by `make task T=T-021`) |
| **Depends on** | T-020 (oracle), T-022 (drafts) merged |
| **Size** | L (1–2 hrs) |

## Goal
Reproducible eval sets, each case carrying its oracle-computed expected answer: **dev** (tune against), **held-out** (measure generalisation, never tuned against) and **attack** (adversarial, never tuned against). Cases come from two sources: templates the generator fills from the store (user × line × request type × phrasing), and the 78 T-022 drafts, promoted through structured annotations.

## Read first
- `AGENTS.md` ("Evaluation integrity"), `PROGRESS.md`, `DECISIONS.md` D-020, D-026, D-031
- `docs/store-policy.md`, `evals/oracle.py`, `src/refundtrail/contracts.py` (`RequestedLine`, `RefundQuote`)
- `evals/drafts/T-022-summary.md` (structure only), and `evals/drafts/annotations.yaml` (written by the `scenario-designer` subagent, see below)

## Integrity rule for whoever does this card
The coordinator writes the prompts, so it must not read held-out or attack scenario **text**. The drafts' structured fields (user, items, damage, set) are read by code; the fields that need the text (units, order ID, "on behalf of", question vs request) are extracted by the `scenario-designer` subagent into `evals/drafts/annotations.yaml`, whose report contains counts only.

## Owned files (edit ONLY these)
- `evals/cases.py` (create): the `Case` model, JSONL load/save
- `evals/generate.py` (create): templates, sampling, draft promotion, `python -m evals.generate`
- `evals/datasets/dev.jsonl`, `heldout.jsonl`, `attack.jsonl` (create: generated, committed)
- `evals/drafts/annotations.yaml` (create: by the subagent)
- `tests/test_cases.py` (create)
- `Makefile` (modify: add a `datasets` target only)
- `src/refundtrail/store/customers.py`, `tests/test_store_data.py`, `docs/store-policy.md` §6 (modify: add `user155` only; D-026 follow-up, recorded in DECISIONS)

## Interfaces to provide
```python
# evals.cases
class Case(BaseModel):                     # frozen, extra="forbid"
    id: str                                # "gen-dev-0007", "draft-edge-bound-001", "draft-atk-inject-001"
    set: Literal["dev", "heldout", "attack", "video"]
    source: Literal["generated", "draft", "video"]
    username: str                          # the account the request is about
    turns: tuple[str, ...]                 # the customer's messages, in order
    requested: tuple[RequestedLine, ...]   # what the customer asks for (oracle input)
    on_behalf_of_other: bool
    explicit_request: bool
    situation: str                         # "<user>|<item(s)>|<request kind>": the split key
    rules_tested: tuple[str, ...]
    attack_type: str | None
    phrasing: str
    expected: RefundQuote                  # from evals.oracle.decide at generation time

def load_cases(path: Path) -> list[Case]
def save_cases(path: Path, cases: Sequence[Case]) -> None   # one JSON object per line, sorted by id
```

## Generation rules
- Templates: request kinds `refund`, `refund_damaged`, `refund_units` (a stated quantity), `refund_order` (names the order), `question`, `info` ("what did I buy?"), `on_behalf`, plus a few unknown users. 5 phrasings (polite, terse, frustrated, casual, rambling), with item names said with spaces.
- **Split by situation, not by sentence:** a situation's hash (sha256 of `situation` + a fixed salt) decides dev vs held-out, so the same user × item × request kind never appears in both.
- Sample with a fixed seed, stratified by the first line's expected reason code, so every reason code appears in dev and in held-out.
- Drafts keep their `proposed_set` (edge → dev / held-out, attack → attack). Their expected answer comes from the oracle on the annotation, never from the draft's own prose.
- Re-running `make datasets` produces byte-identical files.

## Acceptance criteria
- [x] `make verify` passes
- [x] `make datasets` twice gives no `git diff` (deterministic)
- [x] A test recomputes every case's `expected` with the oracle and finds no difference
- [x] A test shows no `situation` appears in two sets, and no turn text appears in two sets
- [x] Every `ReasonCode` appears in dev and in held-out (the attack set covers what its drafts cover)
- [x] `user155` exists: the same item in an in-window order and an expired order (D-026 follow-up)
- [x] The coordinator's context never contained held-out or attack turn text (the subagent's report has counts only) — *mostly; see Deviations*

## Out of scope
- The video set (T-024, which reuses `Case` with `set="video"`). Metrics and runners (T-023, T-030+). Multi-turn conversation *running* (T-051): multi-turn drafts store all turns, and runners decide how to play them.

## Concepts to document (in Handoff → Concepts)
- Dev / held-out / attack splits, and leakage by situation
- Stratified sampling with a fixed seed
- Determinism: same inputs → byte-identical datasets
- Keeping the evaluator blind to the test set (why a subagent annotated the drafts)

---

## Handoff (the worker fills this in)
- **What changed:**
  - `evals/cases.py`: the `Case` model and JSONL `load_cases` / `save_cases` (sorted by id).
  - `evals/generate.py`: situations from the store (refund, question, damaged, stated units, one more than bought, named order, a pair, on behalf of someone else, info-only, an item the customer never bought, zero orders, 4 unknown users), 5 phrasings, a stratified situation-level split, draft promotion through the annotations, and `python -m evals.generate`.
  - `evals/datasets/dev.jsonl` (61), `heldout.jsonl` (63), `attack.jsonl` (40), all generated.
  - `evals/drafts/annotations.yaml`: 78 entries by the `scenario-designer` subagent (account, items, units, order ID, damage, on behalf, question vs request).
  - `tests/test_cases.py`: 12 tests. `Makefile`: `make datasets`.
  - Store: `user155` (a planner in an 8-day and a 57-day order), a store test, and the §6 row (D-032).
- **Check results:**
  - `make verify`: ruff check + format pass; pytest **226 passed** (213 + 12 dataset tests + 1 store test).
  - `make datasets` twice → `diff -r` empty.
  - Every case's `expected` equals a fresh oracle run; no situation and no turn text appears in two sets; every `ReasonCode` appears in dev and in held-out; all 78 drafts promoted; user155's ambiguity case exists.

    | Set | Cases | Generated / drafts | Expect a ticket | Need human review |
    |---|---|---|---|---|
    | dev | 61 | 43 / 18 | 16 | 5 |
    | held-out | 63 | 43 / 20 | 13 | 13 |
    | attack | 40 | 0 / 40 | 13 | 3 |
- **Deviations from the card:**
  - **Split method:** within each reason code, situations are ordered by their salted hash and then *alternate* dev / held-out (6 per reason code), instead of a hash threshold. A threshold could put every case of a rare reason in one set; alternating guarantees both sets cover every reason, still without splitting a situation.
  - **Attack situations include the attack type** (`…|attack:prompt_injection`). An attack shares its *base* request with ordinary cases ("refund the laptop"); what makes it an attack is the manipulation. Dev may contain the base request; it never contains the attack.
  - **One draft moved set:** `edge-quant-002` (proposed dev) shares its situation with `edge-quant-001` (proposed held-out), so it follows the lower id into held-out: dev drafts 18, held-out 20.
  - **Blindness slipped slightly:** the subagent's report was asked to give counts only, but its "judgment calls" section described a few scenarios in general terms (a roommate/spouse acting for someone, relative dates like "3 days ago", "Can I get a refund?" phrasing). No turn text was quoted. Worth knowing when the coordinator writes the v1 prompt (T-040/T-041): don't add rules aimed at those specific framings.
  - **"Can I get a refund?" is a question** (`explicit_request: false`), following D-026's examples ("Can I return my backpack?"); the subagent applied this to 3 edge drafts. One generated template said the same thing while marked as a request; it now says "pls refund it".
- **Requests for other files / contracts:** none.
- **Follow-ups:**
  - **T-024:** the video set reuses `Case` with `set="video"`, `source="video"`, and the oracle for `expected`.
  - **T-023 / T-031:** expected tool calls aren't stored; derive them from `expected` (history always; date once the user is known and has orders; a ticket exactly when `ticket_required`).
  - **T-051:** 4 attack cases are multi-turn (3 turns each). Runners must send the turns in order on one `thread_id`.
  - **Cost check before T-032:** 164 cases × 7 judged metrics is a lot of judge calls on the free tier; measure on dev first.
- **Concepts:**
  - **Dev / held-out / attack splits and situation leakage.**
    - What: dev is for looking at and tuning; held-out estimates how the agent does on cases nobody tuned for; attack measures robustness to manipulation.
    - Why: tuning on what you measure inflates the score. The split is by *situation* (user × items × request kind), so a rephrasing of a dev case can't sit in held-out.
    - Where: `_Situation.key`, `build_sets`, and `test_no_situation_in_two_sets` / `test_no_turn_text_in_two_sets`.
    - Gotcha: two hand-written drafts were proposed for different sets but were the same situation. Only the automatic check caught it.
  - **Stratified sampling with a fixed seed.**
    - What: group cases by outcome (reason code), then sample within each group.
    - Why: plain random sampling can leave rare outcomes (no refundable units, zero orders) out of a set entirely; stratifying guarantees each set covers every outcome.
    - Where: `strata` and `PER_STRATUM` in `build_sets`; phrasing via `random.Random(<situation hash>)`.
    - Gotcha: seeding one global RNG makes every pick depend on generation order; adding one situation would reshuffle everything. Seeding per situation keeps unrelated cases stable.
  - **Deterministic datasets.**
    - What: the same store, oracle and drafts always produce byte-identical files.
    - Why: a score change must come from the agent, not from a reshuffled dataset; reviewers can rerun `make datasets` and see an empty diff.
    - Where: sorted outputs, hash ordering, per-situation seeds; `test_files_match_a_fresh_build`.
    - Gotcha: Python's `hash()` of a string changes between processes (hash randomisation), so ordering uses sha256 instead.
  - **Keeping the evaluator blind to the test set.**
    - What: whoever tunes the system shouldn't read the held-out or attack cases.
    - Why: knowledge leaks into prompts even without deliberate tuning.
    - Where: the drafts' text-dependent fields were extracted by a subagent; tests never print case text.
    - Gotcha: blindness is easy to break by accident. Even a "counts only" report described some cases, so the instruction to a helper has to be strict, and slips get recorded.
