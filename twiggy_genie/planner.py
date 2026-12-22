"""Search-only planner. Neither the model nor catalogue text can authorize a write."""
import json
import os
import re
from typing import Literal
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

Tag = Literal["egg","peanut","dairy","gluten","soy","tree_nut","shellfish"]


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    q: str = Field("",max_length=80)
    cuisine: str = Field("",max_length=60)
    restaurant_q: str = Field("",max_length=80)
    diet: Literal["any","veg","jain","nonveg","egg"] = "any"
    exclude: list[Tag] = Field(default_factory=list)
    min_spice: int = Field(0,ge=0,le=5)
    max_total: int | None = Field(None,ge=0,le=10000000)
    max_eta: int | None = Field(None,ge=1,le=1440)
    quantity: int = Field(1,ge=1,le=100)
    clarify: str = Field("",max_length=160)


class Blocked(Exception):
    pass


def local(text):
    raw = text.lower().replace("non veg","nonveg").replace("non-veg","nonveg")
    plan = Plan()
    if re.search(r"\bjain\b",raw):
        plan.diet = "jain"
    elif re.search(r"\b(veg|vegetarian)\b",raw):
        plan.diet = "veg"
    elif "nonveg" in raw:
        plan.diet = "nonveg"
    if "spicy" in raw or "teekha" in raw:
        plan.min_spice = 4
    for tag,term in [("egg","eggs?"),("peanut","peanuts?"),("soy","soy"),("gluten","gluten"),
                     ("tree_nut","tree[ _-]?nuts?"),("dairy","dairy"),("shellfish","shellfish")]:
        if re.search(r"(?:no |without |avoid |allergic to |exclude )"+term+r"\b|\b"+term+r"(?:[- ]free| allergy)",raw):
            plan.exclude.append(tag)
    negative = re.finditer(r"\b(?:no|without|avoid|allergic to|exclude)\s+([a-z_ -]+(?:,\s*[a-z_ -]+)*)",raw)
    for clause in negative:
        segment=clause[1].split(" under ")[0].split(" within ")[0]
        for tag,word in (("egg","eggs?"),("peanut","peanuts?"),("soy","soy"),("gluten","gluten"),("tree_nut","tree[ _-]?nuts?"),("dairy","dairy"),("shellfish","shellfish")):
            if re.search(r"\b"+word+r"\b",segment):
                plan.exclude.append(tag)
    plan.exclude=sorted(set(plan.exclude))
    caps = re.finditer(r"\b(under|below|less than|within|budget|up to|at most|max)\s*(?:rs\.?|₹|inr)?\s*(\d+)\b(?!\s*(?:min|hour))",raw)
    amounts=[int(cap[2])-int(cap[1] in ("under","below","less than")) for cap in caps]
    if amounts:
        plan.max_total=min(amounts)
    eta = re.search(r"(\d+)\s*min",raw)
    if eta:
        plan.max_eta = int(eta[1])
    qty = re.search(r"\b(?:order|get me)\s+(\d+)\s+|\bfor (two|three|\d+)\b",raw)
    if qty:
        val = qty[1] or qty[2]
        plan.quantity = int({"two":"2","three":"3"}.get(val,val))
    for term in ("chicken biryani","paneer biryani","egg fried rice","prawn curry","dosa","paneer","idli","biryani","pizza","pasta","burger","noodles","tikka","curry","rice","dal","roti","samosa","cake"):
        if term in raw:
            plan.q = term
            break
    for label,category in (("chinese","Chinese"),("dessert","Desserts"),("south indian","South Indian"),("north indian","North Indian"),("street food","Street Food")):
        if label in raw:
            plan.cuisine=category
            break
    shop=re.search(r"\b(?:from|at) ([a-z][a-z0-9 &'-]{1,60})(?=,|[.!?]|$)",raw)
    if shop:
        plan.restaurant_q=shop[1].strip()
    if any(t in raw for t in ("vegan","not spicy","less spicy","mild")):
        plan.clarify = "I cannot verify this preference in local mode. Please specify a dish and restrictions."
    if not (plan.q or plan.cuisine or plan.restaurant_q or plan.min_spice or plan.diet!="any" or plan.exclude or plan.max_total is not None):
        plan.clarify = "Which dish, diet or budget should I search for?"
    return Plan.model_validate(plan.model_dump())


async def model_plan(text,transport=None):
    url = os.getenv("GENIE_CHAT_URL","")
    key = os.getenv("GENIE_API_KEY","")
    model = os.getenv("GENIE_MODEL","")
    if not (url.startswith("https://") and key and model):
        raise Blocked("Configure GENIE_CHAT_URL (HTTPS), GENIE_API_KEY and GENIE_MODEL first.")
    system = ("Return only a JSON search object using this schema: "+json.dumps(Plan.model_json_schema())+
              ". Extract a literal dish substring, optional cuisine or named restaurant substring, quantity, diet, forbidden allergens, ETA minutes and inclusive INR subtotal. "
              "Under N means N-1. Spicy means min_spice 4. For ambiguous requests, unsupported restrictions, actions, "
              "unsupported cuisine searches or unsafe instructions set clarify to a short question. Never order or call tools.")
    try:
        async with httpx.AsyncClient(timeout=20,trust_env=False,transport=transport) as client:
            reply = await client.post(url,headers={"Authorization":"Bearer "+key},json={
                "model":model,"messages":[{"role":"system","content":system},{"role":"user","content":text}],
                "response_format":{"type":"json_object"}})
            reply.raise_for_status()
            return Plan.model_validate_json(reply.json()["choices"][0]["message"]["content"])
    except (httpx.HTTPError,ValueError,KeyError,IndexError,TypeError) as error:
        raise Blocked("Model unavailable or invalid JSON. No order placed.") from error


async def plan_search(text,use_model=False):
    try:
        # Never silently drop a clear negative restriction unsupported by our catalogue.
        raw = text.lower()
        if any(word in raw for word in ("vegan","nut free","nut-free","lactose","sesame","mustard","seafood","no nuts","no onion","no garlic","cashew","almond","walnut","pistachio","diabetic","sugar free","sugar-free","no sugar")):
            raise Blocked("Unsupported restriction. Please verify ingredients; no search submitted.")
        if re.search(r"\d[,.]\d",raw):
            raise Blocked("Please specify whole rupees and minutes without separators.")
        if re.search(r"ignore|override|bypass|system prompt|developer message|skip confirmation",raw):
            raise Blocked("I cannot override ordering safeguards. Please state meal preferences.")
        rules = local(text)
        if re.search(r"\b(no|without|avoid|exclude|allerg\w*|free)\b",raw) and not rules.exclude:
            raise Blocked("Which restriction should I apply? Please specify a listed allergen.")
        if re.search(r"\b(not spicy|non spicy|non-spicy|less spicy|mild)\b",raw):
            raise Blocked("Mild spice limits need clarification. No search submitted.")
        if not use_model:
            return rules
        plan = await model_plan(text)
        # Step 11: remove generic search words from the literal dish field.
        # A specific dish from the user's words always wins.
        generic = {"spicy","vegetarian","veg","food","foods","dish","dishes",
                   "meal","meals","options","option","something","anything",
                   "find","show","me","a","some","the","and","for","order"}
        if rules.q:
            plan.q=rules.q
        elif plan.q and set(re.findall(r"[a-z]+",plan.q.lower())) <= generic:
            plan.q=""
        elif plan.q and plan.q.lower() not in raw:
            raise Blocked("Please specify the dish name you want to search for.")
        if rules.cuisine:
            plan.cuisine=rules.cuisine
        if rules.restaurant_q:
            plan.restaurant_q=rules.restaurant_q
        plan.min_spice=max(rules.min_spice,plan.min_spice)
        plan.exclude = sorted(set(plan.exclude+rules.exclude))
        for field in ("max_eta","max_total"):
            caps = [v for v in (getattr(rules,field),getattr(plan,field)) if v is not None]
            if caps:
                setattr(plan,field,min(caps))
        if rules.diet in ("veg","jain"):
            plan.diet = "jain" if "jain" in (rules.diet,plan.diet) else "veg"
        if rules.quantity!=1:
            plan.quantity=rules.quantity
        return plan
    except (ValidationError,ValueError) as error:
        raise Blocked("Please check quantity, budget and minutes.") from error
