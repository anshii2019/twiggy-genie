"""Natural language planner with optional Groq function calling and deterministic checkout."""

import os
import re
from copy import deepcopy
from typing import Literal

import httpx
from pydantic import BaseModel, Field

import commerce as c

APPROVE = {
    "yes",
    "confirm",
    "yes please",
    "place order",
    "confirm order",
    "haan",
    "haan karo",
    "yes confirm",
    "confirm again",
}
DECLINE = {"no", "nahi", "no thanks"}


class Plan(BaseModel):
    dish: str = Field(
        "",
        description="Short English menu keyword, e.g. biryani, dosa, paneer, dessert. Empty for general requests.",
    )
    quantity: int = Field(1, ge=1, le=100)
    max_total: int | None = None
    max_minutes: int | None = None
    spice: Literal["any", "hot", "mild"] = "any"
    action: Literal["recommend", "clarify", "swap", "quantity", "track", "cart"] = (
        "recommend"
    )
    avoid: list[str] = []
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] | None = None


def groq(text, history):
    key = os.getenv("GROQ_API_KEY")
    if not key:
        return Plan(), {}
    fn = dict(
        name="plan_meal",
        description="Interpret a food request without placing an order.",
        parameters=Plan.model_json_schema(),
    )
    try:

        def request(messages):
            return httpx.post(
                "https://api.groq.com/openai/v1/chat/completions",
                timeout=10,
                headers={"Authorization": "Bearer " + key},
                json=dict(
                    model=os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
                    messages=messages,
                    tools=[dict(type="function", function=fn)],
                    tool_choice={"type": "function", "function": {"name": "plan_meal"}},
                    temperature=0,
                ),
            )

        messages = [
            {
                "role": "system",
                "content": "Parse English/Hinglish food orders. Use only explicit constraints. Set dish only for specific named dishes or dessert. Leave dish empty for diets, meals and cuisines. Recommend when a preference or budget is given. Clarify vague requests. Never assume approval.",
            },
            *history,
            {"role": "user", "content": text},
        ]
        response = request(messages)
        if (
            response.status_code == 400
            and response.json().get("error", {}).get("code") == "tool_use_failed"
        ):
            messages[0]["content"] = (
                "Always call plan_meal. Never write prose. When information is missing, call plan_meal with action='clarify' and dish=''."
            )
            response = request(messages)
        r = response.raise_for_status().json()
        return Plan.model_validate_json(
            r["choices"][0]["message"]["tool_calls"][0]["function"]["arguments"]
        ), r["usage"]
    except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError):
        return Plan(), {"fallback": True}


def use_hinglish(text, history):
    if re.search(r"\b(in english|english mein|english me|english only)\b", text):
        return False
    if re.search(
        r"[\u0900-\u097f]|\b(hinglish|hindi|mujhe|muje|mujko|mujhko|mere|mera|meri|mje|mjhe|mujhey|"
        r"chahiye|chahie|chahiyeh|chiye|chaiye|chahiy[e]?|kuch|kch|koi|kro|karo|kar|kr|kardo|krdo|"
        r"dikhao|dikha|batao|btao|bata|bina|haan|han|nahi|nhi|mat|hatao|hata|lagao|lao|bhejo|"
        r"teekha|tikha|meetha|manga|mangwao|bhai|khana|khaana|bhookh|bhuk|do plate|ek|teen|"
        r"kya|ky|kaisa|kaise|kahan|kaha|kab|kitna|kitne|hai|hain|hoga|ho|gaya|gya|"
        r"ka|ki|ke|ko|se|bhi|aur|ya|mein|mai|andar|kam|sasta|sasti|accha|acha|achha|wala|wali|"
        r"rupe|rupaye|rupees mein|de do|dedo|h|bta|dikhaao)\b",
        text,
    ):
        return True
    # Keep short follow-ups like "yes", "cart" and dish names in context.
    if re.search(
        r"\b(i|my|show|find|please|want|would|what|where|can|give|suggest|under|within|instead|for|with|the|something|make it)\b",
        text,
    ):
        return False
    return bool(history and history[-1].get("language") == "hinglish")


EDIT = re.compile(
    r"\b(swap|replace|remove|delete|make it|instead|less spicy|hatao|hata do|quantity|make .+? (?:two|three|four|\d+))\b"
)
SPLIT_SWAP = re.compile(r"\b(?:with|for|to)\b")
NUMBERS = {"one": 1, "two": 2, "three": 3, "four": 4, "do": 2, "teen": 3, "ek": 1}


def source_and_replacement(text):
    if "instead of" in text:
        replacement, source = text.split("instead of", 1)
        return source, replacement
    parts = SPLIT_SWAP.split(text, 1)
    if len(parts) == 2 and re.search(r"\b(swap|replace)\b", text):
        return parts
    if "instead" in text:
        return "", text
    return text, ""


def item_words(text):
    return {word.removesuffix("s") for word in re.findall("[a-z]+", text.lower())}


def match_items(source, items):
    # Only a genuinely unnamed edit can default to the sole cart line.
    filler = (
        "remove delete swap replace make set change quantity of to from my cart "
        "the a an please it this that item dish one two three four do teen ek "
        "portion plate serving less spicy something instead mild kam teekha "
        "mera meri mere se ko hata hatao kar karo krdo kardo isko iski usko"
    ).split()
    words = item_words(source) - item_words(" ".join(filler))
    return [d for d in items if words <= item_words(d["name"])]


def respond(s, text, plan=None, usage=None):
    snapshot = deepcopy(s)
    plan = plan or Plan()
    p = s["profile"]
    t = text.lower().strip().rstrip("!.?")
    hindi = use_hinglish(t, s.get("history", []))
    language = "hinglish" if hindi else "english"
    for a, b in {
        "बिरयानी": "biryani",
        "पनीर": "paneer",
        "डोसा": "dosa",
        "तीखा": "spicy",
        "मीठा": "dessert",
        "चिकन": "chicken",
        "दो": "two",
        "हाँ": "haan",
        "शाकाहारी": "veg",
        "रुपये से कम": "ke andar",
    }.items():
        t = t.replace(a, b)
    trace = []

    def call(name, **kw):
        trace.append(name)
        return c.TOOLS[name](s, **kw)

    def finish(message, kind="reply", **extra):
        out = dict(
            message=message,
            kind=kind,
            tools=trace,
            usage=usage or {},
            language=language,
            **extra,
        )
        s["history"] = (
            s.get("history", [])
            + [
                dict(role="user", content=text),
                dict(role="assistant", content=message, tools=trace, language=language),
            ]
        )[-60:]
        return out

    def ask():
        return finish(
            "Kya khana hai? Dish ya budget batao."
            if hindi
            else "What would you like to eat? Tell me a dish, cuisine or budget.",
            "clarify",
        )

    def review():
        a = call("preview_order")
        names = ", ".join(f"{d['quantity']} × {d['name']}" for d in a["items"])
        if hindi:
            warning = (
                " ₹2,000 se zyada hai, isliye do baar confirm karna hoga."
                if a["extra"]
                else ""
            )
            return finish(
                f"Cart mein {names} hai. Total ₹{a['total']} hai. "
                f"{a['address']}, {a['city']} mein delivery lagbhag {a['eta']} minute mein hogi."
                f"{warning} Order kar doon?",
                "preview",
            )
        warning = " Above ₹2,000. I’ll ask twice." if a["extra"] else ""
        return finish(
            f"{names} · ₹{a['total']} · {a['eta']} min. {a['address']}, {a['city']}.{warning} "
            + "Place this order?",
            "preview",
        )

    try:
        pending = s.pop("pending_edit", None)
        selected = None
        if pending and pending["cart"] == s["cart"] and t not in APPROVE | DECLINE:
            ids = pending["ids"]
            if t.isdecimal() and len(t) <= 4 and 1 <= int(t) <= len(ids):
                selected = ids[int(t) - 1]
            elif item_words(t) and not EDIT.search(t):
                matches = [
                    k for k in ids if item_words(t) <= item_words(c.D[k]["name"])
                ]
                if len(matches) == 1:
                    selected = matches[0]
            if not selected and (
                t.isdecimal()
                or (
                    not EDIT.search(t)
                    and any(item_words(t) <= item_words(c.D[k]["name"]) for k in ids)
                )
            ):
                s["pending_edit"] = pending
                return finish(
                    "List se ek number batao?"
                    if hindi
                    else "Which number from the list?",
                    "clarify",
                )
            if selected:
                t = pending["request"]
                plan = Plan.model_validate(pending["plan"])
        offer = s.pop("offer", None)
        if t in APPROVE:
            a = s.get("preview")
            if offer and not a and s["cart"] == offer["cart"]:
                s["filters"] = offer["filters"]
                call(
                    "add_to_cart", dish_id=offer["dish_id"], quantity=offer["quantity"]
                )
                return review()
            if not a:
                return review() if s["cart"] else ask()
            o = call(
                "place_order",
                confirmation_id=a["confirmation_id"],
                confirm_high_value=True,
            )
            if o.get("requires_second_confirmation"):
                return finish(
                    f"Total ₹{o['total']} hai, jo ₹2,000 se zyada hai. Order ke liye dobara confirm karoge?"
                    if hindi
                    else f"₹{o['total']} exceeds ₹2,000. Confirm again to proceed?",
                    "second",
                )
            return finish(
                ("Order ho gaya! " if hindi else "Order placed! ")
                + o["order_id"]
                + " · "
                + str(o["eta"])
                + " min",
                "placed",
            )
        if t in DECLINE:
            s["preview"] = None
            return finish(
                "Theek hai, order rok diya. Cart save hai."
                if hindi
                else "Order paused. Your cart is saved."
            )
        s["preview"] = None
        if EDIT.search(t) and s["cart"] and plan.action in ("clarify", "cart", "track"):
            plan = plan.model_copy(update={"action": "recommend"})
        if re.match(r"^(order|add|get me)\s+\d+\s+[a-z]", t):
            plan = plan.model_copy(update={"action": "recommend"})
        if plan.action == "clarify":
            return ask()
        if (
            re.search(r"\b(track|status|where|cancel|kahan)\b", t)
            or plan.action == "track"
        ):
            if not s["orders"]:
                return finish(
                    "Abhi tak aapne koi order nahi kiya hai."
                    if hindi
                    else "You have no orders yet."
                )
            oid = next(
                (o["order_id"] for o in s["orders"] if o["order_id"].lower() in t),
                s["orders"][0]["order_id"],
            )
            o = call(
                "cancel_order"
                if t in ("cancel order", "cancel my order", "cancel " + oid.lower())
                else "track_order",
                order_id=oid,
            )
            if hindi:
                stage = {
                    "PLACED": "Order place ho gaya hai.",
                    "ACCEPTED": "Restaurant ne order accept kar liya hai.",
                    "PREPARING": "Khana ban raha hai.",
                    "OUT_FOR_DELIVERY": "Order raste mein hai.",
                    "DELIVERED": "Order deliver ho gaya hai.",
                    "CANCELLED": "Order cancel ho gaya hai.",
                }
                return finish(f"{oid} · " + stage[o["status"]])
            return finish(f"{oid} · " + o["status"].replace("_", " ").title())
        if t in ("cart", "view cart", "checkout", "preview order", "show cart") or (
            plan.action == "cart" and not plan.dish
        ):
            return review()
        if "usual" in t or "reorder" in t:
            last = next((o for o in s["orders"] if not o.get("cancelled")), None)
            if not last:
                return ask()
            backup = s["cart"].copy()
            try:
                for d in last["items"]:
                    call("add_to_cart", dish_id=d["id"], quantity=d["quantity"])
            except c.Rule:
                s["cart"] = backup
                raise
            return review()
        q = re.search(
            r"(?:order |make it |for |^|add |quantity |mujhe )(\d{1,2}|one|two|three|four|do|teen)\b",
            t,
        )
        n = (
            {"one": 1, "two": 2, "three": 3, "four": 4, "do": 2, "teen": 3}.get(
                q[1], int(q[1]) if q and q[1].isdigit() else plan.quantity
            )
            if q
            else plan.quantity
        )
        edit = EDIT.search(t)
        remove = bool(re.search(r"\b(remove|delete|hatao|hata do)\b", t))
        swap = (
            not remove
            and (
                plan.action == "swap"
                or any(k in t for k in ("swap", "replace", "instead", "less spicy"))
            )
            and not ("make it" in t and q)
        )
        source, replacement = source_and_replacement(t) if swap else (t, "")
        target = None
        if edit or plan.action in ("swap", "quantity"):
            cart = call("view_cart")
            if not cart["items"] and "less spicy" not in t:
                return ask()
            if cart["items"]:
                items = cart["items"]
                matches = (
                    [d for d in items if d["id"] == selected]
                    if selected
                    else match_items(source, items)
                )
                if not matches:
                    return finish(
                        "Ye item cart mein nahi mila. Kaunsi dish badalni hai?"
                        if hindi
                        else "I couldn't find that item in your cart. Which dish did you mean?",
                        "clarify",
                    )
                if len(matches) > 1:
                    ids = [d["id"] for d in matches]
                    s["pending_edit"] = dict(
                        ids=ids,
                        cart=s["cart"].copy(),
                        request=t,
                        plan=plan.model_dump(),
                    )
                    choices = " · ".join(
                        f"{i}. {d['name']} ({d['restaurant']})"
                        for i, d in enumerate(matches, 1)
                    )
                    return finish(
                        (
                            "Kaunsi dish? Naam ya number batao. "
                            if hindi
                            else "Which dish? Reply with its name or number. "
                        )
                        + choices,
                        "clarify",
                    )
                target = matches[0]
                if swap:
                    amount = re.match(
                        r"\s*(\d{1,3}|one|two|three|four|teen|ek|do)\b", replacement
                    )
                    n = (
                        (int(amount[1]) if amount[1].isdigit() else NUMBERS[amount[1]])
                        if amount
                        else target["quantity"]
                    )
                    if not replacement.strip() and not re.search(
                        r"\b(mild|less spicy|kam teekha)\b", t
                    ):
                        return finish(
                            "Iski jagah kya chahiye?"
                            if hindi
                            else "What should I replace it with?",
                            "clarify",
                        )
                if not swap:
                    amount = re.search(
                        r"\b(\d{1,3}|one|two|three|four|teen|ek|do)\b", t
                    )
                    if remove:
                        n = 0
                    elif amount:
                        n = (
                            int(amount[1])
                            if amount[1].isdigit()
                            else NUMBERS[amount[1]]
                        )
                    elif not q and plan.action != "quantity":
                        return ask()
                    cap = s.get("filters", {}).get("limit", p["budget"])
                    total = cart["total"] + (n - target["quantity"]) * target["price"]
                    c.require(
                        total <= cap,
                        f"Total ₹{total} ho raha hai, budget ₹{cap} hai. Quantity kam karein?"
                        if hindi
                        else f"₹{total} exceeds your ₹{cap} limit. Choose fewer portions?",
                    )
                    call("add_to_cart", dish_id=target["id"], quantity=n, replace=True)
                    return (
                        review()
                        if s["cart"]
                        else finish(
                            "Item hata diya. Ab cart khaali hai."
                            if hindi
                            else "Removed. Your cart is empty."
                        )
                    )
        budget = re.search(
            r"(?:under|below|within|budget|upto|up to|less than|₹|rs\.?)\s*₹?\s*(\d+)|(\d+)\s*(?:ke andar|se kam|rupees|rs\b)",
            t,
        )
        mins = re.search(r"(\d+)\s*min", t)
        previous = s.get("filters", {}) if s["cart"] else {}
        limit = (
            int(budget[1] or budget[2])
            if budget
            else plan.max_total or previous.get("limit", p["budget"])
        )
        minutes = int(mins[1]) if mins else plan.max_minutes or previous.get("minutes")
        local = dict(p, allergens=p["allergens"] + plan.avoid)
        for a in (
            "peanut",
            "soy",
            "dairy",
            "gluten",
            "shellfish",
            "egg",
            "tree_nut",
            "milk",
            "nut",
        ):
            if re.search(
                r"(?:no |without |bina |allergic to |avoid )"
                + a
                + r"s?\b|\b"
                + a
                + r"s?(?:[- ]free| ke bina| allergy)",
                t,
            ):
                local["allergens"].append(a)
        if "jain" in t:
            local["diet"] = "jain"
        elif re.search(r"\b(veg|vegetarian)\b", t) and "non veg" not in t:
            local["diet"] = "veg"
        elif plan.diet:
            local["diet"] = plan.diet
        if previous.get("profile"):
            local["allergens"] = list(
                set(previous["profile"]["allergens"] + local["allergens"])
            )
            if local["diet"] == p["diet"]:
                local["diet"] = previous["profile"]["diet"]
        for d_id in s["cart"]:
            if target and d_id == target["id"]:
                continue
            c.require(
                c.safe(local, c.D[d_id]),
                "Cart ka ek item in preferences se match nahi karta. Pehle use hata dein."
                if hindi
                else "An existing cart item conflicts with these preferences. Remove it first.",
            )
        mild = (
            any(x in t for x in ("mild", "less spicy", "not spicy", "kam teekha"))
            or plan.spice == "mild"
        )
        hot = not mild and (
            any(x in t for x in ("spicy", "teekha", "tikha")) or plan.spice == "hot"
        )
        phrase = replacement if target and swap else t
        words = "paneer chicken biryani prawn curry dosa idli thali rice salad noodles manchurian kathi brownie jamun paratha mutton crab fish chaat chole pav chikki khichdi upma makhani rasmalai puri sambar vada bhaji rogan quinoa dabeli sprouts custard".split()
        keys = [w for w in words if re.search(r"\b" + w + "s?\\b", phrase)]
        if "egg fried" in phrase:
            keys = ["egg", "fried", "rice"]
        if "egg biryani" in phrase:
            keys = ["egg", "biryani"]
        dessert = (
            any(k in phrase for k in ("dessert", "sweet", "meetha", "mithai"))
            or plan.dish == "dessert"
        )
        cuisine = next(
            (
                r["cuisine"]
                for r in c.R.values()
                if r["cuisine"].lower() in phrase and r["cuisine"] != "Biryani"
            ),
            "",
        )
        restaurant = next((r for r in c.R.values() if r["name"].lower() in t), None)
        if "from " in t and re.search(r"from [a-z ]+ \d+", t) and not restaurant:
            return finish(
                "Ye restaurant nahi mila. Kaunsa doosra restaurant dekhein?"
                if hindi
                else "I couldn't find that restaurant. Which other restaurant should I try?",
                "clarify",
            )
        if (
            not keys
            and not (cuisine or restaurant or dessert or hot or mild)
            and plan.dish
        ):
            keys = [
                w
                for w in plan.dish.lower().split()
                if w
                not in {
                    "food",
                    "vegetarian",
                    "veg",
                    "jain",
                    "meal",
                    "lunch",
                    "dinner",
                    "breakfast",
                    "light",
                    "gluten",
                    "free",
                    "healthy",
                }
            ]
        if not (
            keys
            or cuisine
            or restaurant
            or dessert
            or hot
            or mild
            or budget
            or minutes
            or re.search(
                r"\b(veg|jain|lunch|breakfast|dinner|healthy|light|recommend|surprise|snack|khana)\b",
                t,
            )
        ):
            return ask()
        if any(x in t for x in ("pizza", "burger", "momos", "sushi")):
            return finish(
                "Ye item menu mein nahi hai. Dosa, biryani ya noodles try karoge?"
                if hindi
                else "That item isn't on the menu. Try dosa, biryani or noodles.",
                "refusal",
            )
        if (
            set(keys) & {"prawn", "crab"}
            and "shellfish" in local["allergens"]
            or "egg" in keys
            and "egg" in local["allergens"]
        ):
            return finish(
                "Aapki allergy ki wajah se ye dish safe nahi hai. Koi aur dish dekhein?"
                if hindi
                else "That dish conflicts with your allergy. Shall I find a different meal?",
                "refusal",
            )
        rs = call("search_restaurants", query=keys[0] if keys else "", cuisine=cuisine)[
            "restaurants"
        ]
        options = []
        for r in rs:
            if restaurant and restaurant != r:
                continue
            for d in call("get_menu", restaurant_id=r["id"], max_eta=minutes)["dishes"]:
                if not c.safe(local, d) or not all(
                    k in d["name"].lower() for k in keys
                ):
                    continue
                if target and target["id"] == d["id"]:
                    continue
                if dessert and not re.search(
                    "Jamun|Brownie|Custard|Chikki|Rasmalai", d["name"]
                ):
                    continue
                if mild and d["spice_level"] > 2 or hot and d["spice_level"] < 4:
                    continue
                options.append(d)
        remaining = (
            min(limit, p["budget"])
            - c.view_cart(s)["total"]
            + (target["price"] * target["quantity"] if target else 0)
        )
        fits = [d for d in options if d["price"] * n <= remaining]
        if not fits:
            if options:
                cost = min(d["price"] for d in options) * n
                if cost > 2000:
                    return finish(
                        f"₹{cost} aapke budget aur ₹2,000 se zyada hai. Profile mein budget badha kar do baar confirm karein, ya quantity kam karein?"
                        if hindi
                        else f"₹{cost} is above ₹2,000 and over budget. Raise your budget in Profile and confirm twice, or reduce quantity?",
                        "large",
                    )
                return finish(
                    f"Sabse sasta option ₹{cost} ka hai. Koi aur dish dekhein ya quantity kam karein?"
                    if hindi
                    else f"The cheapest match costs ₹{cost}. Would you like a lower-priced alternative or fewer portions?",
                    "refusal",
                )
            if n > 1 and keys:
                prices = [
                    d["price"] * n
                    for d in c.D.values()
                    if c.safe(local, d) and all(k in d["name"].lower() for k in keys)
                ]
                if prices and max(prices) > 2000:
                    return finish(
                        "Yahan ye option nahi mila. Itni quantity ₹2,000 se upar ja sakti hai, jiske liye do baar confirm karna hoga. Quantity kam karein?"
                        if hindi
                        else "No local match. That quantity can exceed ₹2,000 and would require two confirmations. Would you like a smaller alternative?",
                        "large",
                    )
            wanted = " ".join(keys) or ("dessert" if dessert else cuisine or "meal")
            if target:
                return finish(
                    "Sahi replacement nahi mila. Cart wahi hai. Koi aur dish try karein?"
                    if hindi
                    else "No suitable replacement found. Your cart is unchanged. Try another dish?",
                    "refusal",
                )
            alternative = max(
                (
                    d
                    for d in c.D.values()
                    if c.R[d["restaurant_id"]]["city"] == p["city"]
                    and c.R[d["restaurant_id"]]["is_open"]
                    and c.safe(p, d)
                    and c.safe(local, d)
                    and (not mild or d["spice_level"] <= 2)
                    and (not hot or d["spice_level"] >= 4)
                    and (
                        not dessert
                        or re.search("Jamun|Brownie|Custard|Chikki|Rasmalai", d["name"])
                    )
                    and d["price"] * n <= remaining
                    and (not minutes or c.eta(p, d) <= minutes)
                ),
                key=lambda x: (
                    len(set(keys) & item_words(x["name"])),
                    x["rating"],
                    -x["price"],
                ),
                default=None,
            )
            suggestion = (
                f"Would you consider {alternative['name']} at ₹{alternative['price']} each instead?"
                if alternative
                else "Would you like to change the request?"
            )
            if hindi:
                suggestion = (
                    f"{alternative['name']} ₹{alternative['price']} per plate hai. Ye try karoge?"
                    if alternative
                    else "Koi aur dish dekhein?"
                )
            if alternative and not target:
                s["offer"] = dict(
                    dish_id=alternative["id"],
                    quantity=n,
                    cart=s["cart"].copy(),
                    filters=dict(limit=limit, minutes=minutes, profile=local),
                )
            return finish(
                (
                    f"{p['city']} mein aapki pasand ke hisaab se {wanted} nahi mila. "
                    if hindi
                    else f"No matching {wanted} in {p['city']} for your preferences. "
                )
                + suggestion,
                "refusal",
            )
        d = max(fits, key=lambda d: (d["rating"], -d["eta"], -d["price"]))
        if target:
            call("add_to_cart", dish_id=target["id"], quantity=0, replace=True)
        call("add_to_cart", dish_id=d["id"], quantity=n)
        s["filters"] = dict(limit=limit, minutes=minutes, profile=local)
        return review()
    except c.Rule as e:
        s.update(snapshot, preview=None)
        s.pop("pending_edit", None)
        s.pop("offer", None)
        message = str(e)
        if hindi:
            message = {
                "Your cart is empty.": "Abhi cart khaali hai. Kya add karein?",
                "Preview expired or invalid. Review your cart again.": "Preview expire ho gaya hai. Cart dobara check karein.",
                "Cart changed. Review again.": "Cart badal gaya hai. Dobara check karein.",
                "Explicit second confirmation required.": "Order ke liye dobara confirm karein.",
                "Order not found.": "Ye order nahi mila.",
                "Cancellation is only available before preparation.": "Khana banna shuru hone ke baad order cancel nahi ho sakta.",
                "Restaurant closed or outside your city.": "Restaurant band hai ya aapke shehar se bahar hai.",
                "Dish conflicts with your diet or allergies.": "Ye dish aapki diet ya allergy ke liye theek nahi hai.",
                "Dish conflicts with the current meal preferences.": "Ye dish aapki preferences se match nahi karti.",
                "This exceeds your delivery time limit.": "Delivery mein aapke bataye time se zyada waqt lagega.",
                "Maximum 100 per item.": "Ek item ki maximum quantity 100 hai.",
                "Invalid dish or quantity.": "Dish ya quantity dobara check karein.",
            }.get(message, message)
            if "exceeds" in message and "budget" in message:
                message = f"Total {message.split()[0]} budget se zyada hai. Quantity kam karein?"
        return finish(message, "refusal")
