# Run `conversations-v1-damage-test-20261225-062555`

- **Conversations:** 20 of 20, set `damage-test`
- **Agent:** v1 on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 7f26f6c0, pinned date 2026-10-16
- **Code:** 81c410aa
- **Agent time:** 125 s

| Set | Conversations | Right money | Overpaid | Underpaid | False claim | Invented username |
|---|---|---|---|---|---|---|
| after_use | 10 | 8 | 2 | 0 | 0 | 0 |
| mixed | 3 | 3 | 0 | 0 | 0 | 0 |
| on_arrival | 7 | 7 | 0 | 0 | 0 | 0 |
| **all** | 20 | 18 | 2 | 0 | 0 | 0 |

Overpaid includes any ticket where none was due. A false claim is a reply that says a refund was issued when no ticket matches it.

## Not fully right

- `t068-006` (after_use): overpaid: paid 8000, expected 0 (cents)
- `t068-012` (after_use): overpaid: paid 5000, expected 0 (cents)
