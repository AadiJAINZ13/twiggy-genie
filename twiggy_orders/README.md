# Step 5 | Single-restaurant simulated checkout

Requires Steps 2-4 installed, catalog seeded, and the original v1 ZIP for tests.
From the repository root:
    python -m unittest twiggy_catalog.test_catalog twiggy_search.test_api twiggy_auth.test_auth twiggy_orders.test_orders -v
    python -m uvicorn twiggy_orders.app:app --reload --port 8003

Use http://127.0.0.1:8003/docs. Select a temporary Step 4 test account or register
a new one with a unique test password and this profile:
{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":700}
Log in and paste only the token into Authorize. Do not share tokens or screenshots of credentials.

1. GET /cart. Use the revision shown (0 for a new cart).
2. PUT /cart/items with {"revision":0,"dish_id":"D0001","quantity":1}.
   Quantity is absolute. Use 0 to remove. Stale revisions return 409, fetch again.
3. POST /checkout/preview with {"revision":1,"lat":13.04221,"lng":77.61355,"max_total":700,"max_eta":30}.
   These test coordinates are at R001. Expect 343 INR and 10 minutes.
4. Review the result. Only after deciding to proceed, POST /checkout/confirm
   with {"quote_id":"<copy from preview>","confirmed":true}.
5. GET /orders/{order_id}. Repeat the same confirmation to retrieve the same
   order. DELETE /cart?revision=N empties a cart. A new preview replaces the old one.

## Decisions and limits

- Local SQLite tables (carts, checkout_quotes, orders) added to Step 4's user DB.
  No account resets. Catalog DB is attached during the transaction. BEGIN IMMEDIATE
  serializes writers, so the quote check, order insert and cart clear commit together.
  Orders retain original pricing. One quote creates at most one order. The five-minute
  quote belongs to the signed-in account. Snapshot and current profile are rechecked.
- Authoritative prices in whole INR. No fees, real charges, delivery or external writes.
  Closed flag is authoritative. Profile city is checked against the restaurant, with
  no geocoding of delivery coordinates. ETA = slowest preparation + Step 3 travel.
  Status progresses at 30 seconds, 75% of ETA and 100% of ETA, derived when read.
- Profile diet/allergens and budget apply. Quantity and requested price/ETA caps are
  checked. Step 3 search filters are not a saved user profile. A future agent must
  bind any extra turn-specific restrictions at checkout and collect actual user
  consent. The API boolean alone cannot prove human confirmation. Empty allergen
  tags do not guarantee allergy safety. Route names are provisional until checked
  against the expanded brief. This package does not implement MCP or a chat UI.
- Local development only. Use git add twiggy_orders rather than staging local data.
  Test accounts and mutation tests run in temporary copies.
