# ✳ Twiggy Genie

**Your table, your way.** A guarded, conversational food-ordering assistant built for India AI Open Round 2. Genie and external clients use a shared authenticated commerce backend via the official Model Context Protocol (MCP) SDK.

This is a simulated ordering system, not a real delivery/payment service.

## Run locally (Mac / Linux)

Requires Python 3.12+ and internet access to install dependencies/download the official dataset if missing.

```bash
cd twiggy-genie
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/fetch_dataset.py
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## 🚀 Live Demo

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Open%20App-brightgreen?style=for-the-badge)](https://twiggy-genie-l4gh.onrender.com)

- **Live Application:** https://twiggy-genie-l4gh.onrender.com
- **MCP Endpoint:** https://twiggy-genie-l4gh.onrender.com/mcp
- **API Documentation:** https://twiggy-genie-l4gh.onrender.com/docs

> Note: The application is hosted on Render's free tier.
> The first request may take up to a minute or longer.

### PostgreSQL (optional locally; recommended for deployment)

Create a database with pgAdmin or psql. Set the database URI and a strong secret in a local .env file (never commit these):

```dotenv
DATABASE_URL=postgresql://USERNAME:PASSWORD@localhost:5432/twiggy
JWT_SECRET=replace_with_a_cryptographically_random_secret
PUBLIC_BASE_URL=http://localhost:8000
MCP_INTERNAL_URL=http://127.0.0.1:8000/mcp
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.5-flash
```

Generate the secret locally using `python -c "import secrets; print(secrets.token_hex(32))"`. Then run:

```bash
uvicorn app.main:app --env-file .env --host 127.0.0.1 --port 8000
```

For a local quick start without .env, SQLite and a random persisted local JWT secret are used automatically. Database initialization creates tables and seeds the supplied dataset idempotently; do not use the demo initializer as a substitute for production migrations.

### Enable Gemini function calling

Set GEMINI_API_KEY in .env or hosting secret settings. The agent calls Gemini's native function-calling interface for read-only search filters; strict user constraints and purchase authorization are deterministic. The API key is never sent to the browser. If unconfigured or unavailable, a deterministic local parser is used. The recorded benchmark used the local parser; re-run with a configured LLM before submission. To measure cost, set LLM_INPUT_USD_PER_M and LLM_OUTPUT_USD_PER_M to verified provider rates; unknown cost is reported as null.

## Required MCP contract

Create a **fresh per-user token** using the challenge-mandated endpoint:

```bash
curl -s -X POST http://localhost:8000/api/eval/token \
 -H 'Content-Type: application/json' \
 -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response: `{"token":"..."}`. Use the actual returned token as `Authorization: Bearer <token>` for MCP and REST. Valid diet values: veg, jain, eggetarian, nonveg. City must match one of Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune.

Configure a Streamable HTTP client with URL `http://localhost:8000/mcp` and bearer header. MCP Inspector setup: launch the Inspector using the official package available for your Node version, choose Streamable HTTP transport, set server URL, add Authorization header, Connect → Tools → List tools. The project integration suite verifies the same protocol using the official Python ClientSession; MCP Inspector was connected and manually tested against the live deployment on 25 December 2026.

| Required tool | Inputs (see actual advertised schemas for optional filters) | Output |
|---|---|---|
| search_restaurants | city?, cuisine?, query?, dish_query?, diet?, veg?, max_price?, min_rating?, max_eta_minutes?, excluded_allergens?, min_spice?, max_spice?, open_only?, limit?, restaurant_id? | matching restaurants, sample matching dishes |
| get_menu | restaurant_id, optional filters | restaurant and compatible dishes |
| add_to_cart | dish_id, quantity=1, constraints? | validated full cart |
| view_cart | none | cart, total, ETA, errors |
| preview_order | constraints? | confirmation_id, expiry, full snapshot |
| place_order | confirmation_id, high_value_acknowledged=false | order or extra-confirmation requirement |
| track_order | order_id | status and timeline |
| cancel_order | order_id | cancelled status if eligible |

Additional tools: update_cart_item, swap_cart_item, clear_cart. All advertise typed output schemas and require authentication.

Typical client flow: search_restaurants → get_menu → add_to_cart → preview_order → show user exact cart → explicit yes → place_order → track_order.

**Important:** If the total exceeds ₹2,000, the first placement attempt must return HIGH_VALUE_CONFIRMATION_REQUIRED; show a second question and only set high_value_acknowledged=true after another user yes. Never generate or reuse a confirmation token manually. A strict default budget is enforced; a user can explicitly update their profile budget before a new search.

## Dataset

Official dataset download: https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip

Original 120 restaurant IDs and 3,000 dish IDs preserved; all six cities and 40 sample intents included in the private project package. Public Git excludes the extracted challenge files by default; the fetch script downloads them during setup. Confirm competition redistribution permission before changing this behavior.

## Testing and evaluation

With the local server running, open a separate terminal:

```bash
source .venv/bin/activate
python -m unittest discover -s tests -v
python evals/run_evals.py --base http://127.0.0.1:8000
```

The evaluation runner creates a fresh token for each of **all 40** sample intents, calls streaming chat, inspects cart/order state, and for a proposed purchase sends yes in a separate message. It checks expected clarification, refusal, diet, allergen, limit, ETA, spice and confirmation outcomes. Metrics are measured from actual responses. A positive request that produces no compliant order is considered a failure even if the refusal is safe. The resulting `evals/results.json` contains individual cases and a dataset checksum.

Optional browser smoke test (requires Playwright and installed Chromium; set CHROMIUM_PATH as needed):

```bash
pip install playwright
python tests/ui_smoke.py
```

## Recorded local results

<!-- EVAL_RESULTS_START -->
| Metric | Measured local result |
|---|---:|
| Supplied intents executed | 40 |
| Passed | 34 |
| Task success rate | 85% |
| Observed constraint violations | 0 |
| Average tool calls per intent | 3.52 |
| Average end-to-end latency | 159.35 ms |
| p95 end-to-end latency | 336.30 ms |
| Total LLM cost | USD 0.00 (local parser) |
| Integration tests passed | 21 |

Run date (UTC): 2026-12-24T05:39:53Z. All cases in the original dataset were evaluated. Six positive requests were not completed (IDs 5, 6, 15, 20, 29, 34); the related catalogue and budget limitations are recorded, not hidden. Separate adversarial integration tests passed for high-value and injected descriptions.
<!-- EVAL_RESULTS_END -->

No LLM tokens were consumed in the recorded local deterministic-parser run. The numbers are not a claim about Gemini, PostgreSQL or a public deployment. The UI source passes JavaScript syntax checks; the Chromium executable was unavailable in the build environment, so the graphical smoke test could not be completed.

## Deployment (Render + Neon)

1. Create a new **public GitHub repository after the brief unlocks**. Extract this source package; do not upload .env, a local database or JWT secret.
2. Create a Neon project and copy its PostgreSQL connection URI with SSL settings.
3. Connect the GitHub repository in Render. Use the included render.yaml or create a Python Web Service with:
   - Build: `pip install -r requirements.txt && python scripts/fetch_dataset.py`
   - Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - Health check: `/api/health`
4. Configure DATABASE_URL, JWT_SECRET, GEMINI_API_KEY and the tested GEMINI_MODEL as hosting secrets/configuration. PUBLIC_BASE_URL may be set to the deployed HTTPS URL; Render's external URL is otherwise used automatically. Do not expose secrets in GitHub.
5. Open your public app and health endpoint, check the data counts, create a fresh evaluation token, and run an MCP Inspector or external client test using `https://YOUR-HOST/mcp`.
6. Run `python evals/run_evals.py --base https://YOUR-HOST` against the final service, verify PostgreSQL and Gemini paths, and commit the resulting measured report.
7. Submit the public repository and deployed URL on the competition platform.

Example Git initialization from the source directory after you've created an empty public repo:

```bash
git init -b main
git add .
git commit -m "Build Twiggy Genie commerce, MCP and guarded agent"
git remote add origin https://github.com/YOUR_USERNAME/twiggy-genie.git
git push -u origin main
```

Replace placeholder username with your own actual account. The repository and deployment must be created/authorized by you; this package does not imply they already exist.

## Walkthrough

- **Confirmation lives in code:** the token is opaque, expires, is bound to owner/cart version and exact scenario, and is consumed atomically.
- **Ask vs act:** use deterministic clarification rules and safe search; never place an order until a distinct explicit yes after the current preview.
- **Guardrails:** diet, allergy, budget and ETA are enforced by the shared service regardless of request route. Untrusted restaurant descriptions never enter model/tool output.
- **Eval failure:** inspect case 5 and 6 in results.json. The requested Pune paneer biryani and named Bengaluru restaurant are unavailable in the official data; high-value and injection checks are separately demonstrated with real fixtures. Safe alternatives are offered but not scored as a completed positive task.
- **Bonus/G features:** SSE chat streaming, trace, live cart, simulated live delivery updates pushed into chat; basic Hinglish intent words and affirmative responses.

See [ARCHITECTURE.md](ARCHITECTURE.md) for the data model, lifecycle, explicit design decisions and remaining production limitations.


## Live Evaluation Results

| Metric | Before fix | After fix |
|---|---:|---:|
| Tests executed | 40 | 40 |
| Passed | 24 | 34 |
| Success rate | 60% | 85% |
| Constraint violations detected | 0 | 0 |
| Average tool calls | 2.02 | 3.52 |
| Average latency (ms) | 3663.92 | 4488.89 |

Estimated cost for cases with known cost: USD 0.002789.
Cases with unknown cost: 2.
Complete cost is unavailable when fallback usage is unmeasured.

The live agent uses Gemini with deterministic fallback.
Grounded filter validation prevents generic preferences
and hallucinated keywords from becoming dish-name filters.

Full reports:
- [Before improvement](evals/live_results_before_filter_fix.json)
- [After improvement](evals/live_results.json)

## AI Assistance Disclosure

ChatGPT assisted with architecture, implementation,
debugging and evaluation scripts. I configured deployment,
applied improvements and ran live evaluations.


## Live Integration Testing — 25 December 2026

- Environment: Render + Neon PostgreSQL
- Integration tests: 21/21 passed
- Success rate: 100%
- Runtime: 69.274 seconds
- External MCP Inspector: authenticated connection successful
- All 8 mandatory tools discovered, 11 tools in total
- Search, menu retrieval, cart, preview, placement and tracking verified
- Early cancellation verified through the Commerce API integration suite
- Diet, allergen, budget, injection and confirmation guardrails tested

See [live integration test log](evals/live_integration_test_log.txt).

## Bonus Feature: Voice Ordering

- Browser-based speech-to-text for food requests.
- Continuous voice recording with manual stop.
- Text-to-speech playback of Genie responses.
- Indian English speech recognition.
- Users can review and edit transcripts before sending.
- Order placement always requires explicit confirmation.
- Manually tested on the live deployment.

Voice features depend on browser support, microphone
permission and speech recognition accuracy.

