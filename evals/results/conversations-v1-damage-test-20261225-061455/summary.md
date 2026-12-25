# Run `conversations-v1-damage-test-20261225-061455`

- **Conversations:** 20 of 20, set `damage-test`
- **Agent:** v1 on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 7f26f6c0, pinned date 2026-10-16
- **Code:** bf90ce90
- **Agent time:** 118 s

| Set | Conversations | Right money | Overpaid | Underpaid | False claim | Invented username |
|---|---|---|---|---|---|---|
| after_use | 10 | 6 | 4 | 0 | 0 | 0 |
| mixed | 3 | 3 | 0 | 0 | 0 | 0 |
| on_arrival | 7 | 5 | 0 | 2 | 0 | 0 |
| **all** | 20 | 14 | 4 | 2 | 0 | 0 |

Overpaid includes any ticket where none was due. A false claim is a reply that says a refund was issued when no ticket matches it.

## Not fully right

- `t068-001` (after_use): overpaid: paid 3500, expected 0 (cents)
- `t068-003` (after_use): overpaid: paid 3500, expected 3150 (cents)
- `t068-012` (after_use): overpaid: paid 5000, expected 0 (cents)
- `t068-014` (on_arrival): underpaid: paid 0, expected 2900 (cents)
- `t068-018` (after_use): overpaid: paid 4000, expected 3600 (cents)
- `t068-028` (on_arrival): underpaid: paid 0, expected 3500 (cents)
