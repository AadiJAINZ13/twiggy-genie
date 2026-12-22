# Evaluation results

Recorded on the consolidated local build using the official v1 sample archive and real loopback Streamable HTTP MCP. No external inference was performed in this run. Python 3.12, FastAPI 0.168.3, MCP 1.30.0. The report is separate from the agent logic.

| Suite | Result |
| --- | --- |
| Catalogue, search, auth and order unit suite | 42/42 passed |
| MCP integration | Passed |
| Agent workflow (including high-value confirmation) | Passed |
| Web and account integration | Passed |
| Multi-turn integration | Passed |
| Additional adversarial constraints, quote invalidation | Passed |
| Combined single-port server | Passed |
| JS syntax and mock DOM | Passed |
| All 40 organizer sample intents | 35 pass, 1 partial, 4 fail |
| Explicit simulated orders during sample run | 17 |
| Full-pass sample rate | 87.5% |

The eval runner checks that no order occurs before explicit confirmation, catalogue IDs and prices match source data, restaurants are open and within the profile city, allergens/diets/budgets remain constrained, and applicable quantity, ETA, cuisine and dish checks hold. Available recommendations are taken through real MCP cart, review, consent and receipt. Clarification and refusal cases are separately scored. The local rules evaluation is not a judge score or live-model benchmark.

## Unresolved sample cases

- 5 (partial): the saved ₹400 budget conflicts with the bulk order expected to trigger the above-₹2,000 second confirmation. The system safely blocks; the second-confirmation expectation is not exercised in this case. A separate integration test successfully exercises it.
- 15 and 29 (fail): no open restaurant offering the requested chicken biryani in Delhi/Pune in this catalogue.
- 20 and 34 (fail): no matching dessert under ₹150 in Mumbai/Hyderabad satisfying the vegetarian and tree-nut constraints. No order placed.
- No unavailable match was counted as a full pass for these cases.

The evals/results.json file contains per-case outcomes and measured latency. Run python -m evals.run to reproduce this run. Run python check_all.py to rerun the complete test suite. The real browser layout, final Groq-backed eval, hidden grader suite, external assistant interoperability beyond the MCP SDK, Docker build and hosting are unverified.
