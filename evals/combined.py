"""Test the same port serving account UI, HTTP API, and MCP."""
import asyncio
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import httpx
import uvicorn
from twiggy_auth import store

async def run():
    with TemporaryDirectory() as folder,socket.socket() as sock:
        store.DATABASE=Path(folder)/"accounts.sqlite3"
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
        os.environ["PORT"]=str(port)
        os.environ["GENIE_USE_LLM"]="0"
        import main
        from twiggy_mcp.check import connect,tool
        server=uvicorn.Server(uvicorn.Config(main.app,log_level="warning",access_log=False))
        task=asyncio.create_task(server.serve(sockets=[sock]))
        try:
            for _ in range(200):
                if server.started:break
                await asyncio.sleep(.05)
            else:raise RuntimeError("Start failed")
            url=f"http://127.0.0.1:{port}"
            async with httpx.AsyncClient(base_url=url,trust_env=False) as client:
                assert (await client.get("/")).status_code==307
                assert (await client.get("/account")).status_code==200
                assert (await client.get("/account-ui.js")).status_code==200
                assert (await client.post("/mcp")).status_code==401
                cred=dict(username="combined",password="local-test-password")
                profile=dict(city="Bengaluru",diet="veg",budget=299,allergens=["peanut"])
                client.headers.update({"Origin":url,"X-Genie":"1"})
                (await client.post("/account/register",json=dict(cred,profile=profile))).raise_for_status()
                session=(await client.post("/account/login",json=cred)).raise_for_status().json()["session"]
                client.headers["X-Session"]=session
                async def turn(text):
                    r=(await client.post("/chat",json={"text":text})).raise_for_status()
                    events=[json.loads(line) for line in r.text.splitlines()]
                    assert not any("problem" in e for e in events),events
                    return events[-1]
                await turn("spicy veg under ₹300 within 30 minutes no peanuts")
                assert (await turn("add 1"))["cart"]["total_inr"]<300
                assert (await turn("preview"))["quote"]
                receipt=(await turn("confirm"))["order"]
                assert receipt
                login=(await client.post("/auth/login",json=cred)).raise_for_status().json()
                async with connect(url+"/mcp",login["access_token"]) as mcp:
                    assert (await tool(mcp,"get_order_status",order_id=receipt))["simulated"]
                (await client.post("/account/logout")).raise_for_status()
                assert (await client.post("/chat",json={"text":"cart"})).status_code==401
        finally:
            server.should_exit=True
            await task
    print("COMBINED_CHECK_OK")
if __name__=="__main__":asyncio.run(run())
