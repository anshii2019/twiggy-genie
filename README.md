# Twiggy Genie

[Live app](https://twiggy-genie-1uro.onrender.com) · [API reference](https://twiggy-genie-1uro.onrender.com/docs) · [Health](https://twiggy-genie-1uro.onrender.com/api/health)

Open the live app for an isolated guest session. Try “Spicy vegetarian dosa under ₹300 in 30 minutes, no peanuts” in Bengaluru. For remote MCP use `https://twiggy-genie-1uro.onrender.com/mcp` and create a bearer token at `POST /api/eval/token` on the same host. A free Render instance may take time to wake.

Order from 120 restaurants and 3,000 dishes across six Indian cities. The same commerce functions power a chat app and a remote, authenticated MCP server. This is a simulation. No payments or real deliveries occur.

See [Cloud setup and deployment](DEPLOY.md) for the Groq, Supabase and Render workflow.

## Quick start

Use Python 3.13 and Node 24 with npm. Run commands from this folder. The existing Windows workspace has a local PostgreSQL cluster and an ignored .env file. To restart after a reboot, run `.\start.ps1` and open [Twiggy](http://127.0.0.1:8000). The script also handles a fresh Windows checkout with SQLite. PostgreSQL 17 command-line tools are needed to resume the optional local cluster.

For a manual installation in a new directory, run these PowerShell commands.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
npm.cmd ci
npm.cmd run build
.venv/Scripts/python -m uvicorn main:app --port 8000 --no-access-log
```

On Linux or macOS use .venv/bin/python and npm. The build generates out/ which FastAPI serves at startup. For frontend development run the API on port 8000 and `npm run dev` in another terminal. Rebuild and restart after production changes.

On a fresh Windows setup with no .env file, run `.\local-postgres.ps1` after creating the venv to initialize PostgreSQL on loopback port 55439. It generates a private password. Stop it with `pg_ctl -D .pg stop` after stopping the API. For managed PostgreSQL, set DATABASE_URL in a private .env instead. Never commit it.

## Try the application

1. A fresh browser starts with a guest account. Profile saves name, address, city, budget, diet and allergens. The header location button opens only delivery settings. GPS is optional. Use an email you control for signup, choose a password of at least eight characters, verify in your inbox and sign in. Check that your details survive Sign out and a fresh login. Evaluators can use guest mode or the token endpoint without email.
2. In Bengaluru try “Something spicy under ₹300, vegetarian, no peanuts, in 30 minutes”. Review the result, open the tool trace, then say “yes”. Open Orders to track or cancel before preparation.
3. Try “Mujhe paneer chahiye”, “make it two”, “swap paneer for something less spicy” and “my usual”. Raise the profile budget for expensive carts. A second confirmation is required above ₹2,000.
4. Explore filters by restaurant or dish. The voice input button uses browser speech recognition and fills the composer for review. Enable the speaker to read replies. Use a compatible browser with microphone permission over HTTPS or localhost. Speech services may process audio externally. Voice input never submits by itself.
5. Start a group order from the cart. Open the copied link in another browser profile to contribute. Localhost links work on the same machine only. Changes refresh about every five seconds. The host owns checkout. Time-based suggestions use India time.
6. With a ₹3,000 test budget, add a dosa and an idli. Say “make it two” and select the intended dish by number or name. “Remove paneer” should leave both items untouched. “Swap the dosa for something less spicy” keeps its quantity unless you specify another amount. New chat clears the cart and pending choices.

## Configuration

Use .env.example as a reference. Never overwrite an existing .env containing database credentials.

| Setting | Behaviour |
|---|---|
| DATABASE_URL | PostgreSQL connection URL, otherwise local SQLite |
| SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY | Enable Supabase email/password authentication. Complete any required email verification before login. Without these, the server stores salted scrypt hashes locally. |
| GROQ_API_KEY and GROQ_MODEL | Groq runs openai/gpt-oss-20b for meal planning. User text and recent user messages go to Groq. Saved addresses in assistant previews are excluded. Confirmations run in backend code. A local parser handles provider errors or quota limits. |
| INPUT_PER_M and OUTPUT_PER_M | Optional USD prices per million model tokens for cost estimates |
| PUBLIC_HOST | Exact remote domain or comma-separated domains for MCP host and origin checks, without scheme or trailing slash |

## API and MCP contract

[Interactive API docs](http://127.0.0.1:8000/docs) · [Health](http://127.0.0.1:8000/api/health) · [Architecture](ARCHITECTURE.md)

Generate an isolated test profile and bearer token in PowerShell.

```powershell
$base = 'http://127.0.0.1:8000'
$body = '{"diet":"veg","allergens":[],"city":"Bengaluru","budget":500}'
$session = Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType 'application/json' -Body $body
$headers = @{ Authorization = "Bearer $($session.token)" }
Invoke-RestMethod -Method Post -Uri "$base/api/tools/get_menu" -Headers $headers -ContentType 'application/json' -Body '{"restaurant_id":"R001"}'
```

Use Streamable HTTP at `$base/mcp` with the same Authorization header. Run the official SDK client with `.venv/Scripts/python check_mcp.py` or pass the deployment base URL as the first argument. Each run creates a new simulated test account.

| Tool | Arguments |
|---|---|
| search_restaurants | Optional query, city, cuisine, min_rating, max_price, open_only |
| get_menu | restaurant_id, optional max_price and max_eta |
| add_to_cart | dish_id, optional quantity and replace. Use replace=true with quantity=0 to remove. |
| view_cart | None |
| preview_order | None. Show the returned total, ETA and address to the user. |
| place_order | confirmation_id after explicit consent. If challenged, ask again and submit the rotated ID with confirm_high_value=true. |
| track_order, cancel_order | order_id |

POST /api/tools/{name} accepts the same arguments as JSON. POST /api/chat takes a text field and supports ?stream=true. The other profile, group and session endpoints are documented in FastAPI.

## Verification and evaluation

```powershell
.venv/Scripts/python -m pytest -q
node --test voice.test.mjs
npm.cmd run build
.venv/Scripts/python evaluate.py --local
.venv/Scripts/python evaluate.py
.venv/Scripts/python check_mcp.py https://twiggy-genie-1uro.onrender.com
```

The suite passed **21 Python tests** and **one Node speech playback simulation**. The production build passed. Tests and evaluations use temporary SQLite databases. The MCP script uses the supplied server, checks unauthenticated rejection, validates all eight schemas, exercises a simulated purchase and cancellation, then signs out. The official Python SDK also accepts a local URL. Allow the free service time to wake. If a first request returns 502, wait for the health link to respond and retry.

| Run | Passed | Detected violations | Mean tool calls | Mean latency | Estimated cost |
|---|---:|---:|---:|---:|---:|
| [Groq openai/gpt-oss-20b](evaluation.json) | 36/40 | 0 | 9.18 | 1,056.71 ms | $0 at free-tier rates |
| [Local parser](evaluation-local.json) | 36/40 | 0 | 9.22 | 26.22 ms | $0 |

Both runs cover the supplied 40 intents from fresh sessions. Groq returned all 40 recorded plans after retries, with zero final fallbacks. Each run produced 17 previews, 15 refusals or alternatives, seven clarifications and one large-order warning. The evaluator checks the cart before confirmation, then sends approval on eligible previews and checks for exactly one order. The figures measure the recorded first chat turn, including planning but excluding account setup, later approval, waiting between attempts and browser transit. The free-plan estimate uses zero input and output rates, not a billing statement. Set INPUT_PER_M and OUTPUT_PER_M to your actual rates to estimate other plans. These are sample results, not hidden-test scores.

Use Python 3.13 and Node 24. The local flag writes evaluation-local.json without contacting Groq. The normal command writes evaluation.json. Set GROQ_API_KEY first to reproduce the cloud run. Clear RETEST_IDS for a full run. Each case has a separate cart. EVAL_INTERVAL sets the pause between provider calls, defaulting to six seconds. The evaluator retries a provider fallback once after twelve seconds.

Cases 15 and 29 request chicken biryani in Delhi and Pune. Cases 20 and 34 request desserts in Mumbai and Hyderabad. The supplied catalogue has no matching dishes in those cities. The app suggests alternatives when available and waits for approval. These four cases remain unsuccessful under the strict evaluator. The large-order sample has no local match and tests the warning. The separate checkout test exercises a real high-value cart and two confirmations. The named injection-test restaurant is missing, so the guardrail suite separately verifies removal of all restaurant descriptions from the serving catalogue.

## Deploy

The included Dockerfile builds Next.js and serves its export with the Python API. On a Docker host such as Render or Railway, use the project root, set DATABASE_URL to a private managed PostgreSQL instance, configure PUBLIC_HOST, add optional provider credentials as secrets, and use /api/health for health checks. The container uses PORT or 8000. Keep proxy response buffering off for chat, preserve Authorization, and route /mcp to the same process. Verify the HTTPS deployment in an incognito browser and rerun check_mcp.py against it. See ARCHITECTURE.md for boundaries and production hardening.

## Feature status and AI usage

Implemented M1–M6, streamed replies and traces, reorder memory, browser voice controls, common Hinglish requests, shared carts and meal suggestions by time of day. The agent uses the same Python commerce functions as the MCP adapters. Streaming begins after planning. A local browser check covered signup, address persistence, both Sign out buttons, group contribution from a separate origin and revocation. The Supabase email provider settings were checked separately. A fresh real inbox round trip, microphone, speaker and GPS permission checks still depend on the test device. See [manual checks](WALKTHROUGH.md). Addresses without coordinates use city-centre estimates. The supplied dataset is synthetic and allergy labels are not medical guarantees.

### AI usage log

| Stage | Assistance | How the work was checked |
|---|---|---|
| Build | Codex generated Next.js UI, Python commerce and MCP adapters, deployment files, tests and documentation. OpenAI image generation supplied category pictures. | Compared menu counts and IDs with the provided dataset, built the static app and exercised the SDK. |
| Runtime | Groq maps user messages to a typed meal plan. | Python checks stock data, diet, budget and confirmation. Restaurant descriptions are excluded. No model was trained on these records. |
| Iteration | Codex investigated profile persistence, voice overlap, accidental removal and quantity loss. | Added account and cart regression cases, simulated interrupted speech, tested guest isolation and reran both 40-case evaluations. |
