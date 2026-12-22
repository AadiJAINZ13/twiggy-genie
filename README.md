# Twiggy Genie

A simulated food-ordering assistant using the official v1 catalogue, FastAPI commerce endpoints, a remote-capable Streamable HTTP MCP server, and a responsive web chat. Purchases are simulated. Menu tags cannot establish allergy safety.

## Start locally

Python 3.12 tested here. The earlier Windows project used Python 3.14. The final bundle includes the verified catalogue and original organizer ZIP for reproducibility in this private copy. Keep the organizer archive in `data/` to run the sample evaluations and rebuild the catalogue. Check organizer redistribution terms before publishing it.

From this directory in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m twiggy_catalog
.\.venv\Scripts\python.exe run.py --local
```

Open http://127.0.0.1:8010/account, create an account, and sign in. Register a username (3–32 ASCII letters/digits/underscores), password (at least 12 characters), city, diet, optional maximum budget and allergens. Account preferences and cart persist in the local user database. A new browser refresh requires sign-in again. Local rules do not call a provider.

For Groq mode, use `python run.py` and enter the API key at the hidden prompt. The launcher discovers available models and verifies a synthetic search before starting. It uses the same deterministic constraints as the real agent. Provider searches may incur costs and send your search text to the provider. Avoid sensitive information. Preserve keys privately. Alternatively set the four GENIE variables in a private .env (see .env.example).

The unified server exposes the web app at `/account`, Swagger at `/docs`, health at `/health`, and remote MCP at `/mcp`. Registration/login are available at `POST /auth/register`, `POST /auth/login`, with per-user bearer tokens. A real MCP SDK client can connect using that token in its Authorization header. OAuth discovery and integrations requiring OAuth are not implemented.

## Try the workflow

- Register a Bengaluru vegetarian profile excluding peanuts.
- Search "spicy veg under ₹300 within 30 minutes no peanuts".
- Refine with "sirf dosa dikhao". Add a match.
- Try "make it two". Budget is checked using quantity and the stored dish price.
- Review, cancel, attempt confirmation (must reject), review again, confirm, and track.
- Log in as a different user and verify their cart is separate.

A saved cart recovered after re-login must be cleared before using a new chat to order, so transient constraints from the previous chat cannot be silently forgotten.

## Tests and evidence

Run `python check_all.py` for the regression suite, real loopback MCP tests, combined-server integration, and 40 public sample intents. Node is optional for JS syntax and mocked DOM checks. `python -m evals.run` reproduces the public-sample local-rule result as `evals/results.json`. Optional `python -m evals.run --llm --output evals/llm-results.json` requires GENIE_CHAT_URL, GENIE_MODEL and GENIE_API_KEY in the process environment; this makes live model calls. The published JSON is local-rule evidence only, not a measured LLM or hidden-test score. Each eval account is isolated and temporary. See EVALUATION.md.

## Deployment preparation

A Dockerfile and .env.example are provided, but no hosting service or HTTPS endpoint was created or tested in this build. Docker is unavailable in the build environment. Retain a persistent writable volume at /state (owned by UID 10001); mount the user DB there. The seed archive must be available at image-build time. Do not publish secrets or user DBs. For public hosting set the exact HTTPS origin in TWIGGY_PUBLIC_ORIGIN, configure HTTPS termination and a host-preserving reverse proxy, and run a single worker. Allow streamed responses without buffering; expose /mcp on the same origin. Configure GENIE_USE_LLM=1 plus provider variables using host secrets. Check HTTPS account creation, login, streaming, raw MCP initialize/list/call, and link access in an incognito browser. Local development uses no TLS. Public deployment needs platform-specific health checks, capacity tests, abuse prevention and persistent storage. Setup requires a host and provider credentials; no live URL is claimed.

## Feature status

| Feature | Status |
| --- | --- |
| Catalogue/seed | Verified v1 IDs and values |
| Profile-scoped commerce, quotes, lifecycle | Tested |
| Streamable HTTP MCP and ten typed tools | Tested over loopback |
| Genie web chat, streaming tool events, cart | Tested integration and mocked DOM |
| External model | Prior Windows screenshot shows provider connected; final build uses mock/local tests here |
| Conversation refinement | Selected English/Hinglish edits; single dish type in Genie |
| Evals | 40 public samples, reproducible script |
| Public deployment and external assistant OAuth | Deployment preparation only; OAuth absent |

## AI usage log

ChatGPT assisted in designing modules, code, tests, debugging, and documentation. The entrant must review and understand all submitted work and document their actual use and changes. This bundle is a candidate build. Keep the original competition repo and real commit history; do not fabricate dates. The full expanded official brief and exact endpoint/tool specifications were not supplied in this chat, so compare them before submission. The official dataset README and scoring screenshot were used. No claim of top-20 ranking or hidden-test success is made.
