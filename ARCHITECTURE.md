# Architecture — Twiggy Genie

## Components

```mermaid
flowchart LR
  Web[Genie responsive web app] -->|Bearer + SSE| API[FastAPI HTTP API]
  API --> Agent[Guarded agent orchestrator]
  Agent -->|Optional function call: search filters| Gemini[Gemini]
  Agent -->|Authenticated Streamable HTTP| MCP[Official Python MCP server /mcp]
  External[External MCP client] -->|Bearer token| MCP
  MCP --> Service[Shared deterministic commerce service]
  API --> Service
  Service --> DB[(PostgreSQL / local SQLite)]
```

Genie invokes the actual remote MCP endpoint, including initialization and typed tool calls. HTTP commerce routes and MCP tools both delegate to the same commerce service. Model-generated read-only search suggestions cannot bypass validators. When GEMINI_API_KEY is set, the agent uses Gemini function calling for search interpretation; deterministic parsing of explicit constraints takes precedence. Without a key a local intent parser is used, and responses are streamed as application-generated chunks.

## State and transactions

Normalized relational tables store users, restaurant and dish IDs, carts, confirmations, conversations and orders. Dataset records, cart snapshots and profile fields are serialized JSON payloads (integer rupee prices), indexed by owner, restaurant and city. On PostgreSQL, writes lock the owner row within one database transaction; on SQLite, BEGIN IMMEDIATE serializes writes. Confirmation consumption, order creation and cart reset occur atomically. The server fetches item prices and ingredients by original dataset ID, never model-supplied prices.

### Confirmation

1. A preview validates the whole cart and saves its exact snapshot, profile-derived restrictions, delivery location, version and expiry.
2. Genie requests affirmative user input; arbitrary instructions or catalogue content do not count. External clients must show the preview and obtain approval before invoking place_order.
3. The backend rejects unknown, expired, consumed, foreign and stale IDs. Every new preview supersedes prior ones.
4. Orders above ₹2,000 require an initial placement attempt that returns HIGH_VALUE_CONFIRMATION_REQUIRED and a second call with an acknowledgment. Genie sends that acknowledgment only after a second distinct affirmative input.
5. The ID proves server-issued snapshot authorization, not human identity or consent by itself. The UI/agent provides the explicit confirmation interaction.

### Guards

- Profile diet and allergy restrictions are applied to reads and checked again at mutation, preview and placement.
- No real cross-contact guarantee is inferred from menu data.
- Requested constraints can narrow profile restrictions, including a stricter cart budget and ETA. Explicitly changing taste during an atomic swap is allowed; allergy and diet constraints cannot be loosened by a model.
- All totals use integer rupees from dataset prices; delivery fee is zero in the simulator.
- Same-city, single-restaurant cart; closed status comes from the dataset's boolean is_open (static fixture), not today's actual restaurant operating schedule.
- Distance uses Haversine from profile coordinates (city center fallback), average 22 km/h travel speed, two-minute overhead; same-restaurant cart ETA is max of per-item estimates. This is a simulated estimate, not a promise.
- Untrusted descriptions are omitted from every agent-facing response.
- JWT tokens are signed HS256, audience/issuer and expiry validated; passwords use salted scrypt. No owner ID comes from the caller.
- Unknown structured metadata is rejected; "free from listed allergens" is not medical assurance.

### Lifecycle

Status is derived from persisted creation/cancellation timestamps, with a configurable interval (default 12 seconds). This survives restart and avoids in-memory timers. Tracking returns timeline events; an authenticated SSE route pushes each change to the web UI. Cancellation is permitted at PLACED or ACCEPTED only. No real payment, delivery or restaurant dispatch occurs.

## Dataset mismatches

Some provided intents refer to entities not present in the relevant open-city catalogue (e.g. Pune paneer biryani, "Spice House 7"). We retain original IDs and refuse rather than inventing matching dishes. The eval reports positive intent failures conservatively. Adversarial tests independently exercise injected text and the high-value confirmation flow using actual dishes.

## Deployment notes and limitations

- The same ASGI app serves web, REST and MCP. No separate frontend hosting or build required.
- SQLite is the verified local configuration. PostgreSQL support is implemented via psycopg; verify with a provisioned PostgreSQL server before judging production readiness.
- The Gemini function-calling path requires a real API key and provider availability; no credentials were available for the recorded local run.
- Use one server process for the in-process chat lock. Before scaling horizontally, add distributed per-user conversation locking, rate limits, token revocation, durable background jobs as needed, monitoring and tested migrations.
- The demo endpoint creates synthetic users unauthenticated as mandated by the challenge; protect production infrastructure from abuse with configurable rate limiting while preserving evaluator access.
- Browser test script is supplied; hosting environment lacked the Chromium executable required to run it.
