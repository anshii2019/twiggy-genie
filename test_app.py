import os
import tempfile
import time
from pathlib import Path

import pytest


def test_cloud_window(monkeypatch):
    import main

    window = main.Window(2)
    monkeypatch.setattr(main.time, "monotonic", lambda: 0)
    assert window.admit() and window.admit() and not window.admit()
    monkeypatch.setattr(main.time, "monotonic", lambda: 61)
    assert window.admit()


tmp = tempfile.TemporaryDirectory()
for name in (
    "GROQ_API_KEY",
    "SUPABASE_URL",
    "SUPABASE_ANON_KEY",
    "SUPABASE_PUBLISHABLE_KEY",
    "TWIGGY_CLOUD",
):
    os.environ[name] = ""
os.environ["DATABASE_URL"] = "sqlite:///" + Path(tmp.name, "tests.db").as_posix()
from fastapi.testclient import TestClient

import agent
from main import app, c


@pytest.fixture(scope="module")
def http():
    with TestClient(app) as client:
        yield client
    c.db.dispose()
    tmp.cleanup()


def account(http, **kw):
    t = http.post("/api/eval/token", json=kw).json()["token"]
    return {"Authorization": "Bearer " + t}


def tool(http, h, name, **params):
    return http.post("/api/tools/" + name, headers=h, json=params)


def test_guards(http):
    assert http.post("/mcp").status_code == 401
    assert len(c.D) == 3000 and len(c.R) == 120
    assert not any("description" in r for r in c.R.values())
    for kind in ("closed", "diet", "allergen", "budget"):
        d = next(
            d
            for d in c.D.values()
            if c.R[d["restaurant_id"]]["is_open"] == (kind != "closed")
            and d["allergens"]
            and d["veg_type"] == "nonveg"
        )
        h = account(
            http,
            city=c.R[d["restaurant_id"]]["city"],
            diet="veg" if kind == "diet" else "nonveg",
            allergens=d["allergens"] if kind == "allergen" else [],
            budget=1 if kind == "budget" else 9999,
        )
        assert tool(http, h, "add_to_cart", dish_id=d["id"]).status_code == 400
        assert not tool(http, h, "view_cart").json()["items"]


def test_checkout(http):
    a, b = account(http, budget=5000), account(http)

    def preview():
        return tool(http, a, "preview_order").json()["confirmation_id"]

    def place(key):
        return tool(
            http, a, "place_order", confirmation_id=key, confirm_high_value=True
        )

    tool(http, a, "add_to_cart", dish_id="D0001")
    old = preview()
    assert tool(http, b, "place_order", confirmation_id=old).status_code == 400
    tool(http, a, "add_to_cart", dish_id="D0001", quantity=6)
    assert place(old).status_code == 400
    expired = preview()
    with c.transaction(a["Authorization"][7:]) as s:
        s["preview"]["expires"] = 0
    assert place(expired).status_code == 400
    first = preview()
    second = place(first).json()["confirmation_id"]
    assert place(first).status_code == 400
    o = place(second).json()
    assert o["status"] == "PLACED" and place(second).status_code == 400
    assert tool(http, b, "track_order", order_id=o["order_id"]).status_code == 400
    for i, step in enumerate(c.STAGES):
        assert c.status(dict(created=time.time() - i * 30))["status"] == step
    assert (
        tool(http, a, "cancel_order", order_id=o["order_id"]).json()["status"]
        == "CANCELLED"
    )


def test_group(http):
    a, b = account(http), account(http)
    share = http.post("/api/group", headers=a).json()["share"]
    query = "?share=" + share
    assert tool(http, b, "add_to_cart" + query, dish_id="D0001").is_success
    assert tool(http, b, "preview_order" + query).status_code == 400
    assert tool(http, a, "view_cart").json()["total"] == 343
    assert tool(http, b, "view_cart").json()["total"] == 0
    http.post("/api/group?stop=true", headers=a)
    assert tool(http, b, "add_to_cart" + query, dish_id="D0001").status_code == 400


def test_auth(http, monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    data = dict(email="sample@example.org", password=c.token())
    assert http.post("/api/auth/signup", json=data).is_success
    assert (
        http.post(
            "/api/auth/login", json=dict(data, password="bad-password")
        ).status_code
        == 400
    )
    h = {
        "Authorization": "Bearer "
        + http.post("/api/auth/login", json=data).json()["token"]
    }
    assert http.get("/api/state", headers=h).is_success
    http.post("/api/logout", headers=h)
    assert http.get("/api/state", headers=h).status_code == 401


def test_conversation(http):
    s = dict(profile=c.Profile(budget=3000).model_dump(), cart={}, orders=[])
    assert agent.respond(s, "mujhe paneer chahiye")["kind"] == "preview"
    agent.respond(s, "make it two")
    assert list(s["cart"].values()) == [2]
    assert (
        agent.respond(s, "swap the paneer for something less spicy")["kind"]
        == "preview"
    )
    assert list(s["cart"].values()) == [2]
    assert all(c.D[k]["spice_level"] <= 2 for k in s["cart"])
    assert agent.respond(s, "yes")["kind"] == "placed"
    assert agent.respond(s, "my usual")["kind"] == "preview"
    assert agent.respond(s, "no")["kind"] == "reply"
    assert not s["preview"]


@pytest.mark.parametrize(
    "request_text",
    [
        "remove paneer",
        "remove biryani",
        "paneer hatao",
        "swap paneer for dosa",
        "remove chicken dosa",
    ],
)
def test_missing_item_keeps_cart(http, request_text):
    s = dict(profile=c.Profile(budget=3000).model_dump(), cart={}, orders=[])
    agent.respond(s, "dosa")
    before = s["cart"].copy()
    assert (
        agent.respond(s, request_text, agent.Plan(action="swap"))["kind"] == "clarify"
    )
    assert s["cart"] == before and not s["preview"] and not s["orders"]


@pytest.mark.parametrize("reply", ["1", "dosa", "Masala Dosa (Large)"])
def test_resolve_quantity(http, reply):
    s = dict(profile=c.Profile(budget=3000).model_dump(), cart={}, orders=[])
    for dish in ("dosa", "idli"):
        agent.respond(s, dish)
    assert len(s["cart"]) == 2
    before = s["cart"].copy()
    answer = agent.respond(s, "make it two", agent.Plan(action="clarify"))
    assert (
        answer["kind"] == "clarify"
        and "Dosa" in answer["message"]
        and "Idli" in answer["message"]
    )
    assert s["cart"] == before and not s["preview"]
    assert agent.respond(s, "9")["kind"] == "clarify"
    assert agent.respond(s, reply, agent.Plan(action="recommend"))["kind"] == "preview"
    assert list(s["cart"].values()) == [2, 1] and not s["orders"]


def test_stale_edit_and_named_removal(http):
    s = dict(profile=c.Profile(budget=3000).model_dump(), cart={}, orders=[])
    for dish in ("dosa", "idli"):
        agent.respond(s, dish)
    assert agent.respond(s, "remove it")["kind"] == "clarify"
    c.add_to_cart(s, next(iter(s["cart"])))
    assert "pending_edit" not in s
    agent.respond(s, "remove dosa", agent.Plan(action="cart"))
    assert len(s["cart"]) == 1 and "Idli" in c.view_cart(s)["items"][0]["name"]


def test_swap_quantity_and_budget(http):
    s = dict(profile=c.Profile(budget=3000).model_dump(), cart={}, orders=[])
    agent.respond(s, "order 2 dosa")
    assert (
        agent.respond(
            s, "replace dosa with idli", agent.Plan(action="swap", quantity=1)
        )["kind"]
        == "preview"
    )
    assert list(s["cart"].values()) == [2]
    before = s["cart"].copy()
    agent.respond(s, "replace idli with 90 dosa")
    assert s["cart"] == before and not s["preview"]
    assert agent.respond(s, "replace idli with 3 dosa")["kind"] == "preview"
    assert list(s["cart"].values()) == [3]


def test_hinglish_replies(http):
    s = dict(profile=c.Profile().model_dump(), cart={}, orders=[])
    assert (
        "khaali"
        in agent.respond(s, "mera cart dikhao", agent.Plan(action="cart"))["message"]
    )
    assert (
        "nahi hai"
        in agent.respond(s, "mujhe pizza chahiye", agent.Plan(dish="pizza"))["message"]
    )
    assert "sasta" in agent.respond(s, "dosa 10 ke andar")["message"]
    result = agent.respond(s, "mujhe dosa chahiye")
    assert result["language"] == "hinglish" and "minute mein hogi" in result["message"]
    assert "rok diya" in agent.respond(s, "no")["message"]
    assert "Order kar doon" in agent.respond(s, "cart")["message"]
    assert "ho gaya" in agent.respond(s, "yes")["message"]
    assert "ho gaya" in agent.respond(s, "mera order kahan hai")["message"]
    assert agent.respond(s, "where is my order")["language"] == "english"


def test_alternative_and_budget(http):
    s = dict(profile=c.Profile(city="Delhi").model_dump(), cart={}, orders=[])
    assert agent.respond(s, "chicken biryani for two")["kind"] == "refusal"
    assert not s["cart"]
    assert agent.respond(s, "yes")["kind"] == "preview"
    assert not s["orders"]
    s = dict(profile=c.Profile().model_dump(), cart={}, orders=[])
    agent.respond(s, "spicy under 300")
    assert agent.respond(s, "make it 10")["kind"] == "refusal"
    assert c.view_cart(s)["total"] <= 300
    assert not s.get("preview")


def test_cloud_settings():
    from configure import settings

    url = "postgresql://postgres.demo:[YOUR-PASSWORD]@aws-0-test.pooler.supabase.com:5432/postgres"
    values = settings(
        "gsk_example", "https://demo.supabase.co/", "sb_publishable_test", url, "a@#:/"
    )
    assert "a%40%23%3A%2F@" in values["DATABASE_URL"]
    assert values["DATABASE_URL"].endswith("?sslmode=require")
    with pytest.raises(ValueError):
        settings(
            "gsk_example", "https://other.supabase.co", "sb_publishable_test", url, "x"
        )


def test_cloud_adapters(http, monkeypatch):
    import httpx

    monkeypatch.setenv("GROQ_API_KEY", "test")
    monkeypatch.setenv("SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")

    def post(url, headers, json, timeout):
        if "groq.com" in url:
            assert json["tools"][0]["function"]["name"] == "plan_meal"
            result = {
                "choices": [
                    {
                        "message": {
                            "tool_calls": [
                                {"function": {"arguments": '{"dish":"dosa"}'}}
                            ]
                        }
                    }
                ],
                "usage": {"total_tokens": 32},
            }
        else:
            assert headers["apikey"] == "sb_publishable_test"
            if url.endswith("signup"):
                result = {"id": "pending"}
            else:
                assert url.endswith("token?grant_type=password")
                result = {"user": {"id": "sample"}, "access_token": "test"}
        return httpx.Response(200, json=result, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx, "post", post)
    data = dict(email="test@example.org", password=c.token())
    assert "Verify" in http.post("/api/auth/signup", json=data).json()["detail"]
    token = http.post("/api/auth/login", json=data).json()["token"]
    result = http.post(
        "/api/chat",
        headers={"Authorization": "Bearer " + token},
        json={"text": "something tasty"},
    ).json()
    assert result["usage"]["total_tokens"] == 32 and "Dosa" in result["message"]


def test_verified_profile_persists(http, monkeypatch):
    import httpx

    monkeypatch.setenv("SUPABASE_URL", "https://demo.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    metadata = {}

    def post(url, headers, json, timeout):
        if url.endswith("signup"):
            metadata.update(json["data"])
            return httpx.Response(200, json={"id": "verified-profile"})
        return httpx.Response(
            200,
            json={
                "access_token": "ok",
                "user": {"id": "verified-profile", "user_metadata": metadata},
            },
        )

    monkeypatch.setattr(httpx, "post", post)
    data = dict(email="profile@example.org", password=c.token())
    result = http.post(
        "/api/auth/signup", json={**data, "profile": {"name": "Asha", "city": "Delhi"}}
    )
    assert result.json()["verify"] and "token" not in result.json()

    def login():
        token = http.post("/api/auth/login", json=data).json()["token"]
        return {"Authorization": "Bearer " + token}

    headers = login()
    state = http.get("/api/state", headers=headers).json()
    assert state["signed_in"] and state["contact"] == data["email"]
    profile = state["profile"]
    assert profile["name"] == "Asha" and profile["city"] == "Delhi"
    profile.update(name="Asha Rao", address="Sector 12", lat=28.6, lng=77.2, diet="veg")
    assert http.put("/api/profile", headers=headers, json=profile).is_success
    assert http.post("/api/logout", headers=headers).is_success
    assert http.get("/api/state", headers=headers).status_code == 401
    assert http.get("/api/state", headers=login()).json()["profile"] == profile
