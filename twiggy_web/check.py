"""Real loopback MCP, disposable accounts, local rules, in-process web client."""
import asyncio
from unittest.mock import patch

import httpx
from twiggy_mcp import check
from . import app as web


async def exercise(url):
    origin = "http://127.0.0.1:8005"
    with patch.object(web, "BACKEND", url), patch.object(web, "LLM", False):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web.app),
                                     base_url=origin) as client:
            assert (await client.get("/")).is_success
            assert (await client.get("/ui.js")).is_success
            assert (await client.post("/start")).status_code == 403
            client.headers.update({"Origin": origin, "X-Genie": "1"})
            assert (await client.post("/chat", json={"text":"cart"})).status_code == 401
            async def start():
                return (await client.post("/start")).raise_for_status().json()["session"]

            one, two = await start(), await start()
            assert one != two
            async def turn(text, key=one):
                import json
                reply = await client.post("/chat", headers={"X-Session":key}, json={"text":text})
                events = [json.loads(line) for line in reply.raise_for_status().text.splitlines()]
                assert not any("problem" in row for row in events), events
                calls = [row["tool"] for row in events if row.get("state")=="running"]
                return next(row for row in events if "answer" in row), events[-1], calls

            result, cart, calls = await turn("Spicy veg under ₹300 within 30 minutes, no peanuts")
            print("Matches",len(result["choices"]))
            assert result["choices"] and "search_dishes" in calls, result
            for dish in result["choices"]:
                assert dish["subtotal_inr"] < 300 and dish["eta_minutes"] <= 30
                assert "peanut" not in dish["allergens"]
            _, state, _ = await turn("add 1")
            assert state["cart"]["items"][0]["quantity"]==1
            assert not (await turn("cart",two))[1]["cart"]["items"]
            assert (await turn("quantity 2"))[1]["cart"] == state["cart"]
            assert (await turn("preview"))[1]["quote"]
            assert not (await turn("cancel"))[1]["quote"]
            assert "place_order" not in (await turn("confirm"))[2]
            assert (await turn("preview"))[1]["quote"]
            _, placed, calls = await turn("confirm")
            assert placed["order"] and not placed["cart"]["items"] and calls.count("place_order")==1
            assert "place_order" not in (await turn("confirm"))[2]
            assert placed["order"] in (await turn("status"))[0]["answer"]
            assert not (await turn("status",two))[1]["order"]
            print("PASS isolation, filters, budget, preview, cancel, confirm, repeat, status")


if __name__ == "__main__":
    with patch.object(check, "run_checks", exercise):
        asyncio.run(check.main())
    print("WEB_CHECK_OK")
