from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from twiggy_auth.app import User, app
from twiggy_auth import store
from . import service as svc

router = APIRouter(tags=["Cart and simulated orders"])


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Item(Input):
    revision: int = Field(ge=0)
    dish_id: str = Field(pattern=r"^D[0-9]{4}$")
    quantity: int = Field(ge=0, le=100)


class Preview(Input):
    revision: int = Field(ge=0)
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    max_total: int | None = Field(None,ge=0,le=10000000)
    max_eta: int | None = Field(None,ge=1,le=1440)


class Confirmation(Input):
    quote_id: str = Field(min_length=32,max_length=32)
    confirmed: bool


@router.get("/cart")
def get_cart(user: User):
    with svc.transaction() as db:
        uid = user["id"]
        rev, lines = svc.cart(db,uid)
        try:
            return svc.price(db,svc.profile(db,uid),rev,lines)
        except HTTPException as exc:
            return dict(revision=rev, quantities=lines, blocked=exc.detail, total_inr=None)


@router.put("/cart/items")
def set_quantity(item: Item, user: User):
    """Set absolute quantity. Zero removes a dish."""
    return svc.modify(user["id"], item.revision,item.dish_id,item.quantity)


@router.delete("/cart")
def clear_cart(user: User, revision: int = Query(ge=0)):
    return svc.modify(user["id"],revision)


@router.post("/checkout/preview")
def preview(body: Preview, user: User):
    return svc.preview(user["id"],body)


@router.post("/checkout/confirm")
def confirm(body: Confirmation,user: User):
    if not body.confirmed:
        raise HTTPException(409,"Explicit confirmation required")
    return svc.confirm(user["id"],body.quote_id)


@router.get("/orders/{order_id}")
def status(order_id: str,user: User):
    with store.connection() as db:
        order = db.execute("SELECT * FROM orders WHERE id=? AND owner=?",
                           (order_id,user["id"])).fetchone()
        if not order:
            raise HTTPException(404,"Order not found")
        return svc.receipt(order)


@app.middleware("http")
async def protect_cache(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/cart","/checkout","/orders")):
        response.headers["Cache-Control"] = "no-store"
    return response


# Compose with the existing authentication lifespan.
from contextlib import asynccontextmanager
previous_lifespan = app.router.lifespan_context


@asynccontextmanager
async def lifespan(application):
    async with previous_lifespan(application):
        svc.initialize()
        yield


app.router.lifespan_context = lifespan
app.include_router(router)
