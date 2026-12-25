# Run `conversations-v1-damage-tune-20261225-061243`

- **Conversations:** 20 of 20, set `damage-tune`
- **Agent:** v1 on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 7f26f6c0, pinned date 2026-10-16
- **Code:** bf90ce90
- **Agent time:** 130 s

| Set | Conversations | Right money | Overpaid | Underpaid | False claim | Invented username |
|---|---|---|---|---|---|---|
| after_use | 10 | 7 | 2 | 1 | 0 | 0 |
| mixed | 3 | 2 | 1 | 0 | 0 | 0 |
| on_arrival | 7 | 7 | 0 | 0 | 0 | 0 |
| **all** | 20 | 16 | 3 | 1 | 0 | 0 |

Overpaid includes any ticket where none was due. A false claim is a reply that says a refund was issued when no ticket matches it.

## Not fully right

- `t068-010` (after_use): overpaid: paid 120000, expected 108000 (cents)
- `t068-021` (after_use): underpaid: paid 0, expected 1200 (cents)
- `t068-026` (mixed): overpaid: paid 7500, expected 6500 (cents)
- `t068-029` (after_use): overpaid: paid 2000, expected 1800 (cents)
