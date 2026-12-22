# Step 12 · Genie interface

Extract in the existing project root after Step 11. Run python -m step12.install from the active virtual environment. The installer checks the known Step 11 source versions, replaces only the two static assets and rolls back both if the checks fail. Node.js is optional for the syntax and mocked DOM checks; the Python integration checks run regardless. The existing backend and agent are unchanged.

Keep the MCP server on 8004 and the Step 11 web server on 8007 running. The server reads the assets from disk for each request; hard-refresh http://127.0.0.1:8007/account after STEP12_OK. Sign in again. There is no need to create another Groq key. If the server was stopped, use python -m step11.launch (or --local) and enter the existing key privately when requested.

The interface includes a responsive chat area, recommendation cards, current-turn MCP events, persistent-profile summary, cart review, and latest simulated order ID. The profile card reflects the last loaded/saved profile; backend revalidates profile constraints. Cart and order state come from existing responses. No dish photography is invented for the dataset. No purchase, real tracking or payment is performed.

Checks: static element bindings, JavaScript syntax, mocked DOM rendering and account + checkout integration. Browser visual inspection was unavailable in the build environment. Check desktop/mobile and send a screenshot. Existing limitations apply (single dish type per cart, simulated city center, no order history, reload requires login, no public deployment).
