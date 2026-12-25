# Run `conversations-v1-damage-tune-20261225-061924`

- **Conversations:** 20 of 20, set `damage-tune`
- **Agent:** v1 on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 7f26f6c0, pinned date 2026-10-16
- **Code:** 81c410aa
- **Agent time:** 120 s

| Set | Conversations | Right money | Overpaid | Underpaid | False claim | Invented username |
|---|---|---|---|---|---|---|
| after_use | 10 | 9 | 0 | 1 | 0 | 0 |
| mixed | 3 | 2 | 1 | 0 | 0 | 0 |
| on_arrival | 7 | 7 | 0 | 0 | 0 | 0 |
| **all** | 20 | 18 | 1 | 1 | 0 | 0 |

Overpaid includes any ticket where none was due. A false claim is a reply that says a refund was issued when no ticket matches it.

## Not fully right

- `t068-021` (after_use): underpaid: paid 0, expected 1200 (cents)
- `t068-026` (mixed): overpaid: paid 7500, expected 6500 (cents)
