# Twiggy Genie local web demo

Extract into the project root containing Steps 2–7 and the seeded catalogue. Use the existing virtual environment.

1. Run `python -m twiggy_web.check`. This uses the Step 6 loopback harness with the web test suite substituted for its original checks. It uses a temporary user database, local rules and the existing catalogue. It expects a first match above half the request budget, as in the supplied catalogue. Run `python -m twiggy_mcp.check` separately for the original MCP suite.
2. Keep `python -m uvicorn twiggy_mcp.app:app --port 8004 --no-access-log` running.
3. In a second terminal run `python -m uvicorn twiggy_web.app:app --port 8005 --no-access-log`. Open http://127.0.0.1:8005.

Select the spicy meal suggestion, add a dish and try doubling it. If the budget blocks the edit, review the original quantity. Cancel, type confirm and check that no order was placed. Review again, confirm and track. Only simulated orders are possible.

## Walkthrough

The browser posts a message. FastAPI identifies the conversation via a random session handle. The Step 7 agent connects to Step 6 with that user's bearer token and calls MCP tools. The response streams newline-delimited JSON with tool events, an answer and a refreshed cart. JavaScript renders untrusted text via textContent. A per-conversation lock prevents simultaneous turns. Step 7 handles consent and Step 6 validates the quote. Model tokens are not streamed.

Local rules are the default. If GENIE_USE_LLM=1 in the environment or project .env, Step 7 sends search messages to your configured GENIE_CHAT_URL using GENIE_API_KEY and GENIE_MODEL. Only enable with a trusted provider. Keep secrets out of Git. The badge indicates configuration, not provider health.

## Limits

Local single-worker demo only. Each fresh page's first message creates a new Bengaluru vegetarian account excluding peanuts. Reload loses access to the previous conversation. Demo accounts and simulated orders remain in the Step 6 database. One dish type per cart. Catalogue tags cannot establish allergy safety. Review unsupported preferences carefully. Before public deployment add durable account login, logout and cleanup, rate controls, HTTPS and deployment-specific origins. Test in real browsers and compare with the full competition brief.

AI assistance covered the web adapter, interface and integration checks. Record your own changes and verification in the project log.
