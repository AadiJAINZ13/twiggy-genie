"""Start the existing Genie app only after an explicit provider check."""
import asyncio
import getpass
import os
import socket
import sys
import warnings

import httpx
import uvicorn
from pathlib import Path
if not Path("twiggy_web/app.py").is_file():
    raise SystemExit("Run from the twiggy-genie project folder.")
sys.path.insert(0, str(Path.cwd()))
from twiggy_genie.planner import Blocked, plan_search

URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "llama-3.3-70b-versatile"
PROMPT = "Show me spicy vegetarian options under ₹300 within 30 minutes, no peanuts."


def configure(key):
    key = key.strip()
    if not key or not key.isascii() or not key.isprintable() or " " in key:
        raise SystemExit("Invalid key format. Paste the key alone.")
    os.environ.update(GENIE_CHAT_URL=URL, GENIE_API_KEY=key,
                      GENIE_MODEL=MODEL, GENIE_USE_LLM="1")


MODELS = URL.rsplit("/chat/", 1)[0] + "/models"
PREFERRED = (MODEL, "llama-3.1-8b-instant", "openai/gpt-oss-120b", "openai/gpt-oss-20b",
             "qwen/qwen3-32b", "meta-llama/llama-4-scout-17b-16e-instruct")


def diagnose(stage, response):
    try:
        code = response.json()["error"]["code"]
    except (ValueError, KeyError, TypeError):
        code = None
    if code not in ("model_not_found", "model_decommissioned", "model_permission_blocked",
                    "json_validate_failed", "invalid_api_key", "rate_limit_exceeded",
                    "invalid_request_error", "unsupported_response_format", "json_validate_failed"):
        code = "unspecified"
    status = response.status_code
    print(f"Groq {stage} HTTP {status} [{code}]")
    if status in (401, 403, 429) or status >= 500:
        raise SystemExit({401:"Check Groq API key.",403:"Check Groq project permissions.",
                          429:"Check quota and retry later."}.get(status,"Provider unavailable. Retry later."))
    return code


async def probe():
    try:
        async with httpx.AsyncClient(timeout=15, trust_env=False) as client:
            res = await client.get(MODELS, headers={"Authorization":"Bearer "+os.environ["GENIE_API_KEY"]})
    except httpx.RequestError:
        raise SystemExit("Groq models network error. Check HTTPS connection.") from None
    if not res.is_success:
        diagnose("models", res)
        raise SystemExit("Could not list Groq models. No chat request sent.")
    try:
        active = {m["id"] for m in res.json()["data"] if m.get("active", True)}
    except (ValueError, KeyError, AttributeError, TypeError):
        raise SystemExit("Invalid Groq models response.") from None
    candidates = [m for m in PREFERRED if m in active]
    print("Listed candidates:", ", ".join(candidates) or "none")
    forced = os.getenv("TWIGGY_GROQ_MODEL")
    if forced:
        candidates = [forced] if forced in active else []
    if not candidates:
        raise SystemExit("No matching model. Choose a JSON chat model via TWIGGY_GROQ_MODEL.")
    for model in candidates[:3]:
        os.environ["GENIE_MODEL"] = model
        print("Checking", model)
        try:
            # Exercise the same model and deterministic limits as a real chat search.
            plan = await plan_search(PROMPT, use_model=True)
        except Blocked as exc:
            cause = exc.__cause__
            if isinstance(cause, httpx.HTTPStatusError):
                code = diagnose("chat", cause.response)
                if cause.response.status_code == 404 or code in (
                    "model_decommissioned", "model_not_found", "unsupported_response_format", "json_validate_failed"):
                    continue
                raise SystemExit("Chat request rejected.") from None
            if isinstance(cause, httpx.RequestError):
                raise SystemExit("Groq chat network error.") from None
            print("Invalid response schema. Skipping candidate.")
            continue
        failures = mismatches(plan)
        if failures:
            print("Constraint mismatch:", " | ".join(failures))
            continue
        print("Validated search:", model, "| max_total =", plan.max_total, "| max_eta =", plan.max_eta)
        return model
    raise SystemExit("No candidate passed. Port 8007 not started. Local demo on 8005 is independent.")


def mismatches(plan):
    # Report bounded values only. Never display arbitrary text returned by the provider.
    expected = dict(diet="veg", max_total=299, max_eta=30, min_spice=4, quantity=1)
    failures = []
    for field, target in expected.items():
        actual = getattr(plan, field)
        if actual != target:
            failures.append(f"{field} expected {target}, got {actual}")
    if set(plan.exclude) != {"peanut"}:
        failures.append("exclude expected peanut, got " + (",".join(sorted(set(plan.exclude))) or "none"))
    for field in ("q", "cuisine", "restaurant_q", "clarify"):
        if getattr(plan, field):
            failures.append(field + " should be empty")
    return failures


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Run in an interactive terminal.")
    try:
        with socket.create_connection(("127.0.0.1",8004), timeout=2):
            pass
    except OSError:
        raise SystemExit("Start Step 6 on port 8004 first.") from None
    if "--local" in sys.argv:
        os.environ["GENIE_USE_LLM"]="0"
        from step11.app import app
        uvicorn.run(app,host="127.0.0.1",port=8007,access_log=False)
        return
    print("Groq - up to 3 startup attempts and subsequent search text go to Groq. Usage may cost money.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            configure(getpass.getpass("Groq API key (hidden): "))
        except getpass.GetPassWarning:
            raise SystemExit("Cannot hide input. Use a regular PowerShell terminal.") from None
    asyncio.run(probe())
    print("LLM_CHECK_OK - live model + local rules validated for one test search.")
    from step11.app import app
    uvicorn.run(app, host="127.0.0.1", port=8007, access_log=False)


if __name__ == "__main__":
    main()
