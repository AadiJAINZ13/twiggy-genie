"""One instance per signed-in conversation. Writes use explicit commands only."""
import re
from step10.context import refine
from .planner import Blocked, plan_search


class Genie:
    def __init__(self,client,lat,lng,use_model=False):
        self.client = client
        self.point = {"lat":lat,"lng":lng}
        self.use_model = use_model
        self.options = []
        self.filters = {}
        self.quote = None
        self.second = False
        self.order_id = None
        self.trace = []
        self.remembered = None

    async def call(self,name,**kwargs):
        self.trace.append(name)
        result = await self.client.call_tool(name,kwargs)
        data = result.structuredContent or {}
        if result.isError:
            raise Blocked(data.get("error","Tool rejected request. Check cart before retry."))
        return data

    @staticmethod
    def lines(cart):
        if cart.get("blocked"):
            return cart["blocked"]+"; use clear to reset."
        return " | ".join(f"{i['quantity']} x {i['name']}" for i in cart["items"])+f" | INR {cart['total_inr']}"

    def verify(self,cart):
        if cart.get("blocked"):
            raise Blocked(cart["blocked"])
        if not cart["items"]:
            raise Blocked("Cart empty. Search and select a dish first.")
        state = (cart["revision"],[(i["dish_id"],i["quantity"],i["unit_inr"]) for i in cart["items"]])
        if state!=self.remembered:
            raise Blocked("Cart changed outside this chat. Review cart, then clear and select again.")
        for i in cart["items"]:
            if set(i["allergens"]).intersection(self.filters["exclude"]):
                raise Blocked("Allergen conflict. Clear cart and search again.")

    async def turn(self,text):
        self.trace=[]
        text=text.strip().lower()
        if not text or len(text)>600:
            return "Please enter 1-600 characters."
        try:
            return await self._turn(text)
        except Blocked as error:
            self.quote=None
            return str(error)

    async def _turn(self,text):
        if text in ("confirm","confirm again"):
            if not self.quote:
                return "Preview first. No order sent."
            if self.quote["total_inr"]>2000 and not self.second:
                self.second=True
                return "Above INR 2000. Type CONFIRM AGAIN to approve this total."
            if text!=("confirm again" if self.second else "confirm"):
                return "Check the confirmation prompt."
            order=await self.call("place_order",quote_id=self.quote["quote_id"],confirmed=True)
            self.quote=None
            self.remembered=None
            self.options=[]
            self.filters={}
            self.order_id=order["order_id"]
            return f"Simulated order {self.order_id} | {order['status']} | INR {order['total_inr']}"
        self.quote=None
        self.second=False
        if text == "new search":
            if self.remembered:
                return "Clear the active cart before starting a new search."
            self.options=[]
            self.filters={}
            return "Search reset. Profile limits remain. What would you like?"
        if text in ("no","cancel","stop"):
            return "Confirmation cancelled. Cart unchanged."
        if text=="status":
            if not self.order_id:
                return "No order placed in this chat."
            order=await self.call("get_order_status",order_id=self.order_id)
            return f"{self.order_id} | {order['status']}"
        if text=="cart":
            return self.lines(await self.call("get_cart"))
        if text=="clear":
            cart=await self.call("get_cart")
            await self.call("clear_cart",revision=cart["revision"])
            self.remembered=None
            self.options=[]
            self.filters={}
            return "Cart cleared. Search reset. Profile limits remain."
        if text in ("preview","checkout"):
            cart=await self.call("get_cart")
            self.verify(cart)
            limits={k:v for k,v in self.filters.items() if k in ("max_total","max_eta")}
            view=await self.call("preview_order",revision=cart["revision"],**self.point,**limits)
            self.verify(view)
            self.quote=view
            return (self.lines(view)+f" | {view['restaurant_id']} | {view['eta_minutes']} min | "
                    f"delivery {self.point['lat']}, {self.point['lng']} | simulated. Type CONFIRM or cancel.")
        edit=re.fullmatch(r"(?:make it|quantity|qty) (one|two|three|[0-9]{1,3})",text)
        select=re.fullmatch(r"(?:add|choose|select) ([1-5])",text)
        if text in ("first","second","third","second wala add kar do"):
            select=re.fullmatch(r"add ([1-5])","add "+{"first":"1","third":"3"}.get(text,"2"))
        if (edit and (self.remembered or not self.filters)) or select:
            cart=await self.call("get_cart")
            if select:
                index=int(select[1])-1
                if index>=len(self.options):
                    return "Which dish? Search first, then type add 1."
                if cart.get("blocked") or cart["items"]:
                    return "Single-item demo. Use quantity 2 to edit or clear before switching."
                dish=self.options[index]
                qty=self.filters["quantity"]
                key,price=dish["id"],dish["price"]
            else:
                self.verify(cart)
                line=cart["items"][0]
                key,price=line["dish_id"],line["unit_inr"]
                qty=int({"one":"1","two":"2","three":"3"}.get(edit[1],edit[1]))
            if not 1<=qty<=100:
                return "Choose quantity 1-100 or type clear."
            if qty*price>self.filters.get("max_total",10**9):
                return "Over your requested budget. Cart unchanged."
            updated=await self.call("add_to_cart" if select else "update_cart",revision=cart["revision"],
                                    dish_id=key,quantity=qty)
            self.remembered=(updated["revision"],[(key,qty,price)])
            self.verify(updated)
            return self.lines(updated)+" | Type preview to review."
        if self.remembered:
            return "Cart active. Use cart, quantity 2, preview or clear. No order sent."
        self.options=[]
        if self.filters:
            plan=refine(self.filters,text)
        else:
            plan=await plan_search(text,self.use_model)
        if plan.clarify:
            return plan.clarify
        self.filters=plan.model_dump(exclude_none=True,exclude={"clarify"})
        results=await self.call("search_dishes",**self.filters,**self.point)
        self.options=results["items"][:5]
        if not self.options:
            return "No matching dish under your current preferences. Try a different dish, change the budget or ETA explicitly, or start a new search. Allergy and diet filters stay in effect during refinements."
        rows=[f"{i}. {d['name']} at {d['restaurant_name']} | INR {d['subtotal_inr']} | "
              f"{d['eta_minutes']} min | tags: {', '.join(d['allergens']) or 'none listed'}"
              for i,d in enumerate(self.options,1)]
        return f"Search: {self.filters}\n"+"\n".join(rows)+"\nReview filters. Type add 1 to select. Tags are not an allergy guarantee."
