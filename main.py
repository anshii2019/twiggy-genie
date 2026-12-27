import hashlib
import hmac
import inspect
import json
import os
import secrets
import time
from collections import deque
from threading import Lock
from contextlib import asynccontextmanager
from typing import Literal

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

import agent
import commerce as c

hosts = ["localhost:*", "127.0.0.1:*", "testserver"] + os.getenv(
    "PUBLIC_HOST", ""
).split(",")
hosts = [
    h.strip() for h in hosts + [os.getenv("RENDER_EXTERNAL_HOSTNAME", "")] if h.strip()
]


def publishable_key():
    return os.getenv("SUPABASE_PUBLISHABLE_KEY") or os.getenv("SUPABASE_ANON_KEY")


mcp = FastMCP(
    "Twiggy Genie",
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        allowed_hosts=hosts,
        allowed_origins=[p + h for h in hosts for p in ("https://", "http://")],
    ),
)


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    price_band: int
    lat: float
    lng: float
    open_hours: str


class Item(BaseModel):
    id: str
    restaurant_id: str
    name: str
    price: int
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    prep_minutes: int
    spice_level: int
    eta: int
    restaurant: str
    rating: float
    quantity: int = 1


class Search(BaseModel):
    restaurants: list[Restaurant]


class Menu(BaseModel):
    restaurant: Restaurant
    dishes: list[Item]


class Cart(BaseModel):
    items: list[Item]
    total: int
    eta: int


class Preview(Cart):
    confirmation_id: str
    expires: float
    extra: bool
    address: str
    city: str


class Order(Cart):
    order_id: str
    created: float
    status: str
    address: str
    city: str


class Placement(Cart):
    order_id: str | None = None
    created: float | None = None
    status: str | None = None
    address: str | None = None
    city: str | None = None
    confirmation_id: str | None = None
    expires: float | None = None
    message: str | None = None
    requires_second_confirmation: bool = False


def bearer(value):
    if not value or not value.startswith("Bearer "):
        raise HTTPException(401, "Bearer token required")
    return value[7:]


def invoke(ctx, name, args):
    key = bearer(ctx.request_context.request.headers.get("authorization"))
    with c.transaction(key) as s:
        return c.TOOLS[name](s, **{k: v for k, v in args.items() if k != "ctx"})


@mcp.tool()
def search_restaurants(
    ctx: Context,
    query: str = "",
    city: str | None = None,
    cuisine: str = "",
    min_rating: float = 0,
    open_only: bool = True,
    max_price: int | None = None,
) -> Search:
    """Search by restaurant, dish or cuisine. Defaults to open restaurants in your city."""
    return Search(**invoke(ctx, "search_restaurants", locals()))


@mcp.tool()
def get_menu(
    ctx: Context,
    restaurant_id: str,
    max_price: int | None = None,
    max_eta: int | None = None,
) -> Menu:
    """Menu filtered by profile, optional price and minutes."""
    return Menu(**invoke(ctx, "get_menu", locals()))


@mcp.tool()
def add_to_cart(
    ctx: Context, dish_id: str, quantity: int = 1, replace: bool = False
) -> Cart:
    """Add a quantity or set it with replace=true. Set zero with replace to remove."""
    return Cart(**invoke(ctx, "add_to_cart", locals()))


@mcp.tool()
def view_cart(ctx: Context) -> Cart:
    """Read current items and total in rupees."""
    return Cart(**invoke(ctx, "view_cart", locals()))


@mcp.tool()
def preview_order(ctx: Context) -> Preview:
    """Show items, total and address. Ask the user to confirm before placing."""
    return Preview(**invoke(ctx, "preview_order", locals()))


@mcp.tool()
def place_order(
    ctx: Context, confirmation_id: str, confirm_high_value: bool = False
) -> Placement:
    """Only after explicit approval. If challenged, ask again and use new ID with confirm_high_value."""
    result = invoke(ctx, "place_order", locals())
    return Placement(**result)


@mcp.tool()
def track_order(ctx: Context, order_id: str) -> Order:
    """Read status of an order you own."""
    return Order(**invoke(ctx, "track_order", locals()))


@mcp.tool()
def cancel_order(ctx: Context, order_id: str) -> Order:
    """Cancel before preparation begins."""
    return Order(**invoke(ctx, "cancel_order", locals()))


transport = mcp.streamable_http_app()


@asynccontextmanager
async def lifespan(app):
    if bool(os.getenv("SUPABASE_URL")) != bool(publishable_key()):
        raise RuntimeError("Configure both Supabase URL and publishable key.")
    if os.getenv("TWIGGY_CLOUD") == "1" and not (
        c.private_db and publishable_key() and os.getenv("GROQ_API_KEY")
    ):
        raise RuntimeError(
            "Cloud deployment requires Supabase Auth, PostgreSQL and Groq."
        )
    c.seed()
    async with mcp.session_manager.run():
        yield


app = FastAPI(title="Twiggy Commerce", lifespan=lifespan)
app.router.routes.extend(transport.routes)


class Window:
    """Shared per-process ceiling for the single-worker demo."""

    def __init__(self, maximum, seconds=60):
        self.events = deque()
        self.maximum, self.seconds = maximum, seconds
        self.lock = Lock()

    def admit(self):
        with self.lock:
            now = time.monotonic()
            while self.events and self.events[0] <= now - self.seconds:
                self.events.popleft()
            if len(self.events) >= self.maximum:
                return False
            self.events.append(now)
            return True


cloud_windows = {
    "/api/eval/token": Window(90),
    "/api/auth/signup": Window(12),
    "/api/auth/login": Window(45),
    "/api/chat": Window(90),
}
provider_window = Window(int(os.getenv("GROQ_REQUESTS_PER_MINUTE", "25")))


@app.middleware("http")
async def protect(request: Request, call_next):
    window = cloud_windows.get(request.url.path.rstrip("/"))
    if os.getenv("TWIGGY_CLOUD") == "1" and window and not window.admit():
        return JSONResponse(
            {"detail": "Demo request limit reached. Try again in a minute."},
            429,
            headers={"Retry-After": "60"},
        )
    if request.url.path.rstrip("/") == "/mcp":
        try:
            with c.db.connect() as conn:
                c.identify(conn, bearer(request.headers.get("authorization")))
        except (c.Rule, HTTPException):
            return JSONResponse({"detail": "Invalid token"}, 401)
    return await call_next(request)


@app.exception_handler(c.Rule)
async def failure(req, err):
    return JSONResponse({"detail": str(err)}, 401 if "sign in" in str(err) else 400)


@app.get("/api/health")
def health():
    return {
        "restaurants": len(c.R),
        "dishes": len(c.D),
        "planner": "Groq" if os.getenv("GROQ_API_KEY") else "Local",
        "auth": "Supabase" if os.getenv("SUPABASE_URL") else "Local",
        "database": c.db.dialect.name,
    }


def issue(conn, uid):
    key = c.token()
    conn.execute(
        c.sessions.insert().values(
            uid=uid, hash=c.digest(key), expires=time.time() + 86400
        )
    )
    return {"token": key}


def create(conn, profile, email=None, password=None, contact=None):
    uid = c.token()
    conn.execute(
        c.users.insert().values(
            id=uid,
            email=email,
            password=password,
            state=dict(
                profile=profile.model_dump(),
                cart={},
                orders=[],
                history=[],
                contact=contact,
            ),
        )
    )
    return issue(conn, uid)


@app.post("/api/eval/token")
def test_token(profile: c.Profile):
    with c.db.begin() as conn:
        return create(conn, profile)


class Credentials(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=254)
    password: str = Field(min_length=8, max_length=128)
    profile: c.Profile = Field(default_factory=c.Profile)


def password_hash(p, salt):
    return (
        salt
        + ":"
        + hashlib.scrypt(
            p.encode(), salt=salt.encode(), n=2**15, r=8, p=1, maxmem=67108864
        ).hex()
    )


@app.post("/api/auth/{mode}")
def auth(mode: Literal["signup", "login"], data: Credentials):
    email = data.email.lower()
    contact = email
    initial = data.profile
    url = os.getenv("SUPABASE_URL")
    pwd = None
    if url:
        path = "signup" if mode == "signup" else "token?grant_type=password"
        payload = {"email": email, "password": data.password}
        if mode == "signup":
            payload["data"] = {"full_name": initial.name.strip(), "city": initial.city}
        try:
            res = httpx.post(
                url.rstrip("/") + "/auth/v1/" + path,
                headers={"apikey": publishable_key()},
                json=payload,
                timeout=12,
            )
        except httpx.HTTPError:
            raise HTTPException(
                503, "Supabase Auth is unavailable. Try again later."
            ) from None
        c.require(
            res.is_success, "Authentication failed. Check your email and password."
        )
        if mode == "signup" and not res.json().get("access_token"):
            return {"verify": True, "detail": "Verify your email, then sign in."}
        c.require(res.json().get("access_token"), "Verify your email, then sign in.")
        user = res.json()["user"]
        email = "supabase:" + user["id"]
        # Only use validated display fields as defaults. Identity comes from Auth.
        meta = user.get("user_metadata") or {}
        city = meta.get("city")
        name = meta.get("full_name")
        initial = c.Profile(
            name=name.strip()[:60]
            if isinstance(name, str) and name.strip()
            else "Guest",
            city=city if isinstance(city, str) and city in c.CITIES else "Bengaluru",
        )
    elif mode == "signup":
        pwd = password_hash(data.password, secrets.token_hex(16))
    try:
        with c.db.begin() as conn:
            row = conn.execute(
                select(c.users).where(c.users.c.email == email).with_for_update()
            ).first()
            if (url and not row) or mode == "signup" and not url:
                return create(conn, initial, email, pwd, contact)
            c.require(
                row
                and (
                    url
                    or row.password
                    and hmac.compare_digest(
                        row.password,
                        password_hash(data.password, row.password.split(":")[0]),
                    )
                ),
                "Invalid email or password.",
            )
            conn.execute(
                c.users.update()
                .where(c.users.c.id == row.id)
                .values(state={**row.state, "contact": contact})
            )
            return issue(conn, row.id)
    except IntegrityError:
        raise c.Rule("Email already registered.")


@app.post("/api/logout")
def logout(authorization: str = Header()):
    with c.db.begin() as conn:
        conn.execute(
            c.sessions.delete().where(
                c.sessions.c.hash == c.digest(bearer(authorization))
            )
        )
    return {"ok": True}


@app.put("/api/profile")
def profile(data: c.Profile, authorization: str = Header()):
    with c.transaction(bearer(authorization)) as s:
        s.pop("offer", None)
        s.pop("pending_edit", None)
        s.update(profile=data.model_dump(), preview=None, filters={})
        c.validate(s)
    return data


@app.get("/api/state")
def state(authorization: str = Header(), share: str | None = None):
    with c.transaction(bearer(authorization), share) as s:
        if s.get("preview") and s["preview"]["expires"] <= time.time():
            s["preview"] = None
        p = s["profile"]
        catalog = [
            c.describe(p, d)
            for d in c.D.values()
            if c.R[d["restaurant_id"]]["city"] == p["city"]
            and c.R[d["restaurant_id"]]["is_open"]
            and c.safe(p, d)
        ]
        if share:
            return dict(
                profile={"city": p["city"], "name": "Guest"},
                cart=c.view_cart(s),
                catalog=catalog,
                orders=[],
                history=[],
            )
        return {
            **s,
            "orders": [c.status(o) for o in s["orders"]],
            "cart": c.view_cart(s),
            "catalog": catalog,
        }


@app.post("/api/group")
def group(authorization: str = Header(), stop: bool = False):
    with c.transaction(bearer(authorization)) as s:
        s.update(share=None if stop else c.token(), share_until=time.time() + 3600)
        return {"share": s["share"]}


@app.post("/api/reset")
def reset(authorization: str = Header()):
    with c.transaction(bearer(authorization)) as s:
        s.pop("offer", None)
        s.pop("pending_edit", None)
        s.update(history=[], preview=None, filters={}, cart={}, share=None)
        return {"ok": True}


@app.post("/api/tools/{name}")
def tool(
    name: str, args: dict, authorization: str = Header(), share: str | None = None
):
    c.require(name in c.TOOLS, "Unknown tool.")
    if share:
        c.require(
            name == "add_to_cart"
            and not args.get("replace")
            and args.get("quantity", 1) == 1,
            "Group members can only add one portion at a time.",
        )
    if share:
        with c.transaction(bearer(authorization)) as guest:
            item = args.get("dish_id")
            c.require(
                isinstance(item, str)
                and item in c.D
                and c.safe(guest["profile"], c.D[item]),
                "Check your own dietary restrictions.",
            )
    with c.transaction(bearer(authorization), share) as s:
        try:
            fn = globals()[name]
            inspect.signature(fn).bind(None, **args)
            from pydantic import TypeAdapter

            for k, v in args.items():
                TypeAdapter(fn.__annotations__[k]).validate_python(v, strict=True)
        except (TypeError, ValidationError):
            raise c.Rule("Invalid tool arguments.")
        return c.TOOLS[name](s, **args)


class Chat(BaseModel):
    text: str = Field(min_length=1, max_length=600)


@app.post("/api/chat")
def chat(data: Chat, authorization: str = Header(), stream: bool = False):
    key = bearer(authorization)
    with c.transaction(key) as s:
        # Previous assistant previews contain the saved delivery address.
        history = [
            {"role": "user", "content": x["content"]}
            for x in s["history"][-6:]
            if x["role"] == "user"
        ]
    if data.text.lower().strip().rstrip("!.?") in agent.APPROVE | agent.DECLINE:
        plan, usage = agent.Plan(), {}
    elif os.getenv("TWIGGY_CLOUD") == "1" and not provider_window.admit():
        plan, usage = agent.Plan(), {"fallback": True, "reason": "provider_limit"}
    else:
        plan, usage = agent.groq(data.text, history)
    with c.transaction(key) as s:
        result = agent.respond(s, data.text, plan, usage)
    if not stream:
        return result

    def chunks():
        for tool in result["tools"]:
            yield json.dumps({"tool": tool}) + "\n"
        for word in result["message"].split(" "):
            yield json.dumps({"word": word + " "}) + "\n"
            time.sleep(0.028)
        yield (
            json.dumps({"done": result["kind"], "language": result["language"]}) + "\n"
        )

    return StreamingResponse(
        chunks(), media_type="application/x-ndjson", headers={"X-Accel-Buffering": "no"}
    )


if os.path.isdir("out"):
    app.mount("/", StaticFiles(directory="out", html=True))
