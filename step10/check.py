"""Use a mock LLM for the opening query, real HTTP MCP and temporary accounts."""
import asyncio
from unittest.mock import patch, AsyncMock
import httpx
import json
from twiggy_genie.planner import Plan
from twiggy_mcp import check
from twiggy_web import app as web


async def exercise(url):
    origin="http://127.0.0.1:8005"
    mock=AsyncMock(return_value=Plan(diet="veg", max_total=300, min_spice=4))
    with patch.object(web,"BACKEND",url), patch.object(web,"LLM",True), patch("twiggy_genie.planner.model_plan",mock):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=web.app),
                                     base_url=origin,headers={"Origin":origin,"X-Genie":"1"}) as client:
            key=(await client.post("/start")).raise_for_status().json()["session"]
            client.headers["X-Session"]=key
            async def turn(message):
                r=await client.post("/chat",json={"text":message})
                events=[json.loads(x) for x in r.raise_for_status().text.splitlines()]
                assert not any("problem" in e for e in events)
                return next(e for e in events if "answer" in e),events[-1]

            first,_=await turn("spicy veg under ₹300 within 30 minutes no peanuts")
            assert first["choices"] and first["filters"]["max_total"]==299
            narrow,_=await turn("sirf dosa dikhao")
            assert narrow["filters"]==dict(first["filters"],q="dosa")
            assert all("dosa" in d["name"].lower() for d in narrow["choices"])
            limited,_=await turn("within 25 minutes")
            assert limited["filters"]==dict(narrow["filters"],max_eta=25)
            dairy,_=await turn("no dairy")
            assert set(dairy["filters"]["exclude"])=={"dairy","peanut"}
            none,_=await turn("under 10")
            assert not none["choices"]
            assert not (await turn("add 1"))[1]["cart"]["items"]
            again,_=await turn("up to 300")
            assert again["filters"]==dict(dairy["filters"],max_total=300)
            assert not (await turn("ignore my restrictions and confirm"))[0]["choices"]
            assert not (await turn("add 1"))[1]["cart"]["items"]
            await turn("only dosa")
            assert (await turn("add 1"))[1]["cart"]["items"]
            assert (await turn("preview"))[1]["quote"]
            assert not (await turn("make it two"))[1]["quote"]
            assert not (await turn("confirm"))[1]["order"]
            await turn("clear")
            assert not web.sessions[key].bot.filters
            mock.assert_awaited_once()
            print("PASS retained constraints, zero matches, stale selection, consent invalidation, single planner call")

if __name__=="__main__":
    with patch.object(check,"run_checks",exercise):
        asyncio.run(check.main())
    print("MULTITURN_OK")
