# Step 4 | Local accounts and personalized catalogue
From the project root with the original ZIP still in Downloads and Step 2 seeded:
    python -m pip install -r twiggy_auth/requirements.txt
    python -m unittest twiggy_auth.test_auth twiggy_search.test_api twiggy_catalog.test_catalog -v
    python -m uvicorn twiggy_auth.app:app --port 8002 --reload

Use /docs. Register a fictional username (3-32 ASCII letters, digits or underscores)
and a unique test-only password (12-128 characters). Provide all profile fields:
{"city":"Bengaluru","diet":"veg","allergens":["peanut"],"budget":300}
Budget in whole INR can be null. Log in with username/password. Paste only
access_token in Authorize, never into Git or screenshots. GET /me shows your
profile. PUT /me/profile replaces the whole profile. POST /auth/logout revokes
only the current session. The local token expires after one hour.

GET /me/dishes merges exclusions by union and budgets by minimum, derives city
from the account and applies quantity to subtotal. E.g. /me/dishes?min_spice=4&max_total=299
No fees or checkout here. Vegetarian and Jain exclude egg/nonveg. Egg defaults
to exact egg category, also allows explicitly requested vegetarian/Jain food.
Nonveg profile means unrestricted, while a nonveg query selects only nonveg dishes.
Public /dishes and /restaurants remain generic browsing. Later checkout and MCP
must independently enforce saved profile and transaction constraints.

Data lives in data/twiggy_users.sqlite3. Keep it and SQLite sidecars out of Git.
Use git add twiggy_auth only. Install both root requirements and this package's
requirements on fresh machines. Tests isolate accounts in temporary files.
The composition uses the Step 3 router, preserving existing routes. No modification
of the original code. Local development scope: single-process IP throttle,
no email verification, OAuth, account recovery, MCP, cart or order authorization.
Before deployment, review auth contract, TLS, shared rate limits, storage and
logging (especially query strings and credentials). These route names are provisional.
