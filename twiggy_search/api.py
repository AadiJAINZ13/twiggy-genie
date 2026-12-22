"""Read-only search against Step 2. No checkout authority or model calls."""
from math import asin, ceil, cos, radians, sin, sqrt
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, selectinload

from twiggy_catalog.models import Dish, Restaurant, engine_for

DB = Path(__file__).resolve().parents[1] / "data" / "twiggy_v1.sqlite3"
engine = engine_for(DB)
router = APIRouter(tags=["Catalogue"])
Allergen = Literal["dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"]


def session():
    if not DB.is_file():
        raise HTTPException(503, "Catalogue missing. Run python -m twiggy_catalog.")
    try:
        with Session(engine) as db:
            db.connection().exec_driver_sql("PRAGMA query_only=ON")
            yield db
    except OperationalError as error:
        raise HTTPException(503, "Catalogue unavailable. Verify Step 2.") from error


Database = Annotated[Session, Depends(session)]


class Location(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)

    @model_validator(mode="after")
    def both_coordinates(self):
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Provide both lat and lng.")
        return self


class RestaurantFilters(Location):
    city: str = Field(min_length=1, max_length=60)
    q: str = Field("", max_length=80)
    cuisine: str = Field("", max_length=60)
    include_closed: bool = False


class Filters(Location):
    diet: Literal["any", "veg", "egg", "nonveg", "jain"] = "any"
    exclude: list[Allergen] = Field(default_factory=list)
    min_spice: int = Field(0, ge=0, le=5)
    max_spice: int = Field(5, ge=0, le=5)
    quantity: int = Field(1, ge=1, le=100)
    max_total: int | None = Field(None, ge=0, le=10_000_000)
    max_eta: int | None = Field(None, ge=1, le=1440)
    q: str = Field("", max_length=80)
    cuisine: str = Field("", max_length=60)
    restaurant_q: str = Field("", max_length=80)

    @model_validator(mode="after")
    def check_filters(self):
        if self.min_spice > self.max_spice:
            raise ValueError("min_spice exceeds max_spice.")
        if self.max_eta is not None and self.lat is None:
            raise ValueError("Delivery coordinates required for max_eta.")
        return self


class Search(Filters):
    city: str = Field(min_length=1, max_length=60)
    cuisine: str = Field("", max_length=60)
    limit: int = Field(20, ge=1, le=100)
    offset: int = Field(0, ge=0, le=10000)


def travel(r, point):
    """Great-circle km at a simulated 20 km/h, rounded up to whole minutes."""
    if point.lat is None:
        return None
    a, b = radians(r.lat), radians(point.lat)
    h = sin((a-b)/2)**2 + cos(a)*cos(b)*sin(radians(r.lng-point.lng)/2)**2
    return ceil(2 * 6371 * asin(sqrt(min(1, max(0, h)))) * 60 / 20)


def summary(r, point):
    return dict(id=r.id, name=r.name, city=r.city, cuisine=r.cuisine,
                rating=r.rating, is_open=r.is_open, open_hours=r.open_hours,
                price_band=r.price_band, travel_minutes=travel(r, point))


@router.get("/restaurants")
def restaurants(filters: Annotated[RestaurantFilters, Query()], db: Database):
    query = select(Restaurant).where(Restaurant.city == filters.city.title())
    if not filters.include_closed:
        query = query.where(Restaurant.is_open.is_(True))
    if filters.q:
        query = query.where(Restaurant.name.icontains(filters.q, autoescape=True))
    if filters.cuisine:
        query = query.where(Restaurant.cuisine.icontains(filters.cuisine, autoescape=True))
    query = query.order_by(Restaurant.rating.desc(), Restaurant.id)
    return [summary(r, filters) for r in db.scalars(query)]


def matches(db, query, filters):
    query = query.where(Dish.spice_level.between(filters.min_spice, filters.max_spice))
    if filters.diet == "jain":
        query = query.where(Dish.veg_type == "veg", Dish.jain_friendly.is_(True))
    elif filters.diet != "any":
        query = query.where(Dish.veg_type == filters.diet)
    if filters.max_total is not None:
        query = query.where(Dish.price * filters.quantity <= filters.max_total)
    if filters.q:
        query = query.where(Dish.name.icontains(filters.q, autoescape=True))
    if filters.cuisine:
        query = query.where(Restaurant.cuisine.icontains(filters.cuisine, autoescape=True))
    if filters.restaurant_q:
        query = query.where(Restaurant.name.icontains(filters.restaurant_q, autoescape=True))
    query = query.options(selectinload(Dish.allergens)).order_by(
        Dish.rating.desc(), Dish.price, Dish.id)
    excluded = set(filters.exclude)
    results = []
    for dish, restaurant in db.execute(query):
        tags = sorted(tag.allergen for tag in dish.allergens)
        if excluded.intersection(tags):
            continue
        minutes = travel(restaurant, filters)
        eta = None if minutes is None else minutes + dish.prep_minutes
        if filters.max_eta is not None and eta > filters.max_eta:
            continue
        results.append(dict(id=dish.id, name=dish.name, restaurant_id=restaurant.id,
                            restaurant_name=restaurant.name, veg_type=dish.veg_type,
                            jain_friendly=dish.jain_friendly, spice_level=dish.spice_level,
                            allergens=tags, price=dish.price, quantity=filters.quantity,
                            subtotal_inr=dish.price * filters.quantity, rating=dish.rating,
                            prep_minutes=dish.prep_minutes, eta_minutes=eta))
    return results


@router.get("/restaurants/{restaurant_id}/menu")
def menu(restaurant_id: str, filters: Annotated[Filters, Query()], db: Database):
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(404, "Unknown restaurant")
    query = select(Dish, Restaurant).join(Restaurant).where(Restaurant.id == restaurant_id)
    return {"restaurant": summary(restaurant, filters), "closed": not restaurant.is_open,
            "items": matches(db, query, filters) if restaurant.is_open else []}


@router.get("/dishes")
def search(filters: Annotated[Search, Query()], db: Database):
    query = select(Dish, Restaurant).join(Restaurant).where(
        Restaurant.city == filters.city.title(), Restaurant.is_open.is_(True))
    if filters.cuisine:
        query = query.where(Restaurant.cuisine.icontains(filters.cuisine, autoescape=True))
    items = matches(db, query, filters)
    return {"total": len(items), "offset": filters.offset,
            "items": items[filters.offset:filters.offset + filters.limit]}
