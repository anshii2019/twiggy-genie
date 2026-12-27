# Twiggy Genie practice guide

## Test on the deployed site

Open https://twiggy-genie-1uro.onrender.com in Chrome. Let the free service wake up. Use a test address and a unique password.

1. Select Sign in → Create account. On smaller screens open the person icon → Sign in or create account. Use an inbox you can access and a password of at least eight characters. Submit once.
2. Expect “Check your email.” Check Spam if needed. Click the verification link in your own inbox. Return to the original live app and choose Continue to sign in. If the redirect lands on localhost, reopen the live app and sign in. Keep links and passwords private.
3. Set Bengaluru, Vegetarian, peanut and ₹300 in Preferences. Save, refresh, sign out and sign back in. Confirm those settings persisted. Guest carts are separate.
4. In Genie, click the crossed-out speaker so it turns orange. Click the mic, allow microphone access and say “Spicy dosa under three hundred rupees.” The transcript should appear in the input. Edit it if needed, then press the arrow. Verify an audible reply, visible trace, suitable cart and no order until confirmation.
5. Tap the mic mid-reply. Speech should stop immediately. Say “Make it two” and press send. If the total exceeds ₹300, expect the existing cart to stay within budget. Review the cart again before confirming. Check Orders and cancel before preparation if desired. These are simulated orders.
6. For missing audio check site sound, tab mute and the selected output device. For missing input check Chrome site microphone permission, Windows Settings → Privacy & security → Microphone and the input device. A typed request with the speaker enabled isolates playback from recognition.

## 20-minute interview plan

| Minutes | Demo and source |
|---|---|
| 0–2 | Explain the user problem, six cities and simulated orders. Mention the AI tools you used and your own decisions. |
| 2–5 | Demonstrate the profile, chat, budget edit and preview. Show app/page.tsx for the NDJSON reader and voice controls. |
| 5–8 | In agent.py show Plan, groq and respond. Walk through the decision to clarify, suggest an alternative or add an item. |
| 8–12 | In main.py show the bearer-token check and typed FastMCP wrappers. In commerce.py show transaction, safe, validate, preview_order and place_order. |
| 12–15 | Run check_mcp.py against the live base URL. Explain the order simulator and cancellation window. |
| 15–18 | Open evaluation.json and evaluate.py. Discuss the four misses and demonstrate how a missing dish leaves the cart unchanged. |
| 18–20 | Explain the free deployment, privacy trade-offs and what you would improve next. |

## Questions to practise in your own words

**Why MCP?** External assistants use authenticated, typed tools over Streamable HTTP at /mcp. The web agent calls the same commerce functions in process. The official SDK client tests the remote transport.

**Why is confirmation in code?** A model can misunderstand consent. The server binds a five-minute preview to the account, repeats validation and rejects an altered cart, expired ID or replay. Above ₹2,000 it rotates the ID and requires another confirmation. A remote client still has to ask its user.

**How is checkout isolated?** A random bearer token maps to one account via a stored digest. PostgreSQL locks that row during edits. A group link permits limited additions and expires in an hour. A cart edit invalidates the previous preview.

**How do you avoid prompt injection?** The serving index discards restaurant descriptions before they reach the model. Backend validation checks the supplied labels, budget, city and open status. The sample data cannot guarantee real-world allergy safety.

**What did you fix?** A bulk request was interpreted as viewing the cart. Explicit quantity orders now take the recommendation path. A vague request sometimes failed to call a tool, so the planner retries with a structured clarification instruction. Cases 4 and 5 were retested.

**How did you evaluate?** Both the local parser and Groq ran all 40 supplied cases with temporary SQLite. Each passed 36 with zero detected constraint violations. Cases 15 and 29 lack chicken biryani in Delhi and Pune. Cases 20 and 34 lack desserts in Mumbai and Hyderabad. Safe alternatives still count as misses under the strict checks. Live PostgreSQL and MCP tests were separate.

**What are the limitations?** The free host can sleep. Speech recognition depends on browser support. Addresses without coordinates use city centres. ETA uses prep time plus distance at an assumed 24 km/h. Order status advances every 30 seconds for the demo. A production version would use routing, normalized order tables and stronger monitoring.

**What should I avoid showing?** Keep .env files, tokens, passwords, confirmation links and private browser tabs off screen. Use the public repository and synthetic profiles during the demo.
