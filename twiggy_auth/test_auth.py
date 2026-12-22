import httpx
import secrets
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from . import store
from .app import app, _attempts


class AccountTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.enterContext(patch.object(store,"DATABASE",Path(temp.name)/"users.sqlite3"))
        _attempts.clear()
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),base_url="http://test"))
        self.profile = dict(city="Bengaluru",diet="veg",allergens=["peanut"],budget=300)
        self.password = secrets.token_urlsafe(19)

    async def account(self, name, profile=None):
        credentials = dict(username=name,password=self.password)
        created = await self.client.post("/auth/register",json={**credentials,"profile":profile or self.profile})
        self.assertEqual(created.status_code,201,created.text)
        logged = await self.client.post("/auth/login",json=credentials)
        self.assertEqual(logged.status_code,200,logged.text)
        self.assertEqual(logged.headers["cache-control"],"no-store")
        return {"Authorization":"Bearer "+logged.json()["access_token"]}

    async def test_isolation(self):
        a = await self.account("Alice")
        b = await self.account("Bob")
        first = (await self.client.get("/me",headers=a)).json()
        self.assertEqual(first["username"],"alice")
        other = (await self.client.get("/me",headers=b)).json()
        self.assertNotEqual(first["id"],other["id"])
        self.assertEqual((await self.client.put("/me/profile",headers=b,
            json={**self.profile,"city":"Mumbai","user_id":first["id"]})).status_code,422)
        self.assertEqual((await self.client.put("/me/profile",headers=b,
            json={**self.profile,"city":"Mumbai"})).status_code,200)
        self.assertEqual((await self.client.get("/me",headers=a)).json(),first)
        self.assertEqual((await self.client.get("/me",headers=b)).json()["profile"]["city"],"Mumbai")

    async def test_authentication(self):
        for path in ("/me","/me/dishes"):
            self.assertEqual((await self.client.get(path)).status_code,401)
            self.assertEqual((await self.client.get(path,headers={"Authorization":"Bearer invalid"})).status_code,401)

    async def test_logout(self):
        a,b = await self.account("alice"), await self.account("bob")
        self.assertEqual((await self.client.post("/auth/logout",headers=a)).status_code,200)
        self.assertEqual((await self.client.get("/me",headers=a)).status_code,401)
        self.assertEqual((await self.client.get("/me",headers=b)).status_code,200)

    async def test_expiry(self):
        a = await self.account("alice")
        with store.connection() as db:
            db.execute("UPDATE sessions SET expires=0")
        self.assertEqual((await self.client.get("/me",headers=a)).status_code,401)

    async def test_no_plaintext(self):
        a = await self.account("alice")
        with store.connection() as db:
            self.assertTrue(db.execute("SELECT password_hash FROM users").fetchone()[0].startswith("$argon2id$"))
        raw = store.DATABASE.read_bytes()
        self.assertNotIn(self.password.encode(),raw)
        self.assertNotIn(a["Authorization"].split()[1].encode(),raw)
        self.assertNotIn("password",(await self.client.get("/me",headers=a)).text)

    async def test_duplicate_and_wrong_password(self):
        await self.account("alice")
        data = dict(username="ALICE",password=secrets.token_urlsafe(20))
        self.assertEqual((await self.client.post("/auth/register",json={**data,"profile":self.profile})).status_code,409)
        self.assertEqual((await self.client.post("/auth/login",json=data)).status_code,401)

    async def test_constraints(self):
        a = await self.account("alice")
        r = await self.client.get("/me/dishes?exclude=dairy&max_total=900&diet=any",headers=a)
        self.assertEqual(r.status_code,200,r.text)
        self.assertTrue(r.json()["items"])
        for item in r.json()["items"]:
            self.assertEqual(item["veg_type"],"veg")
            self.assertFalse(set(item["allergens"]) & {"peanut","dairy"})
            self.assertLessEqual(item["subtotal_inr"],300)
        for q in ["diet=egg","diet=nonveg","city=Pune","exclude=bogus"]:
            self.assertEqual((await self.client.get("/me/dishes?"+q,headers=a)).status_code,422)
        self.assertEqual((await self.client.get("/me/dishes?quantity=10",headers=a)).json()["total"],0)

    async def test_bad_body(self):
        r = await self.client.post("/auth/register",json={"password":self.password,"username":"abc",
            "profile":{**self.profile,"allergens":["bogus"]}})
        self.assertEqual(r.status_code,422)
        self.assertNotIn(self.password,r.text)

    async def test_throttle(self):
        for i in range(21):
            r = await self.client.post("/auth/login",json={})
        self.assertEqual(r.status_code,429)

    async def test_composition(self):
        paths = (await self.client.get("/openapi.json")).json()["paths"]
        for route in ["/health","/restaurants","/dishes","/auth/register","/me"]:
            self.assertIn(route,paths)
        self.assertEqual((await self.client.get("/health")).status_code,200)
