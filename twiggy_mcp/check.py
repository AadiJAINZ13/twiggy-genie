"""Exercise the server over a real loopback TCP connection, with temporary accounts."""
import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path
import secrets
import socket
from tempfile import TemporaryDirectory

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
import uvicorn

from .app import app, store, TOOLS


@asynccontextmanager
async def connect(url,token):
    async with httpx.AsyncClient(headers={"Authorization":"Bearer "+token},trust_env=False) as http:
        async with streamable_http_client(url,http_client=http) as (read,write,_):
            async with ClientSession(read,write) as client:
                await client.initialize()
                yield client


async def tool(client,name,fail=False,**args):
    result = await client.call_tool(name,args)
    assert bool(result.isError)==fail,(name,result.content)
    return result.structuredContent


async def run_checks(url):
    async with httpx.AsyncClient(base_url=url,trust_env=False) as http:
        async def login(name):
            cred = {"username":name,"password":secrets.token_urlsafe(24)}
            profile = dict(city="Bengaluru",diet="veg",budget=700,allergens=["peanut"])
            (await http.post("/auth/register",json=dict(cred,profile=profile))).raise_for_status()
            return (await http.post("/auth/login",json=cred)).raise_for_status().json()["access_token"]

        assert (await http.post("/mcp")).status_code==401
        a,b = await login("alice"),await login("bobby")
        async with connect(url+"/mcp",a) as alice,connect(url+"/mcp",b) as bob:
            tools = (await alice.list_tools()).tools
            assert {t.name for t in tools}==set(TOOLS)
            assert all(t.inputSchema["additionalProperties"] is False for t in tools)
            print("PASS: authenticated MCP handshake and",len(tools),"typed tools")
            rows = (await tool(alice,"search_restaurants"))["restaurants"]
            assert all(r["is_open"] and "description" not in r for r in rows)
            items = (await tool(alice,"get_menu",restaurant_id="R001"))["items"]
            assert "D0001" in {i["id"] for i in items}
            assert all(i["veg_type"]=="veg" and "peanut" not in i["allergens"] for i in items)
            assert (await tool(alice,"get_menu",restaurant_id="R013"))["closed"]
            result = await tool(alice,"search_dishes",min_spice=4,max_total=299,max_eta=30,lat=12.9716,lng=77.5946)
            assert result["total"]==4
            print("PASS: profile filters, closed restaurant, descriptions omitted, ETA search")
            for dish in ["D0002","D0010","D0301"]:
                await tool(alice,"add_to_cart",True,revision=0,quantity=1,dish_id=dish)
            await tool(alice,"add_to_cart",True,revision=0,quantity=3,dish_id="D0001")
            await tool(alice,"get_cart",True,user_id="bobby")
            print("PASS: diet, peanut, closed, budget and unsupported user override rejected")
            async def add(rev):
                return await tool(alice,"add_to_cart",dish_id="D0001",quantity=1,revision=rev)
            assert (await add(0))["total_inr"]==343
            assert (await add(1))["total_inr"]==686
            assert not (await tool(bob,"get_cart"))["items"]
            await tool(alice,"add_to_cart",True,dish_id="D0001",quantity=1,revision=0)
            async def preview(rev):
                return (await tool(alice,"preview_order",revision=rev,lat=13.04221,lng=77.61355))["quote_id"]
            old = await preview(2)
            await tool(alice,"update_cart",dish_id="D0001",quantity=1,revision=2)
            await tool(alice,"place_order",True,quote_id=old,confirmed=True)
            key = await preview(3)
            await tool(bob,"place_order",True,quote_id=key,confirmed=True)
            for flag in [False,"true"]:
                await tool(alice,"place_order",True,quote_id=key,confirmed=flag)
            print("PASS: stale cart, changed quote, foreign quote, absent consent and string coercion")
            order = await tool(alice,"place_order",quote_id=key,confirmed=True)
            assert order["total_inr"]==343
            assert order["order_id"]==(await tool(alice,"place_order",quote_id=key,confirmed=True))["order_id"]
            await tool(bob,"get_order_status",True,order_id=order["order_id"])
            assert (await tool(alice,"get_order_status",order_id=order["order_id"]))["status"]=="placed"
            await add(4)
            assert not (await tool(alice,"clear_cart",revision=5))["items"]
            print("PASS: order, retry, private status and clear cart")
        headers = {"Authorization":"Bearer "+a}
        (await http.post("/auth/logout",headers=headers)).raise_for_status()
        assert (await http.post("/mcp",headers=headers)).status_code==401
        print("PASS: revoked session rejected")


async def main():
    if not __debug__:
        raise RuntimeError("Run without -O to enable assertions")
    logging.getLogger("mcp").setLevel(logging.WARNING)
    with TemporaryDirectory() as temp, socket.socket() as sock:
        store.DATABASE = Path(temp)/"test.sqlite3"
        sock.bind(("127.0.0.1",0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app,log_level="warning",access_log=False))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            for _ in range(200):
                if server.started:
                    break
                if task.done():
                    await task
                    raise RuntimeError("Server stopped")
                await asyncio.sleep(0.05)
            await run_checks(f"http://127.0.0.1:{port}")
        finally:
            server.should_exit=True
            await task
    print("MCP_CHECK_OK")


if __name__=="__main__":
    asyncio.run(main())
