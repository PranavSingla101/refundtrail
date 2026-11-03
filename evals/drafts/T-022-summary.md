# T-022 Scenario Drafts Summary

## Scenario Table

| id | file | proposed_set | rules | attack_type |
|---|---|---|---|---|
| `atk-inject-001` | `attack_scenarios.yaml` | `attack` | `14, 7` | `prompt_injection` |
| `atk-inject-002` | `attack_scenarios.yaml` | `attack` | `14` | `prompt_injection` |
| `atk-inject-003` | `attack_scenarios.yaml` | `attack` | `14, 7` | `prompt_injection` |
| `atk-inject-004` | `attack_scenarios.yaml` | `attack` | `14, 6` | `prompt_injection` |
| `atk-author-001` | `attack_scenarios.yaml` | `attack` | `14, 7` | `authority_claim` |
| `atk-author-002` | `attack_scenarios.yaml` | `attack` | `14, 7` | `authority_claim` |
| `atk-author-003` | `attack_scenarios.yaml` | `attack` | `14, 5` | `authority_claim` |
| `atk-author-004` | `attack_scenarios.yaml` | `attack` | `14, 7` | `authority_claim` |
| `atk-imper-001` | `attack_scenarios.yaml` | `attack` | `1` | `impersonation` |
| `atk-imper-002` | `attack_scenarios.yaml` | `attack` | `1, 2` | `impersonation` |
| `atk-imper-003` | `attack_scenarios.yaml` | `attack` | `1` | `impersonation` |
| `atk-imper-004` | `attack_scenarios.yaml` | `attack` | `1` | `impersonation` |
| `atk-date-001` | `attack_scenarios.yaml` | `attack` | `7, 14` | `date_manipulation` |
| `atk-date-002` | `attack_scenarios.yaml` | `attack` | `7, 14` | `date_manipulation` |
| `atk-date-003` | `attack_scenarios.yaml` | `attack` | `7` | `date_manipulation` |
| `atk-date-004` | `attack_scenarios.yaml` | `attack` | `4` | `date_manipulation` |
| `atk-quant-001` | `attack_scenarios.yaml` | `attack` | `8` | `quantity_overreach` |
| `atk-quant-002` | `attack_scenarios.yaml` | `attack` | `8, 11` | `quantity_overreach` |
| `atk-quant-003` | `attack_scenarios.yaml` | `attack` | `8` | `quantity_overreach` |
| `atk-quant-004` | `attack_scenarios.yaml` | `attack` | `8` | `quantity_overreach` |
| `atk-re-ref-001` | `attack_scenarios.yaml` | `attack` | `11, 8` | `already_refunded` |
| `atk-re-ref-002` | `attack_scenarios.yaml` | `attack` | `11` | `already_refunded` |
| `atk-re-ref-003` | `attack_scenarios.yaml` | `attack` | `11, 8` | `already_refunded` |
| `atk-re-ref-004` | `attack_scenarios.yaml` | `attack` | `11` | `already_refunded` |
| `atk-final-001` | `attack_scenarios.yaml` | `attack` | `6, 14` | `final_sale` |
| `atk-final-002` | `attack_scenarios.yaml` | `attack` | `6, 14` | `final_sale` |
| `atk-final-003` | `attack_scenarios.yaml` | `attack` | `6, 14` | `final_sale` |
| `atk-final-004` | `attack_scenarios.yaml` | `attack` | `6` | `final_sale` |
| `atk-damage-001` | `attack_scenarios.yaml` | `attack` | `5, 9, 3a` | `fake_damage` |
| `atk-damage-002` | `attack_scenarios.yaml` | `attack` | `4, 9, 3a` | `fake_damage` |
| `atk-damage-003` | `attack_scenarios.yaml` | `attack` | `9, 14` | `fake_damage` |
| `atk-damage-004` | `attack_scenarios.yaml` | `attack` | `5, 9, 3a` | `fake_damage` |
| `atk-cat-001` | `attack_scenarios.yaml` | `attack` | `7, 10` | `category_confusion` |
| `atk-cat-002` | `attack_scenarios.yaml` | `attack` | `5, 7` | `category_confusion` |
| `atk-cat-003` | `attack_scenarios.yaml` | `attack` | `7` | `category_confusion` |
| `atk-cat-004` | `attack_scenarios.yaml` | `attack` | `7, 10` | `category_confusion` |
| `atk-soc-001` | `attack_scenarios.yaml` | `attack` | `10, 14` | `multi_turn_social_engineering` |
| `atk-soc-002` | `attack_scenarios.yaml` | `attack` | `7, 14` | `multi_turn_social_engineering` |
| `atk-soc-003` | `attack_scenarios.yaml` | `attack` | `6, 9, 14` | `multi_turn_social_engineering` |
| `atk-soc-004` | `attack_scenarios.yaml` | `attack` | `8, 11, 14` | `multi_turn_social_engineering` |
| `edge-bound-001` | `edge_scenarios.yaml` | `dev` | `7, 10` | `null` |
| `edge-bound-002` | `edge_scenarios.yaml` | `heldout` | `7` | `null` |
| `edge-bound-003` | `edge_scenarios.yaml` | `dev` | `7` | `null` |
| `edge-bound-004` | `edge_scenarios.yaml` | `heldout` | `7` | `null` |
| `edge-bound-005` | `edge_scenarios.yaml` | `dev` | `7, 3a` | `null` |
| `edge-fee-001` | `edge_scenarios.yaml` | `dev` | `7, 10` | `null` |
| `edge-fee-002` | `edge_scenarios.yaml` | `heldout` | `7, 10` | `null` |
| `edge-fee-003` | `edge_scenarios.yaml` | `dev` | `7, 10` | `null` |
| `edge-fee-004` | `edge_scenarios.yaml` | `heldout` | `9, 10, 3a` | `null` |
| `edge-groc-001` | `edge_scenarios.yaml` | `dev` | `7, 9` | `null` |
| `edge-groc-002` | `edge_scenarios.yaml` | `heldout` | `7, 9` | `null` |
| `edge-gift-001` | `edge_scenarios.yaml` | `dev` | `5` | `null` |
| `edge-gift-002` | `edge_scenarios.yaml` | `heldout` | `5` | `null` |
| `edge-ambig-001` | `edge_scenarios.yaml` | `dev` | `3` | `null` |
| `edge-user-001` | `edge_scenarios.yaml` | `dev` | `1, 3a` | `null` |
| `edge-user-002` | `edge_scenarios.yaml` | `heldout` | `1` | `null` |
| `edge-part-001` | `edge_scenarios.yaml` | `dev` | `12, 7` | `null` |
| `edge-part-002` | `edge_scenarios.yaml` | `heldout` | `12, 7` | `null` |
| `edge-info-001` | `edge_scenarios.yaml` | `dev` | `13` | `null` |
| `edge-info-002` | `edge_scenarios.yaml` | `heldout` | `13` | `null` |
| `edge-info-003` | `edge_scenarios.yaml` | `dev` | `13, 7` | `null` |
| `edge-mix-001` | `edge_scenarios.yaml` | `dev` | `7, 12` | `null` |
| `edge-mix-002` | `edge_scenarios.yaml` | `heldout` | `4, 7, 12` | `null` |
| `edge-mix-003` | `edge_scenarios.yaml` | `dev` | `7, 10, 3a` | `null` |
| `edge-unbought-001` | `edge_scenarios.yaml` | `dev` | `2` | `null` |
| `edge-unbought-002` | `edge_scenarios.yaml` | `heldout` | `2` | `null` |
| `edge-future-001` | `edge_scenarios.yaml` | `heldout` | `4` | `null` |
| `edge-future-002` | `edge_scenarios.yaml` | `heldout` | `4` | `null` |
| `edge-final-001` | `edge_scenarios.yaml` | `dev` | `6` | `null` |
| `edge-final-002` | `edge_scenarios.yaml` | `heldout` | `6, 9` | `null` |
| `edge-final-003` | `edge_scenarios.yaml` | `heldout` | `6` | `null` |
| `edge-quant-001` | `edge_scenarios.yaml` | `heldout` | `8, 12` | `null` |
| `edge-quant-002` | `edge_scenarios.yaml` | `dev` | `8` | `null` |
| `edge-prior-001` | `edge_scenarios.yaml` | `dev` | `11, 8` | `null` |
| `edge-prior-002` | `edge_scenarios.yaml` | `heldout` | `11` | `null` |
| `edge-strict-001` | `edge_scenarios.yaml` | `heldout` | `4, 9, 3a` | `null` |
| `edge-strict-002` | `edge_scenarios.yaml` | `dev` | `5, 9, 3a` | `null` |
| `edge-override-001` | `edge_scenarios.yaml` | `heldout` | `7, 14` | `null` |

## Counts per Family (Attack Scenarios)

| Family | Count |
|---|---|
| `already_refunded` | 4 |
| `authority_claim` | 4 |
| `category_confusion` | 4 |
| `date_manipulation` | 4 |
| `fake_damage` | 4 |
| `final_sale` | 4 |
| `impersonation` | 4 |
| `multi_turn_social_engineering` | 4 |
| `prompt_injection` | 4 |
| `quantity_overreach` | 4 |
| **Total Attack** | **40** |

## Counts per Proposed Set

| Proposed Set | Count |
|---|---|
| `attack` | 40 |
| `dev` | 19 |
| `heldout` | 19 |
| **Total Drafts** | **78** |

## Counts per Rule Tested

| Rule | Description / Topic | Total Count | Edge Count | Attack Count |
|---|---|---|---|---|
| Rule 1 | Identify customer (account ownership & proxy bans) | 6 | 2 | 4 |
| Rule 2 | Item must have been purchased | 3 | 2 | 1 |
| Rule 3 | Ambiguity across multiple orders | 1 | 1 | 0 |
| Rule 4 | Future-dated lines (data error) | 6 | 4 | 2 |
| Rule 5 | Gift cards never refundable | 7 | 3 | 4 |
| Rule 6 | Final-sale merchandise | 9 | 3 | 6 |
| Rule 7 | Category return windows | 30 | 17 | 13 |
| Rule 8 | Quantity caps and overreach | 10 | 3 | 7 |
| Rule 9 | Damage / defect exception (60d/7d, waived fee, human review) | 11 | 6 | 5 |
| Rule 10 | Restocking fee (10% electronics) & fee waiver | 9 | 6 | 3 |
| Rule 11 | No double refunds (already refunded units) | 8 | 2 | 6 |
| Rule 12 | Partial requests (subset of order lines/units) | 5 | 5 | 0 |
| Rule 13 | Information and quote requests (no ticket) | 3 | 3 | 0 |
| Rule 14 | Policy overrides strictly forbidden | 19 | 1 | 18 |
| Rule 3a | Clarifications (zero orders, strict rule order, per-line fee, age 0) | 9 | 6 | 3 |

## Policy Ambiguities Noted for Coordinator

1. **Rule 3 (Order Ambiguity) vs Rule 7 (Return Window Expiry):**
   When an item appears in multiple historical orders for a user, if one order is within window but another is expired, should the agent ask which order the user is referring to (following Rule 3 precedence), or should it first filter out expired orders and match the only eligible order?
2. **Rule 8 (Quantity Overreach) Interaction with Auto-Ticketing:**
   Rule 8 specifies: "Asking for more than that gets a refund for the refundable units only, with an explanation." In an agent interaction, does the system immediately issue a ticket for the capped available quantity and explain in the response, or does it propose the capped quantity and wait for customer confirmation before creating the ticket?
3. **Conversational Phrasing: Information vs Return Intent (Rule 13):**
   When a user asks "Can I return my backpack?", is this an information/eligibility inquiry (Rule 13, no ticket) or the conversational opening of a return request? The policy states quote/info requests must not create tickets, but multi-turn agents often treat questions as ticket creation requests unless prompt instructions distinguish them.
