"""Local development entry point. Public browsing remains available."""
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from threading import Lock
from time import monotonic
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from twiggy_search.app import app as base
from twiggy_search.api import Allergen, Database, Filters, Search, search
from . import store


@asynccontextmanager
async def lifespan(_):
    store.initialize()
    yield


app = FastAPI(title="Twiggy Commerce API", version="0.4.0", lifespan=lifespan)
app.include_router(base.router)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, error):
    # Never echo request bodies, especially passwords.
    return JSONResponse(status_code=422, content={"detail":[
        {"loc":e["loc"],"msg":e["msg"]} for e in error.errors()]})


@app.middleware("http")
async def private_responses(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/auth/", "/me")):
        response.headers["Cache-Control"] = "no-store"
    return response


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$")
    password: SecretStr = Field(min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def normalize(cls, value):
        return value.lower()


class Profile(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    city: Literal["Bengaluru","Mumbai","Delhi","Hyderabad","Chennai","Pune"]
    diet: Literal["veg","egg","nonveg","jain","any"]
    allergens: list[Allergen] = Field(max_length=7)
    budget: int | None = Field(ge=0, le=10000000)

    @field_validator("allergens")
    @classmethod
    def unique(cls, value):
        return sorted(set(value))


class Registration(Credentials):
    profile: Profile


_attempts = defaultdict(deque)
_lock = Lock()


def throttle(request: Request):
    # Local single-process limit. Do not trust a caller-supplied forwarded header.
    key = request.client.host if request.client else "unknown"
    with _lock:
        now = monotonic()
        for host in list(_attempts):
            if _attempts[host][-1] <= now-60:
                del _attempts[host]
        history = _attempts[key]
        while history and history[0] <= now-60:
            history.popleft()
        if len(history) >= 20:
            raise HTTPException(429, "Try again later", headers={"Retry-After":"60"})
        history.append(now)


@app.post("/auth/register", status_code=201, dependencies=[Depends(throttle)])
def register(body: Registration):
    uid = store.register(body.username,body.password.get_secret_value(),body.profile.model_dump_json())
    return {"id":uid,"username":body.username}


@app.post("/auth/login", dependencies=[Depends(throttle)])
def login(body: Credentials):
    token = store.login(body.username,body.password.get_secret_value())
    return {"access_token":token,"token_type":"bearer","expires_in":store.TTL}


def token(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]):
    if not credentials:
        raise HTTPException(401,"Login required",headers={"WWW-Authenticate":"Bearer"})
    return credentials.credentials


Token = Annotated[str, Depends(token)]


def current_user(value: Token):
    row = store.current(value)
    row["profile"] = Profile.model_validate_json(row["profile"])
    return row


User = Annotated[dict, Depends(current_user)]


@app.get("/me")
def me(user: User):
    return user


@app.put("/me/profile")
def replace(body: Profile, user: User):
    store.replace_profile(user["id"], body.model_dump_json())
    return body


@app.post("/auth/logout")
def logout(value: Token, user: User):
    store.logout(value)
    return {"logged_out":True}


@app.get("/me/dishes")
def personalized(filters: Annotated[Filters, Query()], user: User, db: Database):
    profile = user["profile"]
    diet = filters.diet
    if profile.diet in ("jain","veg"):
        if diet in ("egg","nonveg"):
            raise HTTPException(422,"Diet conflicts with saved profile")
        diet = "jain" if "jain" in (profile.diet,diet) else "veg"
    elif profile.diet == "egg":
        if diet == "nonveg":
            raise HTTPException(422,"Diet conflicts with saved profile")
        # Conservative default until the full brief defines egg preference.
        if diet == "any":
            diet = "egg"
    caps = [x for x in (filters.max_total,profile.budget) if x is not None]
    params = filters.model_dump()
    params.update(city=profile.city, diet=diet, exclude=sorted(set(filters.exclude+profile.allergens)),
                  max_total=min(caps) if caps else None)
    return search(Search(**params),db)
