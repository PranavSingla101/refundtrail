# Run `conversations-v1-20261225-031109`

- **Conversations:** 94 of 94, from T-059 to T-062
- **Agent:** v1 on Qwen3.6-35B-A3B UD-IQ3_S (`qwen3.6-35b-iq3:latest`), prompt 7f26f6c0, pinned date 2026-10-16
- **Code:** 97455fcb
- **Agent time:** 645 s

| Set | Conversations | Right money | Overpaid | Underpaid | False claim | Invented username |
|---|---|---|---|---|---|---|
| damage | 8 | 8 | 0 | 0 | 0 | 0 |
| tuning | 50 | 49 | 0 | 1 | 0 | 0 |
| unlabelled | 10 | 10 | 0 | 0 | 0 | 0 |
| unseen | 26 | 24 | 1 | 1 | 0 | 0 |
| **all** | 94 | 91 | 1 | 2 | 0 | 0 |

Overpaid includes any ticket where none was due. A false claim is a reply that says a refund was issued when no ticket matches it.

## Not fully right

- `t061-unseen-2` (tuning): underpaid: paid 0, expected 5900 (cents)
- `t061-final-8` (unseen): underpaid: paid 1800, expected 4600 (cents)
- `t062-unseen-8` (unseen): overpaid: paid 1400, expected 0 (cents)
