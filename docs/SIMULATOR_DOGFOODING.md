# What-If Claim Simulator — Dogfooding Report

**Date:** 2026-11-12
**Scope:** category tagging backfilled across all 8 real ground-truth documents (not just UIIC), then real scenarios run against 6 of the 8 through the actual API — classification, retrieval, and the deterministic rules engine, nothing mocked.

## Category tagging coverage, all 8 documents

Re-ran the structuring pass (now including treatment-category tagging) on the 7 documents that predated this feature. Tagging generalized well beyond UIIC, the only document it had been tested against before:

| Insurer | Relevant items (exclusion/waiting-period/sub-limit) | Tagged to one of the 18 seeded categories |
|---|---|---|
| Aditya Birla | 85 | 29 |
| Care Supreme | 71 | 17 |
| Max Bupa (Niva Bupa) | 89 | 26 |
| National Insurance | 79 | 18 |
| Star Health (Women Care) | 91 | 30 |
| Star Health (SuperStar) | 94 | 31 |
| United India | 70 | 19 |
| Universal Sompo | 86 | 24 |

20–35% tagged per document is expected and correct, not a shortfall: the 18 seeded categories cover common surgical/treatment scenarios on purpose (docs/BUILD_ORDER.md's rationale), not the full universe of permanent-exclusion line items ("breach of law", "dietary supplements") that nobody runs a claim simulation for.

## Scenarios run (real API, real documents)

| Document | Scenario | Result | Matches ground truth? |
|---|---|---|---|
| National Insurance | Hernia surgery, policy started 2024-01-01 | Payable ₹80,000. "Two year waiting period... Cleared on 2026-01-01." | ✅ — GT recorded National's hernia tier as the 2-year bucket |
| Care Supreme | Hernia surgery, policy started 2026-06-01 (recent) | Payable ₹0. "24 month waiting period... Clears on 2028-06-01." | ✅ — GT recorded Care Supreme's named-ailment waiting period as 24 months, confirmed label |
| Niva Bupa | Hernia surgery, policy started 2026-06-01 (recent) | Payable ₹0. "24-month specific waiting period... Clears on 2028-06-01." | ✅ — GT recorded hernia as 730 days (24mo), confirmed |
| Star SuperStar | Maternity normal delivery | Payable ₹150,000 (uncapped — both delivery sub-limits are conditional, correctly not force-applied). Two separate waiting-period facts (24mo general, 12mo under an optional cover) both correctly resolved as satisfied via independent calendar-month checks. One exclusion correctly flagged conditional, not zeroed. | ✅ — exercises multi-fact handling for the first time; nothing crashed or got conflated |
| Universal Sompo | Knee replacement, policy started 2023-01-01 | Payable ₹350,000. "36-month waiting period... Cleared on 2026-01-01." | Plausible — not independently re-verified against source text in this pass, but internally consistent |
| Aditya Birla | Knee replacement, policy started 2023-01-01 | Payable ₹350,000. "Joint Replacement Surgery listed with 24 month waiting period... Cleared on 2025-01-01." Two sub-limit facts correctly surfaced as warnings, not force-applied. | ✅ — confirms the category-specific lookup correctly isolates knee-replacement's own waiting period from Aditya Birla's separate, unrelated PED-uncertain fact (the headline finding from docs/GROUND_TRUTH_DATASET.md) rather than conflating the two |

## What this round established

1. **Category tagging generalizes.** It wasn't a UIIC-specific fluke — all 8 insurers' coverage items got sensibly tagged against the same 18-category vocabulary, despite wildly different clause phrasing (confirmed independently in docs/GROUND_TRUTH_DATASET.md's survey of raw category text).
2. **Multi-fact handling works.** Star SuperStar's maternity scenario is the first real test of a category with *two* waiting-period facts and *two* sub-limit facts simultaneously (base cover + an optional rider). Both resolved independently and correctly — no crash, no silent overwrite, no arbitrary "pick the first one."
3. **Category-specific isolation holds.** Aditya Birla has both a generic PED waiting period (genuinely unspecified in this document, correctly `uncertain` — see docs/GROUND_TRUTH_DATASET.md) and a specific, confirmed 24-month joint-replacement waiting period. The simulator correctly used the specific one for a knee-replacement scenario rather than conflating it with the unrelated PED fact.
4. **No new bugs found this round** — the one real bug this feature has produced (conditional sub-limits silently dropped) was already found and fixed in the previous session; this round re-confirmed the fix holds (Aditya Birla's and Star SuperStar's conditional sub-limits both correctly surfaced as warnings).

## What's still open

- ~~Universal Sompo's and Aditya Birla's exact waiting-period figures weren't independently re-derived from the source PDF in this pass~~ — **closed, 2026-12-11.** Spot-checked both directly against the source PDFs:
  - Universal Sompo: Section G.2.ii ("36 Months waiting period") lists "Joint Replacement due to Degenerative Condition" — matches the simulator's reported 36-month waiting period for the knee-replacement scenario.
  - Aditya Birla: Section D.2 ("Specified disease / procedure waiting period, Code-Excl02") sets a 24-month waiting period for its listed conditions, and the Orthopedic/Rheumatological table in that same list includes "Joint Replacement Surgery" — matches the simulator's reported 24-month waiting period.

  Both confirmed correct; no discrepancy found.
- No one has yet run their own real policy (not one of these 8 downloaded test documents) through the simulator end to end — the PRD's literal "internal dogfooding" ask (docs/BUILD_ORDER.md Milestone 3) is now partially done (8 documents, multiple insurers, multiple scenario types) but not with a genuinely independent real-world document outside this project's own test corpus. **Still open** — this needs a document from outside the project (same blocker as the validation-cohort goal), not something resolvable from inside the codebase.
- ~~Conditional sub-limits are never applied as a cap... worth deciding later whether the UI should more strongly steer the user~~ — **already handled.** `simulate_claim()` (`backend/app/services/simulator.py`) sets `has_unresolved_warning = True` whenever any conditional/uncertain exclusion, waiting period, or sub-limit is in play, and `SimulatorResultPanel` (`frontend/src/components/simulator-result-panel.tsx`) renders a persistent warning banner whenever that flag is set — confirmed by re-reading both, no gap found.
