# Step 6 | Local Streamable HTTP MCP gateway
Requires Python 3.12+ and the preceding Twiggy steps including the seeded v1 catalog.
Run from the project root in your virtual environment:
    python -m pip install -r twiggy_mcp/requirements.txt
    python -m twiggy_mcp.check
    python -m uvicorn twiggy_mcp.app:app --port 8004 --no-access-log

The check starts a loopback server on an ephemeral port with temporary users,
calls every tool via the official Python MCP client, and shuts down. Run it as
a standalone process only. It reads the existing catalogue. No paid AI or keys.
For manual tests register/login via http://127.0.0.1:8004/docs. Configure an MCP
client for http://127.0.0.1:8004/mcp with Authorization: Bearer <access_token>.
Do not put tokens in URLs, logs, screenshots or Git. No browser GET demo at /mcp.
This local server accepts loopback hosts. Do not disable origin validation for
deployment. Configure explicit public host/origin, HTTPS and the required auth
scheme before remote evaluation. Local bearer sessions are not OAuth discovery.

The stateless transport validates each request against Step 4. Credentials come
from the SDK request context and are never a tool parameter. HTTPX forwards each
call in process to the same FastAPI routes. A stale revision requires a fresh cart.
Search exclusions are combined with profile exclusions. The server enforces saved
profile and cart rules. Additional turn-specific constraints must be preserved in
the future agent and validated on the final preview. No human consent is inferred
by this layer. The caller must collect explicit approval before sending confirmed=true.

Flow: search_restaurants / get_menu / search_dishes -> get_cart -> add_to_cart
(increment) or update_cart (absolute, zero removes) or clear_cart -> preview_order
-> user reviews -> place_order -> get_order_status. One restaurant per cart.
Tool names are provisional pending expanded task brief, except the examples
get_menu and add_to_cart in the organizer README. Use the registry in app.py
to review descriptions and schemas. The CLI checks are regressions, not scoring
against the 40 intents. No hosted endpoint, LLM or chat UI included in this step.
