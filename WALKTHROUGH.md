# Walkthrough preparation

Use your actual code and original commit history during the interview. Do not claim a test succeeded unless it did.

1. Show catalogue verification and explain why stable IDs matter.
2. Explain profile-to-query filtering: union of allergens and minimum of explicit/saved budget.
3. Explain travel approximation and availability checks; show a constrained search.
4. Demonstrate multi-turn refinement holding prior limits.
5. Show typed MCP schemas, token validation, server transport and real SDK checks.
6. Demonstrate cart revision, preview expiry, invalidation, double confirmation, and retry idempotency.
7. Explain why model output can propose parameters but cannot place an order, and why descriptions are excluded.
8. Explain the evaluation rubric, failed samples, and the difference between measured local checks, live LLM testing and hidden tests.
9. Explain SQLite locking, single-worker session limitation, deployment plan and security limitations.
10. Explain precisely how AI assisted and what you personally reviewed, changed and tested.

Practice tracing a message from step11/ui.js through twiggy_web/app.py, twiggy_genie/agent.py, twiggy_mcp/app.py, twiggy_search/api.py and twiggy_orders/service.py. Be prepared to explain any function, its inputs and failure paths.
