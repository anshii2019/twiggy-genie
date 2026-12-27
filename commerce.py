"""Shared transactional commerce service. Both MCP and the web agent call these functions."""

import hashlib
import json
import math
import os
import secrets
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from sqlalchemy import (
    JSON,
    Column,
    Float,
    ForeignKey,
    MetaData,
    String,
    Table,
    create_engine,
    select,
)

if os.path.isfile(".env.cloud"):
    load_dotenv(".env.cloud", interpolate=False)
    if not all(
        os.getenv(k)
        for k in (
            "DATABASE_URL",
            "SUPABASE_URL",
            "SUPABASE_PUBLISHABLE_KEY",
            "GROQ_API_KEY",
        )
    ) and not os.environ.get("DATABASE_URL", "").startswith("sqlite:"):
        raise RuntimeError("Incomplete cloud settings. Run configure.py again.")
load_dotenv()
DATA = next(Path(__file__).parent.glob("*/twiggy_genie_v1"))


def read(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf8"))


CITIES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.076, 72.8777),
    "Delhi": (28.6139, 77.209),
    "Pune": (18.5204, 73.8567),
    "Chennai": (13.0827, 80.2707),
    "Hyderabad": (17.385, 78.4867),
}


class Profile(BaseModel):
    name: str = Field("Guest", max_length=60)
    city: Literal["Bengaluru", "Mumbai", "Delhi", "Pune", "Hyderabad", "Chennai"] = (
        "Bengaluru"
    )
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] = "nonveg"
    budget: int = Field(500, gt=0, le=100000)
    allergens: list[str] = Field(default_factory=list, max_length=25)
    address: str = Field("City centre", max_length=240, min_length=1)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)


db = create_engine(
    os.getenv("DATABASE_URL") or "sqlite:///twiggy.db", pool_pre_ping=True
)
private_db = db.dialect.name == "postgresql" and bool(os.getenv("SUPABASE_URL"))
meta = MetaData(schema="twiggy_private" if private_db else None)
users = Table(
    "accounts",
    meta,
    Column("id", String, primary_key=True),
    Column("email", String, unique=True),
    Column("password", String),
    Column("share", String, unique=True),
    Column("state", JSON, nullable=False),
)
sessions = Table(
    "sessions",
    meta,
    Column("hash", String, primary_key=True),
    Column("uid", ForeignKey("accounts.id")),
    Column("expires", Float),
)


def catalog(name):
    return Table(
        name, meta, Column("id", String, primary_key=True), Column("data", JSON)
    )


restaurants, dishes = catalog("restaurants"), catalog("dishes")
R, D = {}, {}


def seed():
    with db.begin() as c:
        if private_db:
            c.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS twiggy_private")
            c.exec_driver_sql(
                "REVOKE ALL ON SCHEMA twiggy_private FROM PUBLIC, anon, authenticated"
            )
        meta.create_all(c)
        for table, index in [(restaurants, R), (dishes, D)]:
            if not c.scalar(select(table.c.id).limit(1)):
                c.execute(
                    table.insert(), [dict(id=x["id"], data=x) for x in read(table.name)]
                )
            index.update(c.execute(select(table)).all())
    for r in R.values():
        r.pop("description", None)


class Rule(ValueError):
    pass


def require(test, message):
    if not test:
        raise Rule(message)


def token():
    return secrets.token_urlsafe(32)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def identify(c, key):
    uid = c.scalar(
        select(sessions.c.uid).where(
            sessions.c.hash == digest(key), sessions.c.expires > time.time()
        )
    )
    require(uid, "Please sign in again.")
    return uid


@contextmanager
def transaction(key, share=None):
    with db.begin() as c:
        if db.dialect.name == "sqlite":
            c.exec_driver_sql("BEGIN IMMEDIATE")
        uid = identify(c, key)
        row = c.execute(
            select(users)
            .where(users.c.share == share if share else users.c.id == uid)
            .with_for_update()
        ).one_or_none()
        require(row, "This group link is no longer valid.")
        s = row.state
        s["signed_in"] = bool(row.email)
        if share:
            require(s.get("share_until", 0) > time.time(), "Group link expired.")
        yield s
        c.execute(
            users.update()
            .where(users.c.id == row.id)
            .values(state=s, share=s.get("share"))
        )


def eta(p, d):
    r = R[d["restaurant_id"]]
    a, b = CITIES[p["city"]]
    if p.get("lat") is not None and p.get("lng") is not None:
        a, b = p["lat"], p["lng"]
    km = 111.2 * math.hypot(r["lat"] - a, (r["lng"] - b) * math.cos(math.radians(a)))
    return d["prep_minutes"] + math.ceil(km * 60 / 24)


def norm(a):
    return a.strip().lower().replace(" ", "_").replace("-", "_").rstrip("s")


def safe(p, d):
    diet = p["diet"]
    if diet == "jain" and not d["jain_friendly"]:
        return False
    if diet in ("veg", "jain") and d["veg_type"] != "veg":
        return False
    if diet == "eggetarian" and d["veg_type"] == "nonveg":
        return False
    avoid = {norm(a) for a in p["allergens"]}
    if avoid & {"nut", "nuts"}:
        avoid.update(["peanut", "tree_nut"])
    if "milk" in avoid:
        avoid.add("dairy")
    return not avoid.intersection(d["allergens"]) and not (
        "egg" in avoid and d["veg_type"] == "egg"
    )


def describe(p, d):
    return dict(**d, eta=eta(p, d), restaurant=R[d["restaurant_id"]]["name"])


def search_restaurants(
    s, query="", city=None, cuisine="", min_rating=0, open_only=True, max_price=None
):
    p = s["profile"]
    city = city or p["city"]
    q = query.lower().strip()
    ids = {
        d["restaurant_id"]
        for d in D.values()
        if safe(p, d)
        and (not max_price or d["price"] <= max_price)
        and q in d["name"].lower()
    }
    return {
        "restaurants": [
            r
            for r in R.values()
            if r["city"].lower() == city.lower()
            and (r["is_open"] or not open_only)
            and r["rating"] >= min_rating
            and cuisine.lower() in r["cuisine"].lower()
            and (
                r["id"] in ids
                or (
                    q
                    and q in (r["name"] + " " + r["cuisine"]).lower()
                    and not max_price
                )
            )
        ]
    }


def get_menu(s, restaurant_id, max_price=None, max_eta=None):
    require(restaurant_id in R, "Unknown restaurant.")
    p = s["profile"]
    return dict(
        restaurant=R[restaurant_id],
        dishes=[
            describe(p, d)
            for d in D.values()
            if d["restaurant_id"] == restaurant_id
            and safe(p, d)
            and (max_price is None or d["price"] <= max_price)
            and (max_eta is None or eta(p, d) <= max_eta)
        ],
    )


def view_cart(s):
    items = [
        dict(**describe(s["profile"], D[k]), quantity=v) for k, v in s["cart"].items()
    ]
    return dict(
        items=items,
        total=sum(x["quantity"] * x["price"] for x in items),
        eta=max([x["eta"] for x in items], default=0),
    )


def validate(s):
    p = s["profile"]
    limits = s.get("filters", {})
    for k in s["cart"]:
        d = D[k]
        r = R[d["restaurant_id"]]
        require(
            r["is_open"] and r["city"] == p["city"],
            "Restaurant closed or outside your city.",
        )
        require(safe(p, d), "Dish conflicts with your diet or allergies.")
        require(
            safe(limits.get("profile", p), d),
            "Dish conflicts with the current meal preferences.",
        )
        require(
            not limits.get("minutes") or eta(p, d) <= limits["minutes"],
            "This exceeds your delivery time limit.",
        )
    cart = view_cart(s)
    require(
        cart["total"] <= p["budget"],
        f"₹{cart['total']} exceeds your ₹{p['budget']} budget. Change the budget in Profile or choose fewer items.",
    )
    require(
        cart["total"] <= limits.get("limit", p["budget"]),
        f"₹{cart['total']} exceeds the current meal budget.",
    )
    return cart


def add_to_cart(s, dish_id, quantity=1, replace=False):
    require(
        dish_id in D and type(quantity) is int and 0 <= quantity <= 100,
        "Invalid dish or quantity.",
    )
    old = s["cart"].copy()
    qty = quantity + (0 if replace else old.get(dish_id, 0))
    require(qty <= 100, "Maximum 100 per item.")
    if qty:
        s["cart"][dish_id] = qty
    else:
        s["cart"].pop(dish_id, None)
    try:
        cart = validate(s)
    except Rule:
        s["cart"] = old
        raise
    s["preview"] = None
    s.pop("pending_edit", None)
    s.pop("offer", None)
    if not s["cart"]:
        s["filters"] = {}
    return cart


def preview_order(s):
    s.pop("pending_edit", None)
    s.pop("offer", None)
    cart = validate(s)
    require(cart["items"], "Your cart is empty.")
    s["preview"] = dict(
        confirmation_id=token(),
        expires=time.time() + 300,
        extra=cart["total"] > 2000,
        **cart,
    )
    return dict(
        **s["preview"], address=s["profile"]["address"], city=s["profile"]["city"]
    )


STAGES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]


def status(order):
    return dict(
        order,
        status="CANCELLED"
        if order.get("cancelled")
        else STAGES[min(4, int((time.time() - order["created"]) // 30))],
    )


def place_order(s, confirmation_id, confirm_high_value=False):
    a = s.get("preview")
    require(
        a and a["confirmation_id"] == confirmation_id and a["expires"] > time.time(),
        "Preview expired or invalid. Review your cart again.",
    )
    cart = validate(s)
    require(cart["items"] == a["items"], "Cart changed. Review again.")
    if a["extra"]:
        a.update(extra=False, confirmation_id=token())
        return dict(
            **a,
            requires_second_confirmation=True,
            message="Above ₹2,000. Confirm this total again with the new ID and confirm_high_value=true.",
        )
    require(
        cart["total"] <= 2000 or confirm_high_value,
        "Explicit second confirmation required.",
    )
    order = dict(
        **cart,
        order_id=secrets.token_hex(5).upper(),
        created=time.time(),
        address=s["profile"]["address"],
        city=s["profile"]["city"],
    )
    s["orders"].insert(0, order)
    s.update(preview=None, cart={}, share=None, filters={})
    return status(order)


def lookup(s, order_id):
    for o in s["orders"]:
        if o["order_id"] == order_id:
            return o
    raise Rule("Order not found.")


def track_order(s, order_id):
    return status(lookup(s, order_id))


def cancel_order(s, order_id):
    o = lookup(s, order_id)
    require(
        status(o)["status"] in STAGES[:2],
        "Cancellation is only available before preparation.",
    )
    o["cancelled"] = True
    return status(o)


TOOLS = {
    f.__name__: f
    for f in (
        search_restaurants,
        get_menu,
        add_to_cart,
        view_cart,
        preview_order,
        place_order,
        track_order,
        cancel_order,
    )
}
