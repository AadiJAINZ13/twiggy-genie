import asyncio
from pathlib import Path
import secrets
import shutil
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import httpx

from twiggy_auth.app import _attempts
from twiggy_auth import store
from .app import app
from . import service


class Orders(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        self.enterContext(patch.object(store,"DATABASE",root/"accounts.db"))
        local = root/"menu.db"
        shutil.copyfile(service.DB,local)
        self.enterContext(patch.object(service,"DB",local))
        _attempts.clear()
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),base_url="http://test"))
        self.profile = dict(city="Bengaluru",diet="veg",allergens=["peanut"],budget=700)
        self.alice = await self.account("alice")

    async def account(self,name):
        cred = dict(username=name,password=secrets.token_urlsafe(20))
        r = await self.client.post("/auth/register",json={**cred,"profile":self.profile})
        self.assertEqual(r.status_code,201,r.text)
        r = await self.client.post("/auth/login",json=cred)
        return {"Authorization":"Bearer "+r.json()["access_token"]}

    async def api(self,method,url,body=None,code=200,actor=None):
        r = await self.client.request(method,url,json=body,headers=self.alice if actor is None else actor)
        self.assertEqual(r.status_code,code,r.text)
        return r.json()

    async def put(self,rev=0,dish="D0001",qty=1,code=200):
        return await self.api("PUT","/cart/items",dict(revision=rev,dish_id=dish,quantity=qty),code)

    async def quote(self,code=200,**extra):
        return await self.api("POST","/checkout/preview",dict(revision=1,lat=13.04221,lng=77.61355,**extra),code)

    async def setup_quote(self):
        await self.put()
        return (await self.quote())["quote_id"]

    async def confirm(self,key,code=200,actor=None,yes=True):
        return await self.api("POST","/checkout/confirm",dict(quote_id=key,confirmed=yes),code,actor)

    def change_catalog(self,sql):
        db = sqlite3.connect(service.DB)
        with db:
            db.execute(sql)
        db.close()

    async def test_cart(self):
        self.assertEqual((await self.put())["total_inr"],343)
        self.assertEqual((await self.put(1,qty=2))["total_inr"],686)
        self.assertEqual((await self.put(2,qty=0))["items"],[])
        await self.quote(409)

    async def test_rules(self):
        for dish in ["D0002","D0010","D0301","D0026"]:
            await self.put(dish=dish,code=409)
        await self.put(dish="D9999",code=404)
        await self.put(qty=3,code=409)
        await self.put()
        await self.put(1,"D0606",code=409)
        await self.put(1,"D0005",qty=2,code=409)
        await self.quote(409,max_total=342)
        await self.quote(409,max_eta=9)
        self.assertEqual((await self.quote(max_total=343,max_eta=10))["eta_minutes"],10)

    async def test_bad_input(self):
        await self.api("GET","/cart",code=401,actor={})
        await self.put(qty=-1,code=422)
        await self.put(qty=True,code=422)
        await self.api("PUT","/cart/items",dict(revision=0,dish_id="D0001",quantity=1,price=1),422)

    async def test_stale_cart(self):
        key = await self.setup_quote()
        await self.put(0,qty=2,code=409)
        await self.put(1,qty=2)
        await self.confirm(key,409)
        await self.api("DELETE","/cart?revision=2")

    async def test_concurrent_confirmation(self):
        key = await self.setup_quote()
        a,b = await asyncio.gather(self.confirm(key),self.confirm(key))
        self.assertEqual(a["order_id"],b["order_id"])
        self.assertEqual((await self.api("GET","/cart"))["items"],[])
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0],1)
        await self.put(2)
        await self.confirm(key)
        self.assertEqual((await self.api("GET","/cart"))["total_inr"],343)

    async def test_isolation(self):
        key = await self.setup_quote()
        bob = await self.account("bobby")
        self.assertEqual((await self.api("GET","/cart",actor=bob))["items"],[])
        await self.confirm(key,409,bob)
        order = await self.confirm(key)
        await self.api("GET","/orders/"+order["order_id"],code=404,actor=bob)

    async def test_expired(self):
        key = await self.setup_quote()
        with store.connection() as db:
            db.execute("UPDATE checkout_quotes SET expires=0")
        await self.confirm(key,409)

    async def test_explicit(self):
        key = await self.setup_quote()
        await self.confirm(key,409,yes=False)
        await self.confirm(key,422,yes="true")
        with store.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM orders").fetchone()[0],0)

    async def test_profile_change(self):
        key = await self.setup_quote()
        await self.api("PUT","/me/profile",{**self.profile,"budget":1})
        await self.confirm(key,409)
        self.assertIn("blocked",await self.api("GET","/cart"))
        await self.api("DELETE","/cart?revision=1")

    async def test_price_change(self):
        key = await self.setup_quote()
        self.change_catalog("UPDATE dishes SET price=300 WHERE id='D0001'")
        await self.confirm(key,409)
        self.assertEqual((await self.quote())["total_inr"],300)

    async def test_closed(self):
        key = await self.setup_quote()
        self.change_catalog("UPDATE restaurants SET is_open=0 WHERE id='R001'")
        await self.confirm(key,409)

    async def test_status(self):
        order = await self.confirm(await self.setup_quote())
        url = "/orders/"+order["order_id"]
        for seconds,state in [(0,"placed"),(30,"preparing"),(450,"out_for_delivery"),(600,"delivered")]:
            with patch("time.time",return_value=order["created_at_unix"]+seconds):
                self.assertEqual((await self.api("GET",url))["status"],state)
