"""Typed edits to an existing search. No order actions are inferred here."""
import re
from twiggy_genie.planner import Plan, Blocked, local

DISHES = "dosa|paneer|idli|biryani|pizza|pasta|burger|noodles|tikka|curry|rice|dal|roti|samosa|cake"
HELP = ("Keep these filters? Try 'sirf dosa dikhao', 'under 350', 'within 25 minutes', "
        "'no dairy', or 'new search' to reset the search filters. Profile limits still apply.")


def refine(previous, message):
    text = " ".join(message.lower().strip(" .!?").split())
    plan = Plan.model_validate(previous)
    dish = re.fullmatch(rf"(?:(?:only|just|sirf|show me|show only|only show) )?({DISHES})(?: only| dikhao| instead)?", text)
    money = re.fullmatch(r"(?:change (?:the )?budget to |budget (?:to |is )?)?(under |below |up to |max |budget )?(?:₹|rs\.? ?|inr )?([0-9]{1,7})(?: rupees| tak)?", text)
    eta = re.fullmatch(r"(?:within |in |max |eta )?([0-9]{1,4}) ?(?:min|mins|minutes)(?: mein)?", text)
    quantity = re.fullmatch(r"(?:for|make it|quantity) (one|two|three|[0-9]{1,3})",text)
    if dish:
        plan.q = dish[1]
    elif money and re.search(r"budget|under|below|up to|max|₹|rs|inr|rupees| tak",text):
        amount = int(money[2]) - int(money[1] in ("under ", "below "))
        if amount < 1:
            raise Blocked("Please give a positive budget.")
        plan.max_total = amount
    elif eta and 1 <= int(eta[1]) <= 1440:
        plan.max_eta = int(eta[1])
    elif quantity:
        qty = int({"one":1,"two":2,"three":3}.get(quantity[1],quantity[1]))
        if not 1 <= qty <= 100:
            raise Blocked("Choose a quantity from 1 to 100.")
        plan.quantity = qty
    elif text in ("spicy","make it spicy","teekha"):
        plan.min_spice = max(4,plan.min_spice)
    elif text in ("jain","jain only","only jain"):
        plan.diet = "jain"
    elif text in ("any dish","all dishes"):
        plan.q = ""
    elif re.fullmatch(r"(?:also )?(?:no|without|exclude|avoid) (?:eggs?|peanuts?|soy|gluten|dairy|tree nuts?|shellfish)(?: please)?",text):
        tags = local(text).exclude
        if not tags:
            raise Blocked(HELP)
        plan.exclude = sorted(set(plan.exclude).union(tags))
    else:
        raise Blocked(HELP)
    return Plan.model_validate(plan.model_dump())
