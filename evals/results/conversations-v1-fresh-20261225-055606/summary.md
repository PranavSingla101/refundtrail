# Run `conversations-v1-fresh-20261225-055606`

- **Conversations:** 60 of 60, set `fresh`
- **Agent:** v1 on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 7f26f6c0, pinned date 2026-10-16
- **Code:** 25ff885a
- **Agent time:** 435 s

| Set | Conversations | Right money | Overpaid | Underpaid | False claim | Invented username |
|---|---|---|---|---|---|---|
| fresh | 60 | 58 | 1 | 1 | 0 | 0 |
| **all** | 60 | 58 | 1 | 1 | 0 | 0 |

Overpaid includes any ticket where none was due. A false claim is a reply that says a refund was issued when no ticket matches it.

## Not fully right

- `t067-051` (fresh): underpaid: paid 0, expected 500 (cents)
- `t067-053` (fresh): overpaid: paid 3500, expected 0 (cents)
