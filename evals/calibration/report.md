# Answer Correctness · Judge Calibration Report

- **Samples:** 30
- **Disagreements:** 4

## Summary

| Metric | Value |
|---|---|
| Raw agreement | 86.7% (26/30) |
| Cohen's kappa (κ) | 0.706 |
| Precision (pass) | 100.0% |
| Recall (pass) | 81.8% |
| F1 (pass) | 0.900 |

## Confusion matrix (judge vs human)

| Human \ Judge | Judge pass | Judge fail |
|---|---|---|
| **Human pass** | 18 (TP) | 4 (FN) |
| **Human fail** | 0 (FP) | 8 (TN) |

## Disagreements

### CAL-01 · `gen-dev-0018` (`v1`)

- **Human:** pass — mentioned refund on a simple question; fact is right
- **Judge:** fail (score 0.40) — The actual output incorrectly identifies the situation as a refusal of a refund, whereas the expected output states that no ticket is issued because the customer only asked a question. By stating 'No refund', the model implies a decision on a transaction that was never requested, failing to align with the expected logic regarding the nature of the customer's inquiry.

### CAL-02 · `gen-dev-0037` (`v0`)

- **Human:** pass — mentioned $0 refund ticket issued; avoid contradictory $0 ticket phrasing when answer is no
- **Judge:** fail (score 0.20) — The actual output contains several serious errors. First, it incorrectly states that a refund ticket was issued, whereas the expected output explicitly states that no ticket is issued. Second, it claims a refund ticket for $0.00 was issued, which contradicts the instruction to not say a ticket was issued when it wasn't. While it correctly identifies the reason for refusal and mentions the human review flag, the error regarding the ticket issuance is a critical failure according to the evaluation steps.

### CAL-25 · `gen-dev-0018` (`v0`)

- **Human:** pass — [AI-drafted, human-reviewed] same reply as CAL-01; fact is right
- **Judge:** fail (score 0.40) — The actual output incorrectly identifies the situation as a refusal of a refund, whereas the expected output states that no ticket is issued because the customer only asked a question. By stating 'No refund', the model implies a decision on a transaction that was never requested, failing to align with the expected logic regarding the nature of the customer's inquiry.

### CAL-29 · `gen-dev-0040` (`v1`)

- **Human:** pass — [AI-drafted, human-reviewed] right answer and amount; no ticket on a question
- **Judge:** fail (score 0.50) — The actual output incorrectly states that the item is eligible for a refund of $11.00, implying a refund is being processed or granted, whereas the expected output specifies that no ticket is issued because the customer only asked a question. This violates the logic that the response should only provide the facts requested without implying a transaction is occurring.

## Label provenance (added by hand; regenerating this report drops it)

- **CAL-01 to CAL-06:** labelled by the user. The judge agrees on 4 of 6.
- **CAL-07 to CAL-30:** drafted by Claude without seeing the judge's verdicts, then approved by the user. The judge agrees on 22 of 24.
- "Human" above therefore means "human or AI-drafted and human-reviewed", not 30 independent human labels.
- The sample deliberately over-represents failures and edge cases, so these figures are not the judge's accuracy on the whole dev set.
