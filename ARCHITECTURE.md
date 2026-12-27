# Twiggy Genie — Architecture

Twiggy Genie implements a strict three-component architecture designed for safety, auditability, and full MCP interoperability.

```mermaid
flowchart LR
    User["User (Web UI / MCP Client)"]
    Web["Component 3: Genie Web App\n(Next.js + React + Vercel AI SDK + Groq)"]
    MCP["Component 2: Twiggy MCP Server\n(Official MCP Python SDK, /mcp Streamable HTTP)"]
    API["Component 1: Twiggy Commerce API\n(FastAPI + PyMongo)"]
    DB[("MongoDB Atlas\n120 Restaurants · 3,000 Dishes")]
    Groq["Groq LLM API"]

    User <--> Web
    Web <--> Groq
    Web -- "Bearer Token + JSON-RPC 2.0" --> MCP
    User -. "MCP Inspector / Claude Desktop / Cursor\nBearer Token" .-> MCP
    MCP -- "Authorization: Bearer <token>" --> API
    Web -- "REST (Profile, Cart, Orders, History)" --> API
    API <--> DB
```

## 1. Three Mandatory Components

### Component 1: Twiggy Commerce API (`backend/commerce/`)
- **Stack:** Python 3.10+, FastAPI, PyMongo, MongoDB Atlas.
- **Responsibilities:**
  - Authentication (`POST /api/auth/signup`, `POST /api/auth/login`, `POST /api/eval/token`) using `scrypt` password hashing and HS256 JWT bearer tokens.
  - Per-user data isolation: every cart, confirmation record, order, and conversation query filters by `user_id` extracted from the verified Bearer JWT.
  - Restaurant search (`GET /api/restaurants`) with city, cuisine, query, diet/veg, allergen exclusions, price, rating, spice level, and distance-based ETA (`prep_minutes + travel_minutes` via Haversine distance).
  - Menu retrieval (`GET /api/restaurants/{id}/menu`) annotating every dish with `diet_compatible`, `allergen_safe`, `is_safe_for_user`, and `blocked_reasons`.
  - Cart management (`/api/cart`, `/api/cart/items`) enforcing backend guardrails on every add/update.
  - Order preview, placement, tracking, cancellation, and lifecycle simulator (`PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`).
  - Idempotent dataset importer (`backend/commerce/importer.py`) preserving all original IDs (`R001`–`R120`, `D0001`–`D3000`) and fields verbatim.

### Component 2: Twiggy MCP Server (`backend/mcp_server/`)
- **Stack:** Official MCP Python SDK (`mcp>=1.20.0`, FastMCP) over **Streamable HTTP** at `/mcp`.
- **Authentication:** `BearerAuthMiddleware` validates every `/mcp` request against `GET /api/profile` on the Commerce API and stores the caller's token in a request-scoped `contextvars.ContextVar`.
- **Exact Eight Tools:**
  1. `search_restaurants`
  2. `get_menu`
  3. `add_to_cart`
  4. `view_cart`
  5. `preview_order`
  6. `place_order`
  7. `track_order`
  8. `cancel_order`
- Every tool has typed Pydantic input/output schemas and calls the Commerce API with the authenticated user's exact Bearer token. Zero direct database shortcuts exist inside the MCP server.

### Component 3: Genie Web Application (`frontend/`)
- **Stack:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS, Vercel AI SDK (`ai` + `@ai-sdk/groq`).
- **Chat Route (`frontend/app/api/chat/route.ts`):**
  - Server-side Groq streaming via `streamText`.
  - Uses `frontend/lib/mcp-client.ts` to call the **exact same `/mcp` Streamable HTTP endpoint** exposed to external MCP clients.
  - Streams both assistant text and live MCP tool-call traces (`toolInvocations`) directly to the browser.
- **UI Features:**
  - Conversational Genie interface with expandable MCP tool-call traces and inline restaurant/dish cards.
  - Persistent conversation history stored in MongoDB.
  - Live right-side cart panel synced automatically on cart/order tool mutations.
  - Explicit Order Confirmation modal with `confirmation_id`, itemized totals, ETA, and >₹2,000 high-value acknowledgement checkbox.
  - Restaurant browser & menu view with safety badges and prompt-injection filter indicators.
  - Order tracker with horizontal lifecycle timeline and status-advance simulator button.

## 2. Two-Step Confirmation Flow

```mermaid
sequenceDiagram
    participant U as User
    participant G as Genie Agent (Groq)
    participant M as MCP Server (/mcp)
    participant C as Commerce API
    participant D as MongoDB

    U->>G: "Order Mysore Masala Dosa"
    G->>M: add_to_cart(D0001, qty=1)
    M->>C: POST /api/cart/items
    C->>D: Validate open/diet/allergens/budget & save cart (version++)
    G->>M: preview_order()
    M->>C: POST /api/orders/preview
    C->>D: Store confirmation (CNF-XXXX, cart_hash, cart_version, expires_at)
    C-->>G: Preview + confirmation_id
    G-->>U: Show summary & ask "Confirm placing this order?"
    U->>G: "Yes, place the order"
    G->>M: place_order(confirmation_id="CNF-XXXX")
    M->>C: POST /api/orders
    C->>D: Verify owner, unconsumed, not expired, hash/version unchanged, >₹2000 check
    C->>D: Atomically mark consumed=true, insert order (PLACED), clear cart
    C-->>U: Order ID (ORD-XXXX)
```

## 3. Defense-in-Depth Guardrails

All critical safety rules are enforced in **backend Python code** inside `backend/commerce/cart.py`, `orders.py`, and `security.py`, complemented by pre/post LLM guardrails in `backend/genie/guardrails.py`:

| Guardrail | Enforcement Layer | Behavior |
|---|---|---|
| **Dietary restrictions** | Commerce API (`is_diet_compatible`) | `veg` allows only `veg`; `jain` requires `veg` + `jain_friendly: true`; `eggetarian` allows `veg`/`egg`; `nonveg` allows all. |
| **Allergens** | Commerce API (`check_allergen_safety`) | Normalizes aliases (`peanuts`→`peanut`, `prawns`→`shellfish`, etc.). Rejects dishes containing any user allergen **and** rejects dishes with missing/null allergen metadata (`allergens is None`). |
| **Closed restaurants** | Commerce API (`validate_dish_for_user`) | Rejects `add_to_cart` and `place_order` when `is_open: false` (`400 RESTAURANT_CLOSED`). |
| **Budget limits** | Commerce API (`cart.py`, `orders.py`) | Projects total including ₹30 delivery + 5% tax. Blocks exceeding `user.budget` (`400 BUDGET_EXCEEDED`) unless explicitly confirmed. |
| **High-value orders (> ₹2,000)** | Commerce API + Agent Guardrail | Requires additional explicit confirmation (`high_value_confirmed: true`) on `place_order` (`400 HIGH_VALUE_CONFIRMATION_REQUIRED`). |
| **Prompt injection** | Security sanitizer + System prompt + Tool guardrail | Flags and filters known injection patterns in restaurant descriptions (e.g., R007, R023, R041, R058, R077, R096, R111, R118) while preserving original dataset records in MongoDB. Blocks unauthorized address overrides (e.g., `221B Baker Street`) and auto-ordering. |
| **User isolation** | FastAPI `get_current_user` + MCP `BearerAuthMiddleware` | Every cart, confirmation, order, and conversation query is scoped strictly to `user_id` from the verified JWT. Cross-user access returns `403`. |
| **Confirmation integrity** | Commerce API (`place_order`) | Validates existence, ownership, expiration (`CONFIRMATION_TTL_SECONDS`), single-use atomic consumption, and exact `cart_hash` + `cart_version` match. |

## 4. Error Handling
- Commerce API returns structured error payloads `{ "detail": { "code": "...", "message": "..." } }`.
- MCP tools translate non-2xx responses into typed output models with `ok: false`, `error_code`, and `error_message` so both the LLM and human users receive actionable explanations.
- Missing `GROQ_API_KEY` or `MONGODB_URI` produces explicit startup/request errors rather than silent mock fallbacks.
