"""Account UI adapter for the existing commerce and MCP services."""
import time
import secrets
from pathlib import Path

import httpx
from fastapi import Header, HTTPException
from fastapi.responses import FileResponse
from twiggy_auth.app import Credentials, Registration, Profile
from twiggy_web import app as web

app = web.app
HERE = Path(__file__).resolve().parent
CENTERS = {"Bengaluru":(12.9716,77.5946),"Mumbai":(19.076,72.8777),
           "Delhi":(28.6139,77.209),"Hyderabad":(17.385,78.4867),
           "Chennai":(13.0827,80.2707),"Pune":(18.5204,73.8567)}


async def commerce(method, path, token=None, **kwargs):
    try:
        async with httpx.AsyncClient(base_url=web.BACKEND,timeout=10,trust_env=False) as client:
            response=await client.request(method,path,headers={"Authorization":"Bearer "+token} if token else {},**kwargs)
        if response.is_error:
            messages={401:"Invalid credentials or expired session.",409:"Conflict. Check username or cart.",
                      422:"Check profile and credentials.",429:"Too many requests. Wait one minute."}
            raise HTTPException(response.status_code if response.status_code in messages else 502,
                                messages.get(response.status_code,"Commerce request failed."))
        return response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503,"Commerce unavailable. Check port 8004.") from None


def lookup(sid):
    session=web.sessions.get(sid)
    if session is None or session.expires<=time.monotonic():
        raise HTTPException(401,"Sign in again.")
    return session


@app.get("/account")
async def account_page():
    return FileResponse(HERE/"index.html")


@app.get("/account-ui.js")
async def account_script():
    return FileResponse(HERE/"ui.js",media_type="text/javascript")


@app.post("/account/register", status_code=201)
async def register(body:Registration):
    return await commerce("POST","/auth/register",json={"username":body.username,
        "password":body.password.get_secret_value(),"profile":body.profile.model_dump()})


@app.post("/account/login")
async def login(body:Credentials):
    for sid,session in list(web.sessions.items()):
        if session.expires<=time.monotonic() and not session.lock.locked():
            web.sessions.pop(sid,None)
    if len(web.sessions)>=30:
        raise HTTPException(429,"Session limit reached.")
    result=await commerce("POST","/auth/login",json={"username":body.username,
                                                   "password":body.password.get_secret_value()})
    token=result["access_token"]
    user=await commerce("GET","/me",token)
    cart=await commerce("GET","/cart",token)
    sid=secrets.token_urlsafe(32)
    lat,lng=CENTERS[user["profile"]["city"]]
    web.sessions[sid]=web.Conversation(token,web.LiveGenie(None,lat,lng,web.LLM),
                                       time.monotonic()+result["expires_in"]-5)
    return {"session":sid,"user":user,"cart":cart}


@app.post("/account/profile")
async def profile(body:Profile,x_session:str=Header("")):
    session=lookup(x_session)
    if session.lock.locked():
        raise HTTPException(409,"Wait for the current request.")
    async with session.lock:
        cart=await commerce("GET","/cart",session.token)
        if cart.get("blocked") or cart.get("items"):
            raise HTTPException(409,"Clear your cart before editing profile.")
        saved=await commerce("PUT","/me/profile",session.token,json=body.model_dump())
        lat,lng=CENTERS[saved["city"]]
        session.bot=web.LiveGenie(None,lat,lng,web.LLM)
        return saved


@app.post("/account/logout")
async def logout(x_session:str=Header("")):
    session=lookup(x_session)
    if session.lock.locked():
        raise HTTPException(409,"Wait for the current request.")
    async with session.lock:
        await commerce("POST","/auth/logout",session.token)
        web.sessions.pop(x_session,None)
    return {"logged_out":True}

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return JSONResponse({"detail":"Invalid input. Check required fields and allowed values."},422)
