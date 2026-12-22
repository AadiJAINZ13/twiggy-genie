# Architecture

```mermaid
flowchart TD
    Browser[Genie browser] --> Web[Web adapter]
    External[External MCP client] --> MCP[Streamable HTTP MCP]
    Web --> Agent[Genie planner and state]
    Agent --> MCP
    MCP --> Commerce[FastAPI commerce]
    Commerce --> Catalog[(Read-only catalog SQLite)]
    Commerce --> Users[(User and order SQLite)]
    Web --> Commerce
```

## Key modules

| Component | Module | Responsibility |
| --- | --- | --- |
| Unified entry point | main.py | Route web, MCP and REST on one port |
| Seed | twiggy_catalog | Verify original ZIP, build and compare SQLite rows |
| Search | twiggy_search | Bound inputs, indexed catalogue queries, dietary and ETA filters |
| Identity | twiggy_auth | Argon2 password hashes, opaque hashed bearer tokens, profile scoping |
| Commerce | twiggy_orders | Revision-aware cart, quote and receipt transaction |
| MCP | twiggy_mcp | Strictly typed JSON input, bearer authentication and REST bridge |
| Agent | twiggy_genie, step10 | Search-only LLM plan, deterministic constraints, follow-up edits, explicit consent |
| Web | twiggy_web, step11 | Per-conversation in-memory session, NDJSON events, authenticated account UI |
| UI tests | step12 | Mock DOM checks, static assets |
| Evaluation | evals | Isolated public sample eval, adversarial and unified-server checks |

## Data model

- restaurants(id PK, city, cuisine, coordinates, open status); descriptions are stored but excluded from default reads.
- dishes(id PK, restaurant_id FK, price, preparation minutes, diet, jain flag, spice).
- dish_allergens(dish_id, allergen composite PK).
- users(id PK, username unique, password_hash, profile JSON).
- sessions(digest PK, user_id FK, expires).
- carts(owner PK/FK, revision, quantities JSON).
- checkout_quotes(owner PK/FK, quote_id unique, expires, snapshot JSON, profile JSON).
- orders(id PK, owner FK, quote_id unique, created, snapshot JSON).

## Order sequence

Search returns real catalogue IDs. The cart mutation uses the current revision. Preview checks prices, open restaurant, profile restrictions and requested ETA/budget. A preview expires after five minutes and is invalidated by cart/profile edits. The web agent requires an explicit confirmation command (two for totals above ₹2,000). The backend accepts explicit boolean consent and the owner's current quote. One transaction checks the snapshot and creates an order, and retry of a committed quote returns the same receipt. Time-based receipt status is simulated.

## Choices and trade-offs

SQLite is sufficient for the small supplied catalogue and makes local setup easy. BEGIN IMMEDIATE protects writes at the cost of concurrency. For production use a network database, persistent chat sessions, standard OAuth or scoped credentials, durable consent records, rate limiting by user and network, and audited sensitive event logging. The supplied metadata does not establish cross-contact safety; exclude known tags and never guarantee allergen-free food. Simulated city centers and 20 km/h straight-line travel are explicit approximations. Only one restaurant per backend cart; the Genie UI supports one dish type at a time. The LLM proposes structured search parameters only and has no purchase authority. Direct MCP callers must carry the user's requested constraints into calls and explicitly attest consent; the backend cannot infer a human's intent from a bearer token.

The final source consolidates prior steps. Old numbered packages are retained only for backwards-compatible modules/checks, and no numbered installer needs to run.
