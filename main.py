"""Single-process deployment entry point for the web app and authenticated MCP."""
import os
from urllib.parse import urlsplit

from dotenv import load_dotenv
load_dotenv()
PUBLIC=os.getenv("TWIGGY_PUBLIC_ORIGIN","").rstrip("/")
PORT=int(os.getenv("PORT","8010"))
if PUBLIC:
    parsed=urlsplit(PUBLIC)
    if parsed.scheme!="https" or not parsed.hostname or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password:
        raise RuntimeError("TWIGGY_PUBLIC_ORIGIN must be the exact HTTPS origin, e.g. https://genie.example.com")
    os.environ["TWIGGY_PUBLIC_ORIGIN"]=PUBLIC

from starlette.responses import RedirectResponse,JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from twiggy_mcp.app import app as gateway
from step11.app import app as web_app
from twiggy_web import app as web

web.BACKEND=f"http://127.0.0.1:{PORT}"
# Existing local middleware uses TrustedHostMiddleware; update its host allowlist
# before Starlette builds the middleware stack.
hosts=["localhost","127.0.0.1"]+([urlsplit(PUBLIC).hostname] if PUBLIC else [])
for middleware in web_app.user_middleware:
    if middleware.cls is TrustedHostMiddleware:
        middleware.kwargs["allowed_hosts"]=hosts

PUBLIC_API_PREFIXES=("/auth/","/me","/restaurants","/dishes","/cart","/checkout","/orders")
async def dispatch(scope,receive,send):
    if scope["type"]=="lifespan":
        return await gateway(scope,receive,send)
    path=scope.get("path","")
    if path=="/":
        return await RedirectResponse("/account")(scope,receive,send)
    if path=="/health":
        return await JSONResponse({"status":"healthy","service":"Twiggy Genie"})(scope,receive,send)
    if path=="/start":
        return await JSONResponse({"detail":"Create or sign in to an account at /account"},404)(scope,receive,send)
    if path in ("/mcp","/docs","/openapi.json","/redoc") or path.startswith(PUBLIC_API_PREFIXES):
        return await gateway(scope,receive,send)
    return await web_app(scope,receive,send)

app=TrustedHostMiddleware(dispatch,allowed_hosts=hosts)
