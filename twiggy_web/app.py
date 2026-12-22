"""Local Genie web client for Step 6. The browser never receives a commerce token."""
import asyncio
from contextlib import suppress
import json
import os
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from starlette.middleware.trustedhost import TrustedHostMiddleware

from twiggy_genie.agent import Genie
from twiggy_mcp.check import connect

HERE = Path(__file__).resolve().parent
load_dotenv(HERE.parent / ".env")
BACKEND = "http://127.0.0.1:8004"
LLM = os.getenv("GENIE_USE_LLM","0") == "1"
app = FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
app.add_middleware(TrustedHostMiddleware,allowed_hosts=["127.0.0.1","localhost"])


class LiveGenie(Genie):
    async def call(self,name,**kwargs):
        self.events.put_nowait({"tool":name,"state":"running"})
        try:
            result = await super().call(name,**kwargs)
        except Exception:
            self.events.put_nowait({"tool":name,"state":"failed"})
            raise
        self.events.put_nowait({"tool":name,"state":"done"})
        return result


@dataclass
class Conversation:
    token: str
    bot: LiveGenie
    expires: float
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


sessions: dict[str,Conversation] = {}


@app.middleware("http")
async def safe_local(request:Request,call_next):
    if request.method=="POST" and (request.headers.get("origin")!=(os.getenv("TWIGGY_PUBLIC_ORIGIN") or str(request.base_url).rstrip("/"))
                                  or request.headers.get("x-genie")!="1"):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail":"Use the local Genie page"},403)
    response=await call_next(request)
    response.headers["Cache-Control"]="no-store"
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
    return response


@app.get("/")
async def home():
    return FileResponse(HERE/"index.html")


@app.get("/ui.js")
async def script():
    return FileResponse(HERE/"ui.js",media_type="text/javascript")


@app.get("/mode")
async def mode():
    return {"llm":LLM}


@app.post("/start")
async def start():
    for key, old in list(sessions.items()):
        if old.expires<=time.monotonic():
            sessions.pop(key,None)
    if len(sessions)>=30:
        raise HTTPException(429,"Local session limit reached")
    credentials=dict(username="demo_"+secrets.token_hex(8),password=secrets.token_urlsafe(24))
    profile=dict(city="Bengaluru",diet="veg",allergens=["peanut"],budget=None)
    try:
        async with httpx.AsyncClient(base_url=BACKEND,trust_env=False,timeout=10) as client:
            created=await client.post("/auth/register",json=dict(credentials,profile=profile))
            created.raise_for_status()
            login=await client.post("/auth/login",json=credentials)
            login.raise_for_status()
            data=login.json()
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code==429:
            raise HTTPException(429,"Too many demo sessions. Wait 60 seconds.") from None
        raise HTTPException(502,"Step 6 login failed") from None
    except (httpx.HTTPError,ValueError):
        raise HTTPException(503,"Start the Step 6 server on port 8004 first.") from None
    sid=secrets.token_urlsafe(32)
    sessions[sid]=Conversation(data["access_token"],LiveGenie(None,12.9716,77.5946,LLM),
                                 time.monotonic()+data["expires_in"]-5)
    return {"session":sid}


class Turn(BaseModel):
    model_config=ConfigDict(extra="forbid")
    text: str=Field(min_length=1,max_length=600)


def view_quote(quote):
    if quote is None:
        return None
    return {k:quote[k] for k in ("total_inr","eta_minutes","restaurant_id","expires_at_unix","delivery")}


async def run_turn(session,text,queue):
    bot=session.bot
    bot.events=queue
    try:
        async with asyncio.timeout(45):
            async with connect(BACKEND+"/mcp",session.token) as client:
                bot.client=client
                answer=await bot.turn(text)
                options=bot.options if answer.startswith("Search:") else []
                if options:
                    answer=f"Showing {len(options)} matches. Check the listed allergens before selecting."
                queue.put_nowait({"answer":answer,"choices":options,"filters":bot.filters if options else {}})
                cart=await bot.call("get_cart")
                queue.put_nowait({"cart":cart,"quote":view_quote(bot.quote),"second":bot.second,
                                  "order":bot.order_id})
    except Exception:
        queue.put_nowait({"problem":"Connection interrupted. Check the cart or order status before retrying."})
    finally:
        bot.client=None
        queue.put_nowait(None)


@app.post("/chat")
async def chat(body:Turn,x_session:str=Header("")):
    session=sessions.get(x_session)
    if not session or time.monotonic()>=session.expires:
        raise HTTPException(401,"Demo expired. Reload for a new demo.")
    if session.lock.locked():
        raise HTTPException(409,"Wait for the previous request.")
    await session.lock.acquire()
    async def events():
        queue=asyncio.Queue()
        task=asyncio.create_task(run_turn(session,body.text,queue))
        try:
            while True:
                item=await queue.get()
                if item is None:
                    break
                yield json.dumps(item)+"\n"
        finally:
            try:
                if not task.done():
                    task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            finally:
                session.lock.release()
    return StreamingResponse(events(),media_type="application/x-ndjson",headers={"X-Accel-Buffering":"no"})
