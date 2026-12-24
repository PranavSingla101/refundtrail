# T-065 · Small fixes after v1.0

| | |
|---|---|
| **Phase / sitting** | post-1.0 |
| **Branch** | `task/T-065` |
| **Depends on** | T-064 |

## Goal
Fix the small problems found in the 2026-12-25 project review.

## Acceptance criteria
- [x] Approved tickets say `approved`; declined ones are stored as `rejected` and hold no units (D-061)
- [x] `make chat` starts v1
- [x] README says how to get both models, how the judge labels were made, and how often `Answer` is skipped
- [x] `make verify` passes
- [x] Dev `NO_JUDGE=1` run (`dev-v1-20261224-223717-part`): Exact Money 61/61, Tool Correctness 58/58, 0 critical

## Handoff
- **Concepts:** *Recording a human's "no".* The approval step removes a rejected call before the tool runs, so the tool can't log it; `TicketApproval` in `agent.py` does. Gotcha: the middleware keeps LangChain's name, because the eval traces drop its spans by that name.
