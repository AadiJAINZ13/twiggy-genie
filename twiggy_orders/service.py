"""Atomic cart and simulated order transitions. All actor IDs come from authentication."""
import json
import secrets
import time
from contextlib import contextmanager
from types import SimpleNamespace

from fastapi import HTTPException

from twiggy_auth import store
from twiggy_auth.app import Profile
from twiggy_search.api import DB, travel

QUOTE_TTL = 300


def initialize():
    store.initialize()
    with store.connection() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS carts(
            owner TEXT PRIMARY KEY REFERENCES users(id), revision INTEGER NOT NULL,
            quantities TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS checkout_quotes(
            owner TEXT PRIMARY KEY REFERENCES users(id), quote_id TEXT NOT NULL UNIQUE,
            expires INTEGER NOT NULL, snapshot TEXT NOT NULL, profile TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS orders(
            id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES users(id),
            quote_id TEXT UNIQUE NOT NULL, created INTEGER NOT NULL, snapshot TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS ix_orders_owner ON orders(owner, created);
        """)


@contextmanager
def transaction():
    if not DB.is_file():
        raise HTTPException(503, "Catalogue unavailable")
    with store.connection() as db:
        db.execute("ATTACH DATABASE ? AS catalog", (str(DB),))
        db.execute("BEGIN IMMEDIATE")
        yield db


def cart(db, uid):
    row = db.execute("SELECT * FROM carts WHERE owner=?", (uid,)).fetchone()
    return (row["revision"],json.loads(row["quantities"])) if row else (0,{})


def save(db, uid, revision, quantities):
    db.execute("""INSERT INTO carts VALUES(?,?,?) ON CONFLICT(owner) DO UPDATE SET
                  revision=excluded.revision, quantities=excluded.quantities""",
               (uid,revision,json.dumps(quantities)))
    db.execute("DELETE FROM checkout_quotes WHERE owner=?", (uid,))


def profile(db, uid):
    raw = db.execute("SELECT profile FROM users WHERE id=?", (uid,)).fetchone()[0]
    return Profile.model_validate_json(raw)


def price(db, user, revision, quantities):
    items, shops = [], set()
    for key, qty in sorted(quantities.items()):
        d = db.execute("""SELECT d.*,r.city,r.is_open,r.lat,r.lng FROM catalog.dishes d
                       JOIN catalog.restaurants r ON r.id=d.restaurant_id WHERE d.id=?""",
                       (key,)).fetchone()
        if d is None:
            raise HTTPException(404,"Unknown dish")
        if not d["is_open"]:
            raise HTTPException(409,"Restaurant closed")
        if d["city"] != user.city:
            raise HTTPException(409,"Restaurant outside profile city")
        shops.add(d["restaurant_id"])
        if len(shops) > 1:
            raise HTTPException(409,"One restaurant per cart. Clear cart before switching.")
        if user.diet in ("veg","jain") and d["veg_type"] != "veg":
            raise HTTPException(409,"Vegetarian restriction")
        if user.diet == "jain" and not d["jain_friendly"]:
            raise HTTPException(409,"Jain restriction")
        if user.diet == "egg" and d["veg_type"] == "nonveg":
            raise HTTPException(409,"Egg diet excludes meat")
        tags = [row[0] for row in db.execute(
            "SELECT allergen FROM catalog.dish_allergens WHERE dish_id=? ORDER BY allergen",(key,))]
        if set(tags).intersection(user.allergens):
            raise HTTPException(409,"Excluded allergen")
        items.append(dict(dish_id=key, name=d["name"], quantity=qty, unit_inr=d["price"],
                          line_inr=qty*d["price"], allergens=tags, prep_minutes=d["prep_minutes"]))
    total = sum(i["line_inr"] for i in items)
    if user.budget is not None and total > user.budget:
        raise HTTPException(409,"Cart exceeds saved budget")
    return dict(revision=revision,restaurant_id=next(iter(shops),None),items=items,total_inr=total)


def modify(uid, expected, key=None, qty=0):
    with transaction() as db:
        rev, lines = cart(db,uid)
        if expected != rev:
            raise HTTPException(409,"Cart changed. Fetch cart again.")
        if key is None:
            lines.clear()
        elif qty:
            lines[key] = qty
        else:
            lines.pop(key,None)
        result = price(db,profile(db,uid),rev+1,lines)
        save(db,uid,rev+1,lines)
        return result


def snapshot(db, uid, user, address):
    rev, lines = cart(db,uid)
    if not lines:
        raise HTTPException(409,"Cart is empty")
    view = price(db,user,rev,lines)
    r = db.execute("SELECT lat,lng FROM catalog.restaurants WHERE id=?",
                   (view["restaurant_id"],)).fetchone()
    minutes = travel(SimpleNamespace(**dict(r)),SimpleNamespace(**address))
    eta = minutes + max(item["prep_minutes"] for item in view["items"])
    if address["max_eta"] is not None and eta > address["max_eta"]:
        raise HTTPException(409,"ETA exceeds requested limit")
    if address["max_total"] is not None and view["total_inr"] > address["max_total"]:
        raise HTTPException(409,"Cart exceeds requested budget")
    return dict(**view, delivery=address, eta_minutes=eta, simulated=True)


def preview(uid, request):
    with transaction() as db:
        user = profile(db,uid)
        address = request.model_dump(exclude={"revision"})
        view = snapshot(db,uid,user,address)
        if view["revision"] != request.revision:
            raise HTTPException(409,"Cart changed. Fetch cart again.")
        key = secrets.token_urlsafe(24)
        expires = int(time.time())+QUOTE_TTL
        db.execute("INSERT OR REPLACE INTO checkout_quotes VALUES(?,?,?,?,?)",
                   (uid,key,expires,json.dumps(view),user.model_dump_json()))
        return dict(**view,quote_id=key,expires_at_unix=expires)


def receipt(row):
    elapsed = max(0,int(time.time())-row["created"])
    view = json.loads(row["snapshot"])
    end = view["eta_minutes"]*60
    status = ("delivered" if elapsed >= end else "out_for_delivery" if elapsed >= end*0.75
              else "preparing" if elapsed >= 30 else "placed")
    return dict(**view,order_id=row["id"],created_at_unix=row["created"],status=status)


def confirm(uid, key):
    with transaction() as db:
        prior = db.execute("SELECT * FROM orders WHERE owner=? AND quote_id=?",(uid,key)).fetchone()
        if prior:
            return receipt(prior)
        quote = db.execute("SELECT * FROM checkout_quotes WHERE owner=? AND quote_id=?",
                           (uid,key)).fetchone()
        now = int(time.time())
        if not quote or quote["expires"] <= now:
            raise HTTPException(409,"Invalid or expired preview. Review cart again.")
        old = json.loads(quote["snapshot"])
        user = profile(db,uid)
        if user.model_dump_json() != quote["profile"] or snapshot(db,uid,user,old["delivery"]) != old:
            raise HTTPException(409,"Details changed. Preview again.")
        order = secrets.token_hex(16)
        db.execute("INSERT INTO orders VALUES(?,?,?,?,?)",(order,uid,key,now,quote["snapshot"]))
        save(db,uid,old["revision"]+1,{})
        return receipt(db.execute("SELECT * FROM orders WHERE id=?",(order,)).fetchone())
