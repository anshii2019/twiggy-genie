# Twiggy Genie architecture

```mermaid
flowchart TD
  UI[Next.js static export] -->|Bearer + JSON / NDJSON| HTTP[FastAPI]
  HTTP --> Agent[Chat planner and dialogue state]
  Agent -->|Optional plan_meal call| Groq
  HTTP --> Auth[Local scrypt or Supabase Auth]
  Client[External MCP client] -->|Streamable HTTP /mcp| MCP[FastMCP]
  MCP --> C[Commerce functions]
  Agent --> C
  HTTP --> C
  Auth --> DB[(PostgreSQL or SQLite)]
  C --> DB
  Seed[Restaurant and dish JSON] --> DB
```

## Data and isolation

- `restaurants` and `dishes` store original IDs as primary keys and catalogue records as JSON. Each dish references a restaurant by restaurant_id. First startup seeds empty tables. Restart after catalogue changes to refresh the process cache. The provider's is_open flag is authoritative.
- `accounts` stores a random primary key, unique nullable email, nullable salted password hash, unique group capability and JSON state. Remote accounts use a namespaced Supabase user ID. Guest accounts have no password. The state holds a profile, a dish-to-quantity map, one preview, optional alternative, meal filters, the last 60 messages and order snapshots. One locked account row keeps checkout atomic. A normalized order table and cursor pagination would scale better for long histories.
- `sessions` references an account and stores only a digest of the random bearer token, with a 24-hour expiry. On logout the token is deleted. Use HTTPS and avoid access logs with query strings. Browser storage persists the token, so a production deployment should harden against XSS and consider HTTP-only cookies for the web client.
- PostgreSQL uses SELECT FOR UPDATE. Local SQLite serializes writers with BEGIN IMMEDIATE. Both the REST handlers and the MCP adapter resolve identity from the session. Group capabilities expire in one hour. A guest can see the shared cart and menu and add one item at a time. It cannot fetch the host's profile, edit quantities, preview, check out or view orders through the link. Ending the group or placing an order revokes access.

## Decisions

Cart edits resolve the source dish separately from its proposed replacement. A missing named dish leaves the cart untouched. An ambiguous edit stores the original request, parsed plan, candidate IDs and a cart snapshot until the next reply. A name or number selects the line. Direct cart edits, profile changes, preview and reset invalidate the pending choice. Replacements inherit the original quantity unless an explicit replacement count is supplied. The original cart is restored if validation fails.

One service hosts the exported Next.js app, commerce endpoints and MCP transport. This gives the browser one origin and keeps server keys out of JavaScript. The web agent calls the same Python functions as the MCP wrappers in-process, which avoids an HTTP round trip per tool and allows atomic edits. The external SDK test covers the transport separately.

The optional LLM translates language into a validated meal plan. It cannot directly authorize an order. English and common Hinglish patterns work without external calls. Vague input produces a question. A missing item can produce a suggested alternative. Accepting that alternative creates a preview. Subsequent explicit approval can place it. Messages stream as NDJSON after planning, with a trace of shared tool calls. This is response streaming, not incremental model inference.

Descriptions are removed from the serving index before retrieval. The commerce layer checks the restaurant, diet, listed allergens, budget and current meal constraints. Unknown allergens, cross-contact and incomplete labels cannot be resolved by this simulated catalogue. The ETA uses the preparation time plus straight-line travel at 24 km/h from the restaurant to entered coordinates or a city centre. Multiple restaurants are allowed with parallel delivery and the largest ETA. No routing or address geocoding is used.

Checkout stores a random five-minute preview on the account. Editing the cart invalidates it. Placement locks the account, verifies the ID, expiry and current contents, and repeats validation. Above ₹2,000, the server rotates the ID and requires a separate high-value confirmation. A successful placement consumes the preview and empties the cart. External assistants must obtain genuine user consent before submitting the ID. A bearer client with the ID is trusted to represent the user.

Orders progress every 30 seconds through PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY and DELIVERED. Status derives from the persisted creation time so no background worker is needed. Cancellation is available during the first two stages. This timeline is accelerated independently of ETA.

## Deployment boundaries

Use a dedicated PostgreSQL database or private schema. If using Supabase, keep these server-only tables outside the exposed Data API schemas or restrict all anonymous and authenticated direct access. Before exposing a paid model, add gateway rate limits and spending caps for the public evaluation and chat routes. Use one replica for initial seeding. For a larger service add migrations, session cleanup, telemetry and durable audit logs.
