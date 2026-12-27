"use client";
import { useState, useEffect, useRef } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  ShoppingBag,
  MapPin,
  ChevronDown,
  Mic,
  LogOut,
  Users,
  Plus,
  Minus,
  Search,
  Star,
  Clock3,
  Volume2,
  VolumeX,
  Check,
  Utensils,
  ReceiptText,
  MessageCircle,
  SlidersHorizontal,
  Flame,
  Leaf,
  RotateCcw,
  UserRound,
  Sparkles,
  ChevronRight,
  ShieldCheck,
  AudioLines,
  Copy,
} from "lucide-react";
import { Genie, Button, Modal, Bag } from "./ui";
import { VoiceTurns } from "./voice";
type Dish = {
  id: string;
  name: string;
  price: number;
  eta: number;
  restaurant: string;
  veg_type: string;
  allergens: string[];
  quantity: number;
  rating: number;
  spice_level: number;
};
type Profile = {
  name: string;
  city: string;
  diet: string;
  budget: number;
  allergens: string[];
  address: string;
  lat?: number;
  lng?: number;
};
type Cart = { items: Dish[]; total: number; eta: number };
type Order = Cart & {
  order_id: string;
  status: string;
  created: number;
  address: string;
};
type Message = { role: string; content: string; tools?: string[] };
type State = {
  contact?: string;
  signed_in?: boolean;
  profile: Profile;
  history: Message[];
  catalog: Dish[];
  cart: Cart;
  orders: Order[];
  share?: string;
  preview?: { confirmation_id: string; extra: boolean; expires: number };
};
import { Delivery, cities } from "./delivery";
const categories = [
  "All",
  "Biryani",
  "Paneer",
  "Dosa",
  "Noodles",
  "Chicken",
  "Desserts",
  "Chaat",
];
const meals = [
  ["Biryani", 1],
  ["Paneer", 0],
  ["Masala dosa", 2],
  ["Desserts", 6],
] as const;
function Picture({ index }: { index: number }) {
  return (
    <span
      className="picture"
      style={{
        backgroundPosition:
          (index % 3) * 50 + "% " + Math.floor(index / 3) * 50 + "%",
      }}
    />
  );
}
function Trace({ tools }: { tools?: string[] }) {
  return tools?.length ? (
    <details>
      <summary>
        <span className="inline-flex items-center gap-1">
          <Check size={14} />
          {tools.length} tool calls
        </span>
      </summary>
      {Array.from(new Set(tools)).map((x) => (
        <div key={x}>
          {x} × {tools.filter((y) => y === x).length}
        </div>
      ))}
    </details>
  ) : null;
}
export default function Home() {
  const [s, set] = useState<State>(),
    [tab, go] = useState("Genie"),
    [emailHint, hint] = useState(""),
    [modal, setModal] = useState(""),
    [input, type] = useState(""),
    [busy, wait] = useState(false),
    [error, warn] = useState(""),
    [voice, speak] = useState(false),
    [listening, listen] = useState(false),
    [group, join] = useState(""),
    [pending, stream] = useState<Message[]>([]),
    [search, find] = useState(""),
    [category, pick] = useState("All"),
    [veg, toggle] = useState(false),
    [logged, login] = useState(false),
    [copied, copy] = useState(false),
    [hour, tick] = useState(12);
  const end = useRef<HTMLDivElement>(null),
    turns = useRef(new VoiceTurns()),
    recognition = useRef<any>(null),
    started = useRef(false),
    key = useRef(""),
    link = useRef(""),
    lock = useRef(false);
  function show(value: string) {
    warn("");
    setModal(value);
  }
  async function api(
    path: string,
    body?: unknown,
    method = body ? "POST" : "GET",
  ) {
    const request = () =>
      fetch("/api/" + path, {
        method,
        headers: {
          "Content-Type": "application/json",
          Authorization: "Bearer " + key.current,
        },
        body: body ? JSON.stringify(body) : undefined,
      });
    let r = await request();
    // Recover read-only requests after a free instance wakes. Never replay checkout.
    if (method === "GET") {
      for (const delay of [1500, 3000, 6000]) {
        if (![502, 503, 504].includes(r.status)) break;
        await new Promise((resolve) => setTimeout(resolve, delay));
        r = await request();
      }
    }
    if (!r.ok) {
      const e = await r
        .json()
        .catch(() => ({
          detail:
            "Service temporarily unavailable. Please retry after a moment.",
        }));
      if (r.status === 401) {
        localStorage.removeItem("twiggy");
        localStorage.removeItem("signed");
      }
      throw Error(
        typeof e.detail === "string"
          ? e.detail
          : e.detail?.[0]?.msg || "Please review the form.",
      );
    }
    return path.includes("stream=true") ? r : r.json();
  }
  async function refresh(initial?: State) {
    const state: State = initial ?? (await api("state" + link.current));
    if (
      state.signed_in &&
      (state.profile.name === "Guest" || !state.profile.name.trim())
    ) {
      state.profile.name = state.contact?.split("@")[0].slice(0, 60) || "";
    }
    login(!!state.signed_in);
    set(state);
  }
  async function run(fn: () => Promise<void>, reload = true) {
    if (lock.current) return;
    lock.current = true;
    wait(true);
    warn("");
    try {
      await fn();
      if (reload) await refresh();
    } catch (e) {
      warn((e as Error).message);
    } finally {
      lock.current = false;
      wait(false);
      stream([]);
    }
  }
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const id = new URLSearchParams(location.search).get("group");
    const callback = new URLSearchParams(location.hash.slice(1));
    if (!id && callback.has("access_token")) {
      window.history.replaceState(
        null,
        "",
        location.pathname + location.search,
      );
      show("Sign in");
    }
    if (id) {
      link.current = "?share=" + encodeURIComponent(id);
      join(id);
      go("Explore");
    }
    tick(
      Number(
        new Intl.DateTimeFormat("en-GB", {
          hour: "2-digit",
          timeZone: "Asia/Kolkata",
        }).format(new Date()),
      ),
    );
    run(async () => {
      key.current = localStorage.getItem("twiggy") || "";
      if (key.current) {
        try {
          await refresh();
          return;
        } catch (err) {
          if (localStorage.getItem("twiggy")) throw err;
        }
      }
      key.current = (await api("eval/token", {})).token;
      localStorage.twiggy = key.current;
      await refresh();
    }, false);
  }, []);
  useEffect(() => {
    if (
      !s ||
      !(
        s.share ||
        group ||
        s.orders.some((o) => !["DELIVERED", "CANCELLED"].includes(o.status))
      )
    )
      return;
    const id = setInterval(() => {
      if (!lock.current) refresh().catch((e) => warn(e.message));
    }, 5000);
    return () => clearInterval(id);
  }, [s, group]);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [pending, s?.history.length, tab]);
  const p = s?.profile,
    cart = s?.cart,
    count = cart?.items.reduce((v, x) => v + x.quantity, 0) || 0;
  const meal =
    hour < 11
      ? "breakfast"
      : hour < 16
        ? "lunch"
        : hour < 19
          ? "snack"
          : "dinner";
  const preferred =
    meal === "breakfast"
      ? "Dosa"
      : meal === "snack"
        ? "Chaat"
        : meal === "lunch"
          ? "Thali"
          : "Biryani";
  const suggestion =
    [preferred, "Dosa", "Chaat", "Paneer", "Rice", "Salad", "Chicken"].find(
      (name) =>
        s?.catalog.some(
          (d) => d.name.includes(name) && d.price <= (p?.budget || 500),
        ),
    ) || "Surprise";
  function send(text: string) {
    if (!text.trim() || busy || group) return;
    const turn = turns.current.interrupt();
    recognition.current?.abort();
    type("");
    go("Genie");
    show("");
    run(async () => {
      const user = { role: "user", content: text },
        bot = { role: "assistant", content: "", tools: [] as string[] };
      stream([user, bot]);
      const r: Response = await api("chat?stream=true", { text });
      const reader = r.body!.pipeThrough(new TextDecoderStream()).getReader();
      let buf = "",
        hinglish = false;
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        const lines = (buf + chunk.value).split("\n");
        buf = lines.pop()!;
        for (const line of lines) {
          const event = JSON.parse(line);
          if (event.language === "hinglish") hinglish = true;
          if (event.word) bot.content += event.word;
          if (event.tool) bot.tools.push(event.tool);
        }
        stream([user, { ...bot }]);
      }
      if (voice) turns.current.reply(turn, bot.content, hinglish);
    });
  }
  function dictate() {
    turns.current.interrupt();
    if (recognition.current) {
      recognition.current.stop();
      return;
    }
    warn("");
    const Speech =
      (window as any).SpeechRecognition ||
      (window as any).webkitSpeechRecognition;
    if (!Speech)
      return warn(
        "Voice input needs a browser with speech recognition, such as Chrome.",
      );
    const a = new Speech();
    a.lang = "en-IN";
    a.onresult = (e: any) => type(e.results[0][0].transcript);
    a.onerror = (e: any) => {
      if (e.error !== "aborted") warn("Check microphone access and try again.");
    };
    a.onend = () => {
      recognition.current = null;
      listen(false);
    };
    try {
      a.start();
      recognition.current = a;
      listen(true);
    } catch {
      warn("Could not start the microphone. Please try again.");
    }
  }
  function add(d: Dish, n?: number) {
    run(async () => {
      await api("tools/add_to_cart" + link.current, {
        dish_id: d.id,
        quantity: n ?? 1,
        replace: n !== undefined,
      });
    });
  }
  function explore(q: string) {
    find("");
    pick(q);
    go("Explore");
    show("");
  }
  async function logout() {
    if (lock.current) return;
    lock.current = true;
    wait(true);
    turns.current.interrupt();
    recognition.current?.abort();
    try {
      await api("logout", {});
      localStorage.removeItem("twiggy");
      localStorage.removeItem("signed");
      location.reload();
    } catch (e) {
      lock.current = false;
      wait(false);
      warn((e as Error).message);
    }
  }
  function auth(
    mode: string,
    email: string,
    password: string,
    profile?: Partial<Profile>,
  ) {
    run(async () => {
      const result = await api("auth/" + mode, { email, password, profile });
      if (result.verify) {
        hint(email);
        show("Check your email");
        return;
      }
      key.current = result.token;
      localStorage.twiggy = result.token;
      hint("");
      const next = await api("state");
      const incomplete =
        next.profile.name === "Guest" || !next.profile.name.trim();
      await refresh(next);
      show(incomplete || mode === "signup" ? "Profile" : "");
      if (!incomplete && mode !== "signup")
        warn("Signed in as " + next.profile.name);
      go("Genie");
    }, false);
  }
  const toast = error && (
    <button className="toast" onClick={() => warn("")}>
      {error} ×
    </button>
  );
  if (!s || !p || !cart)
    return (
      <main className="h-screen flex flex-col gap-5 items-center justify-center">
        <Genie size={84} />
        {error ? (
          <>
            {error}
            <a href="/">Return to Twiggy</a>
          </>
        ) : (
          "Preparing your menu…"
        )}
      </main>
    );
  function saveProfile(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const f = new FormData(e.currentTarget);
    if (!f.has("city")) return warn("Wait for location detection to finish.");
    const address =
      String(f.get("address") || "").trim() ||
      (f.get("lat") ? "Current location" : "City centre");
    const next = {
      ...p,
      ...Object.fromEntries(f),
      address,
      lat: f.get("lat") || null,
      lng: f.get("lng") || null,
      allergens: modal === "Profile" ? f.getAll("allergens") : p!.allergens,
    };
    if (modal === "Profile") {
      const name = String(f.get("name") || "").trim();
      if (logged && !name) return warn("Enter your name.");
      next.name = name || "Guest";
    }
    if (next.city !== p!.city && count)
      return warn(
        "Your cart contains items from " +
          p!.city +
          ". Empty the cart before changing city.",
      );
    run(async () => {
      await api("profile", next, "PUT");
      show("");
      warn(modal === "Profile" ? "Profile saved" : "Location saved");
    });
  }
  const preview =
    s.preview && s.preview.expires * 1000 > Date.now() ? s.preview : undefined;
  const bag = (
    <div className="bag">
      <div className="sectionTitle">
        <ShoppingBag size={21} />
        <h2>{group ? "Group cart" : "Your cart"}</h2>
        <b className="counter">{count}</b>
      </div>
      {!count ? (
        <div className="empty">
          <Bag />
          <h3>Your cart is empty</h3>
          <p>
            Ask Genie for a recommendation
            <br />
            or explore the menu.
          </p>
          <button className="link" onClick={() => explore("All")}>
            Explore menu <ChevronRight size={16} />
          </button>
        </div>
      ) : (
        <>
          <div className="items">
            {cart.items.map((d) => (
              <section key={d.id}>
                <small>{d.restaurant}</small>
                <h4>{d.name}</h4>
                <small>
                  {d.veg_type} ·{" "}
                  {d.allergens.join(", ") || "No listed allergens"}
                </small>
                <div className="flex justify-between items-center mt-2">
                  <b>₹{d.price * d.quantity}</b>
                  <div className="quantity">
                    {!group && (
                      <button
                        aria-label="Decrease"
                        onClick={() => add(d, d.quantity - 1)}
                      >
                        <Minus />
                      </button>
                    )}
                    {d.quantity}
                    <button aria-label="Increase" onClick={() => add(d)}>
                      <Plus />
                    </button>
                  </div>
                </div>
              </section>
            ))}
          </div>
          <div className="totals">
            <h3 className="flex justify-between">
              Total <span>₹{cart.total}</span>
            </h3>
            <p>
              {cart.eta} min · {p.address} {p.city}
            </p>
            {!group && (
              <>
                {cart.total > 2000 && <p>Requires two confirmations</p>}
                <Button
                  disabled={busy}
                  className="w-full mt-3"
                  onClick={() =>
                    preview
                      ? run(async () => {
                          const o = await api("tools/place_order", {
                            confirmation_id: preview.confirmation_id,
                            confirm_high_value: true,
                          });
                          if (o.order_id) {
                            go("Orders");
                            show("");
                          }
                        })
                      : send("Preview order")
                  }
                >
                  {preview
                    ? cart.total > 2000 && !preview.extra
                      ? "Confirm again"
                      : "Confirm order"
                    : "Review order"}{" "}
                  · ₹{cart.total}
                </Button>
              </>
            )}
          </div>
        </>
      )}
      {!group && (
        <button
          className="group"
          onClick={() => {
            copy(false);
            show("Group order");
          }}
        >
          <Users size={18} />
          {s.share ? "Manage group" : "Start a group order"}
          <ChevronRight className="ml-auto" size={17} />
        </button>
      )}
    </div>
  );
  const history = s.history.concat(pending);
  const filtered = s.catalog
    .filter(
      (d) =>
        (!veg || d.veg_type === "veg") &&
        (d.name + " " + d.restaurant)
          .toLowerCase()
          .includes(search.toLowerCase()) &&
        (category === "All" ||
          (category === "Desserts"
            ? /Brownie|Jamun|Rasmalai|Custard|Chikki/.test(d.name)
            : d.name.toLowerCase().includes(category.toLowerCase()))),
    )
    .sort((a, b) => b.rating - a.rating);
  const shareUrl = location.origin + "/?group=" + s.share;
  return (
    <>
      <header>
        <button
          className="brand"
          onClick={() => go(group ? "Explore" : "Genie")}
        >
          <Genie size={43} />
          Twiggy<span>Genie</span>
        </button>
        <button
          className="city"
          aria-label={"Delivery location: " + p.city}
          disabled={!!group}
          onClick={() => show("Delivery location")}
        >
          <MapPin size={17} />
          {p.city}
          <ChevronDown size={15} />
        </button>
        {!group && (
          <nav>
            {[
              ["Genie", MessageCircle],
              ["Explore", Utensils],
              ["Orders", ReceiptText],
            ].map(([label, Icon]: any) => (
              <button
                key={label}
                className={tab === label ? "active" : ""}
                onClick={() => go(label)}
              >
                <Icon size={17} />
                {label}
              </button>
            ))}
          </nav>
        )}
        <div className="accountActions ml-auto flex gap-3 items-center">
          <button className="mobileBag" onClick={() => show("Cart")}>
            <ShoppingBag size={20} />
            {count}
          </button>
          {group ? (
            <a href="/">Leave group</a>
          ) : (
            <>
              <button
                className="profile"
                aria-label="Profile and preferences"
                onClick={() => show("Profile")}
              >
                {logged && p.name ? (
                  <b className="orange">{p.name[0].toUpperCase()}</b>
                ) : (
                  <UserRound size={20} />
                )}
              </button>
              {logged ? (
                <button className="signout" disabled={busy} onClick={logout}>
                  <LogOut size={16} aria-hidden="true" />
                  Sign out
                </button>
              ) : (
                <Button className="signin" onClick={() => show("Sign in")}>
                  Sign in
                </Button>
              )}
            </>
          )}
        </div>
      </header>
      <main className="shell">
        <div className="workspace">
          {tab === "Genie" ? (
            <>
              <div className="topline">
                <button onClick={() => show("Profile")}>
                  <SlidersHorizontal size={16} />
                  Preferences
                </button>
                <button
                  onClick={() =>
                    history.length || count ? show("New chat") : type("")
                  }
                >
                  <Plus size={17} />
                  New chat
                </button>
              </div>
              {!history.length ? (
                <div className="welcome">
                  <div className="hello">
                    <Genie size={80} />
                    <Sparkles size={22} />
                  </div>
                  <h1>
                    What are you <em>craving?</em>
                  </h1>
                  <p>
                    Tell me your mood, budget or dietary needs. I’ll find your
                    next meal.
                  </p>
                  <div className="cards">
                    {meals.map(([title, i]) => (
                      <button
                        key={title}
                        onClick={() =>
                          explore(title === "Masala dosa" ? "Dosa" : title)
                        }
                      >
                        <Picture index={i} />
                        <span className="shade" />
                        <span className="caption">
                          {title}
                          <ArrowUpRight size={18} />
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="history">
                  {history.map((m, i) => (
                    <div key={i} className={m.role}>
                      {m.role === "assistant" && <Genie size={36} />}
                      <div>
                        <Trace tools={m.tools} />
                        {m.content || "Looking through the menu…"}
                      </div>
                    </div>
                  ))}
                  {preview && !busy && (
                    <div className="flex gap-2 ml-10">
                      <Button onClick={() => send("Yes")}>
                        {preview.extra
                          ? "Yes, continue"
                          : cart.total > 2000
                            ? "Confirm again"
                            : "Yes, confirm"}
                      </Button>
                      <Button variant="outline" onClick={() => send("No")}>
                        Not yet
                      </Button>
                    </div>
                  )}
                  {s.orders[0] && !count && (
                    <button className="link" onClick={() => go("Orders")}>
                      Track orders <ChevronRight size={16} />
                    </button>
                  )}
                  <div ref={end} />
                </div>
              )}
              <div className="composerArea">
                <div className="chips">
                  {s.orders.some((o) => o.status !== "CANCELLED") && (
                    <button onClick={() => send("My usual")}>
                      <RotateCcw />
                      My usual
                    </button>
                  )}
                  <button onClick={() => send("Something spicy under 300")}>
                    <Flame />
                    Spicy under ₹300
                  </button>
                  <button
                    onClick={() => send("A vegetarian meal in 30 minutes")}
                  >
                    <Leaf />
                    Quick veg meal
                  </button>
                  <button onClick={() => send(suggestion + " for " + meal)}>
                    <Clock3 />
                    {suggestion} for {meal}
                  </button>
                </div>
                <form
                  className="composer"
                  onSubmit={(e) => {
                    e.preventDefault();
                    send(input);
                  }}
                >
                  <input
                    maxLength={600}
                    value={input}
                    onChange={(e) => type(e.target.value)}
                    placeholder={
                      listening
                        ? "Listening…"
                        : "Ask Genie for anything delicious…"
                    }
                    aria-label="Ask Genie"
                  />
                  <button
                    type="button"
                    title="Speak replies"
                    aria-label="Speak replies"
                    className={voice ? "orange" : ""}
                    onClick={() => {
                      if (voice) turns.current.interrupt();
                      speak(!voice);
                    }}
                  >
                    {voice ? <Volume2 /> : <VolumeX />}
                  </button>
                  <button
                    type="button"
                    title={listening ? "Stop listening" : "Voice input"}
                    aria-label={listening ? "Stop listening" : "Voice input"}
                    onClick={dictate}
                  >
                    {listening ? <AudioLines /> : <Mic />}
                  </button>
                  <button
                    className="send"
                    disabled={busy || !input.trim()}
                    aria-label="Send"
                  >
                    <ArrowUp />
                  </button>
                </form>
                <div className="note">
                  <ShieldCheck size={14} />
                  Genie always asks before placing an order.
                </div>
              </div>
            </>
          ) : tab === "Explore" ? (
            <div className="scroll">
              <h1>{group ? "Join the group order" : "Explore the menu"}</h1>
              <p>
                {group
                  ? "Add dishes for your host to review."
                  : p.city +
                    " · " +
                    new Set(s.catalog.map((d) => d.restaurant)).size +
                    " open restaurants"}
              </p>
              <div className="search">
                <Search size={19} />
                <input
                  value={search}
                  onChange={(e) => find(e.target.value)}
                  placeholder="Search dishes or restaurants"
                />
              </div>
              <div className="chips mb-5">
                {categories.map((x) => (
                  <button
                    className={category === x ? "selected" : ""}
                    onClick={() => pick(x)}
                    key={x}
                  >
                    {x}
                  </button>
                ))}
                <button
                  className={veg ? "selected" : ""}
                  onClick={() => toggle(!veg)}
                >
                  <Leaf />
                  Veg only
                </button>
              </div>
              {!filtered.length && (
                <p>No matches. Change your filters or search.</p>
              )}
              <div className="menu">
                {filtered.map((d) => (
                  <section key={d.id}>
                    <button
                      className="text-left text-xs text-stone-500"
                      onClick={() => {
                        find(d.restaurant);
                        pick("All");
                      }}
                    >
                      {d.restaurant} ↗
                    </button>
                    <h3>{d.name}</h3>
                    <small>
                      <Star size={14} fill="#ffbd47" stroke="none" />
                      {d.rating} · {d.eta} min · {d.veg_type} · Spice{" "}
                      {d.spice_level}/5
                    </small>
                    <p>{d.allergens.join(", ") || "No listed allergens"}</p>
                    <div className="flex items-center justify-between mt-auto">
                      <b>₹{d.price}</b>
                      <Button
                        variant="outline"
                        className="orange"
                        disabled={busy}
                        onClick={() => add(d)}
                      >
                        Add <Plus size={15} />
                      </Button>
                    </div>
                  </section>
                ))}
              </div>
            </div>
          ) : (
            <div className="scroll">
              <h1>Your orders</h1>
              {!s.orders.length && (
                <>
                  <p>No orders yet.</p>
                  <button className="link" onClick={() => explore("All")}>
                    Explore menu →
                  </button>
                </>
              )}
              {s.orders.map((o) => (
                <section className="order" key={o.order_id}>
                  <div className="flex justify-between">
                    <b>#{o.order_id}</b>
                    <b className="orange">{o.status.replaceAll("_", " ")}</b>
                  </div>
                  <p>
                    {new Date(o.created * 1000).toLocaleString()} · {o.address}
                  </p>
                  {o.items.map((d) => (
                    <div key={d.id}>
                      {d.quantity} × {d.name}
                    </div>
                  ))}
                  <h3>₹{o.total}</h3>
                  {["PLACED", "ACCEPTED"].includes(o.status) && (
                    <Button
                      variant="outline"
                      onClick={() =>
                        run(async () => {
                          await api("tools/cancel_order", {
                            order_id: o.order_id,
                          });
                        })
                      }
                    >
                      Cancel order
                    </Button>
                  )}
                </section>
              ))}
            </div>
          )}
        </div>
        <aside>{bag}</aside>
      </main>
      {modal && (
        <Modal key={modal} title={modal} close={() => show("")}>
          {modal === "Cart" ? (
            bag
          ) : modal === "Delivery location" ? (
            <form onSubmit={saveProfile}>
              <Delivery profile={p} />
              <Button disabled={busy}>Save location</Button>
            </form>
          ) : modal === "Profile" ? (
            <>
              <div className="accountbar">
                {logged ? (
                  <>
                    <div className="min-w-0">
                      <h4 className="truncate">{p.name}</h4>
                      <p className="text-xs truncate">
                        {s.contact || "Signed in"}
                      </p>
                    </div>
                    <button
                      className="orange font-bold shrink-0"
                      disabled={busy}
                      onClick={logout}
                    >
                      Sign out
                    </button>
                  </>
                ) : (
                  <>
                    <button onClick={() => show("Sign in")}>Sign in</button>
                    <button
                      className="orange font-bold"
                      onClick={() => show("Create account")}
                    >
                      Create account
                    </button>
                  </>
                )}
              </div>
              <form onSubmit={saveProfile}>
                <label>
                  Full name
                  <input
                    name="name"
                    autoComplete="name"
                    maxLength={60}
                    required={logged}
                    defaultValue={p.name === "Guest" ? "" : p.name}
                    placeholder="Your name"
                  />
                </label>
                <Delivery profile={p} />
                <div className="grid grid-cols-2 gap-3">
                  <label>
                    Diet
                    <select name="diet" defaultValue={p.diet}>
                      <option value="nonveg">All foods</option>
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                    </select>
                  </label>
                  <label>
                    Budget (₹)
                    <input
                      name="budget"
                      type="number"
                      min={1}
                      defaultValue={p.budget}
                      required
                    />
                  </label>
                </div>
                <h4>Avoid allergens</h4>
                <div className="flex flex-wrap gap-3">
                  {[
                    "peanut",
                    "tree_nut",
                    "dairy",
                    "egg",
                    "gluten",
                    "shellfish",
                    "soy",
                  ].map((x) => (
                    <label className="check" key={x}>
                      <input
                        type="checkbox"
                        name="allergens"
                        value={x}
                        defaultChecked={p.allergens.includes(x)}
                      />
                      {x.replace("_", " ")}
                    </label>
                  ))}
                </div>
                <Button className="saveProfile" disabled={busy}>
                  Save profile
                </Button>
              </form>
            </>
          ) : modal === "Group order" ? (
            <div className="grid gap-4">
              <p>
                Anyone with the link can see and add to this cart for one hour.
                Only you can check out.
              </p>
              {s.share ? (
                <>
                  <input
                    readOnly
                    value={shareUrl}
                    onFocus={(e) => e.target.select()}
                  />
                  <Button
                    onClick={async () => {
                      await navigator.clipboard.writeText(shareUrl);
                      copy(true);
                    }}
                  >
                    <Copy size={16} />
                    {copied ? "Copied" : "Copy link"}
                  </Button>
                  <button
                    onClick={() =>
                      run(async () => {
                        await api("group?stop=true", {});
                        show("");
                      })
                    }
                  >
                    End group
                  </button>
                </>
              ) : (
                <Button
                  onClick={() =>
                    run(async () => {
                      await api("group", {});
                    })
                  }
                >
                  Create link
                </Button>
              )}
            </div>
          ) : modal === "New chat" ? (
            <>
              <p className="mb-5">
                Clear the conversation, cart and any group link? Orders and
                preferences will stay.
              </p>
              <Button
                onClick={() =>
                  run(async () => {
                    await api("reset", {});
                    show("");
                  })
                }
              >
                Start fresh
              </Button>
            </>
          ) : modal === "Check your email" ? (
            <div className="grid gap-4">
              <p>
                Open the confirmation link sent to <b>{emailHint}</b>. Then
                return here to sign in. Check Spam if the email is missing.
              </p>
              <Button onClick={() => show("Sign in")}>
                Continue to sign in
              </Button>
            </div>
          ) : (
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                const signup = modal === "Create account",
                  name = String(f.get("name") || "").trim();
                if (signup && !name) return warn("Enter your full name.");
                auth(
                  signup ? "signup" : "login",
                  String(f.get("email")).trim(),
                  String(f.get("password")),
                  signup ? { name, city: String(f.get("city")) } : undefined,
                );
              }}
            >
              {modal === "Create account" ? (
                <>
                  <label>
                    Full name
                    <input
                      autoComplete="name"
                      required
                      maxLength={60}
                      name="name"
                      placeholder="Your full name"
                    />
                  </label>
                  <label>
                    Delivery city
                    <select name="city" defaultValue={p.city}>
                      {cities.map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </label>
                </>
              ) : (
                <p>Sign in to open your saved profile and orders.</p>
              )}
              <label>
                Email
                <input
                  type="email"
                  autoComplete="email"
                  required
                  name="email"
                  defaultValue={modal === "Sign in" ? emailHint : ""}
                  placeholder="you@example.com"
                />
              </label>
              <label>
                Password
                <input
                  type="password"
                  autoComplete={
                    modal === "Sign in" ? "current-password" : "new-password"
                  }
                  name="password"
                  minLength={8}
                  required
                  placeholder="At least 8 characters"
                />
              </label>
              <Button disabled={busy}>{modal}</Button>
              <button
                type="button"
                onClick={() =>
                  show(modal === "Sign in" ? "Create account" : "Sign in")
                }
              >
                {modal === "Sign in" ? "Create account" : "Sign in"}
              </button>
            </form>
          )}
          {error && (
            <p
              role="alert"
              className="orange mt-3 sticky bottom-0 bg-white py-2"
            >
              {error}
            </p>
          )}
        </Modal>
      )}
      {!modal && toast}
    </>
  );
}
