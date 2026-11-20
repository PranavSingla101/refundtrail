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
- [ ] `make verify` passes
- [ ] `make datasets` twice gives no `git diff` (deterministic)
- [ ] A test recomputes every case's `expected` with the oracle and finds no difference
- [ ] A test shows no `situation` appears in two sets, and no turn text appears in two sets
- [ ] Every `ReasonCode` appears in dev and in held-out (the attack set covers what its drafts cover)
- [ ] `user155` exists: the same item in an in-window order and an expired order (D-026 follow-up)
- [ ] The coordinator's context never contained held-out or attack turn text (the subagent's report has counts only)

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
- **Check results:** (paste the `make verify` summary and card-specific checks)
- **Deviations from the card:**
- **Requests for other files / contracts:**
- **Follow-ups:**
- **Concepts:** (for each: what it is · why we used it · where it is in the code · one gotcha)
