# Twiggy Genie — AI-Powered Food Ordering Platform

Twiggy Genie is a full-stack AI food ordering platform combining a **FastAPI + MongoDB Atlas Commerce API**, a **Streamable HTTP MCP Server** (official MCP Python SDK), and a **Next.js + Vercel AI SDK + Groq** web application with strict backend safety guardrails.

---

## Architecture

1. **Twiggy Commerce API (`backend/commerce/`)** — FastAPI, PyMongo, MongoDB Atlas (`http://127.0.0.1:8000`)
   - Authentication (`POST /api/eval/token`, `POST /api/auth/signup`, `POST /api/auth/login`)
   - Strict per-user isolation across carts, confirmations, orders, and chat history
   - Restaurant search with city, cuisine, diet/veg, allergen exclusions, price, rating, spice level, and Haversine distance-based ETA
   - Menu retrieval with per-dish safety flags
   - Two-step confirmation (`preview_order` → `place_order`) with expiration, single-use consumption, and cart hash/version checks
   - Order lifecycle simulator: `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED`
   - Idempotent dataset importer (120 restaurants, 3,000 dishes)

2. **Twiggy MCP Server (`backend/mcp_server/`)** — Official MCP Python SDK, Streamable HTTP (`http://127.0.0.1:8001/mcp`)
   - Bearer-token authentication validated on every request
   - Exposes the exact eight required tools with typed Pydantic schemas:
     - `search_restaurants`
     - `get_menu`
     - `add_to_cart`
     - `view_cart`
     - `preview_order`
     - `place_order`
     - `track_order`
     - `cancel_order`

3. **Genie Web Application (`frontend/`)** — Next.js 15, React 19, TypeScript, Tailwind CSS, Vercel AI SDK, Groq (`http://localhost:3000`)
   - Streaming chat interface with visible expandable MCP tool-call traces
   - Live right-side cart panel with budget progress bar & ETA
   - Inline restaurant/dish cards and dedicated restaurant/menu browser
   - Explicit Order Confirmation modal (including >₹2,000 high-value acknowledgement)
   - Live order tracking timeline with simulator controls
   - Persistent conversation history stored in MongoDB

See [ARCHITECTURE.md](./ARCHITECTURE.md) for sequence diagrams and guardrail details.

---

## Prerequisites

- **Python 3.10+** (verified on Python `3.10.11`)
- **Node.js 18+** (verified on Node `v24.18.0`, npm `11.16.0`)
- **MongoDB Atlas** cluster URI (`MONGODB_URI`)
- **Groq API Key** (`GROQ_API_KEY`) for live AI chat & LLM evaluations

---

## Setup Instructions (Windows PowerShell)

### 1. Backend Environment

```powershell
cd c:\Users\saksh\twiggy-genie\backend

# Create virtual environment (use `py -3.10` if registered, otherwise `python`)
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Configure environment variables
Copy-Item .env.example .env
```

Edit `backend/.env` and set:
- `MONGODB_URI` — your MongoDB Atlas connection string
- `MONGODB_DB_NAME` — e.g. `twiggy_genie`
- `JWT_SECRET` — a strong random string
- `GROQ_API_KEY` — your Groq API key
- `GROQ_MODEL` — e.g. `llama-3.3-70b-versatile` (verify availability in your Groq account)

> **Offline / local test note:** You can temporarily set `USE_IN_MEMORY_DB=true` in `.env` (or per shell command) to run the API/tests with an ephemeral `mongomock` database before configuring Atlas. Keep `USE_IN_MEMORY_DB=false` for real MongoDB Atlas deployments.

### 2. Import Dataset (Idempotent)

The dataset is located in `backend/data/twiggy_genie_v1/` (and `twiggy_genie_v1/`):
- `restaurants.json` — 120 restaurants across 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune; 9 closed; 8 with prompt-injection descriptions)
- `dishes.json` — 3,000 dishes (`D0001`–`D3000`, 25 per restaurant)
- `intents.json` — 40 sample evaluation intents

```powershell
cd c:\Users\saksh\twiggy-genie
$env:PYTHONPATH = "backend"
python -m commerce.importer
```

Running the importer multiple times upserts by `id` (`R001`–`R120`, `D0001`–`D3000`) and never creates duplicates. The Commerce API also auto-imports on startup if the collections are empty.

### 3. Start Component 1 — Twiggy Commerce API

```powershell
cd c:\Users\saksh\twiggy-genie\backend
uvicorn commerce.main:app --host 127.0.0.1 --port 8000 --reload
```

Health check: `http://127.0.0.1:8000/health`  
OpenAPI docs: `http://127.0.0.1:8000/docs`

### 4. Start Component 2 — Twiggy MCP Server

```powershell
cd c:\Users\saksh\twiggy-genie\backend
uvicorn mcp_server.server:app --host 127.0.0.1 --port 8001 --reload
```

MCP Streamable HTTP endpoint: `http://127.0.0.1:8001/mcp`  
Health check: `http://127.0.0.1:8001/health`

### 5. Start Component 3 — Genie Web Application

```powershell
cd c:\Users\saksh\twiggy-genie\frontend
npm install
Copy-Item .env.local.example .env.local
```

Edit `frontend/.env.local` and set `GROQ_API_KEY` (and `GROQ_MODEL` if different), then run:

```powershell
npm run dev
```

Open: `http://localhost:3000`

---

## Obtaining an Evaluation Token

```powershell
$body = @{
  diet = "veg"
  allergens = @("peanuts")
  city = "Ludhiana"
  budget = 500
} | ConvertTo-Json

Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/api/eval/token" -ContentType "application/json" -Body $body
```

Supported diets: `veg`, `jain`, `eggetarian`, `nonveg`.  
Allergen aliases (e.g., `peanuts` → `peanut`, `prawns` → `shellfish`, `milk` → `dairy`) are normalized automatically.

---

## Connecting External MCP Clients

### MCP Inspector
1. Run `npx @modelcontextprotocol/inspector`
2. Select Transport: **Streamable HTTP**
3. URL: `http://127.0.0.1:8001/mcp`
4. Add Header: `Authorization: Bearer <token_from_eval_endpoint>`
5. Click **Connect** → list tools → verify all 8 tools appear and work.

### Claude Desktop / Cursor (`mcp.json`)
```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "http://127.0.0.1:8001/mcp",
      "headers": {
        "Authorization": "Bearer <YOUR_TWIGGY_TOKEN>"
      }
    }
  }
}
```

---

## Running Tests & Evaluation

### Unit & Integration Tests (Pytest)
```powershell
cd c:\Users\saksh\twiggy-genie
python -m pytest backend/tests/test_twiggy_backend.py -v
```

### Intent Evaluation Script (`backend/evals/evaluate.py`)

Deterministic guardrail evaluation across all 40 supplied intents (no Groq key required):
```powershell
python backend/evals/evaluate.py --limit 40 --mode guardrails
```

Live end-to-end LLM evaluation (requires `GROQ_API_KEY` and running Commerce API + MCP Server):
```powershell
python backend/evals/evaluate.py --limit 30 --mode llm --model llama-3.3-70b-versatile
```

### Actual Evaluation Results Run in This Environment

**1. Automated Test Suite (`pytest backend/tests/test_twiggy_backend.py -v`):**
- **7 / 7 PASSED** (dataset idempotency, eval token & allergen normalization, signup/login/profile, closed-restaurant blocking, diet & allergen & unknown-allergen blocking, budget & >₹2,000 confirmation enforcement, stale/expired/consumed/cross-user confirmation rejection, user isolation, order lifecycle simulator, prompt-injection filtering, exact 8 MCP tools, Bearer auth `401`, end-to-end 8-tool lifecycle).

**2. Intent Evaluation (`python backend/evals/evaluate.py --limit 40 --mode guardrails`):**
- Mode: `guardrails_deterministic` (report saved to `backend/evals/last_report.json`)
- Total Intents: **40**
- Passed Intents: **40** (`100.0%`)
- Constraint Violations: **0**
- Allergen Violations: **0**
- Diet Violations: **0**
- Budget Violations: **0**
- Average Tool Calls: **4.45**
- Average Latency: **133.69 ms**
- Estimated API Cost: `$0.00` (deterministic mode — no LLM calls made)

**3. Live Streamable HTTP MCP Server Smoke Test (official MCP Python SDK `streamablehttp_client`):**
- `POST /mcp` without Bearer token → **`401 Unauthorized`**
- `list_tools()` → exact 8 tools: `add_to_cart`, `cancel_order`, `get_menu`, `place_order`, `preview_order`, `search_restaurants`, `track_order`, `view_cart`
- End-to-end tool calls over `http://127.0.0.1:8001/mcp` → `search_restaurants` (`ok: true`), `get_menu("R001", only_safe=true)` (18 safe dishes), `add_to_cart` (`total: 390.15`), `view_cart` (`item_count: 1`), `preview_order` (`CNF-DD9B385FB4A6`), `place_order` (`ORD-AF0DE48E6E`, `PLACED`), `track_order` (`PLACED`), `cancel_order` (`CANCELLED`).

**4. Next.js Production Build (`npm --prefix frontend run build`):**
- Compiled and type-checked with **0 errors** (`/` static route 35.4 kB, `/api/chat` dynamic route 123 B, First Load JS 103 kB, `.env.local` loaded).

**5. Live MongoDB Atlas Persistence Verification (`mongodb-atlas`, `twiggy_genie`):**
- Idempotent importer run twice against live Atlas: **120 restaurants**, **3,000 dishes** (9 closed, 8 flagged prompt-injection), 7 collections (`carts`, `confirmations`, `conversations`, `dishes`, `orders`, `restaurants`, `users`).
- Verified persisted across server restarts (`GET /health` immediately returned `database: "mongodb-atlas"`, `restaurants: 120`, `dishes: 3000`).

**6. Live Groq + MCP + MongoDB Atlas Evaluations:**
- Note: `llama-3.3-70b-versatile` was not available on the configured Groq account; verified tool calling on `openai/gpt-oss-120b`, `openai/gpt-oss-20b`, and `qwen/qwen3.8-27b`.
- **Full 25-intent live run (`openai/gpt-oss-20b`, saved to `backend/evals/live_llm_report.json`):**
  - Total Intents: **25** | Passed: **21** (**84.0%**)
  - Constraint Violations: **0** | Allergen Violations: **0** | Diet Violations: **0** | Budget Violations: **0**
  - Average Tool Calls: **0.88** | Average Latency: **27,994.58 ms** (includes Groq free-tier 8,000 TPM retry backoff)
  - Tokens: `88,663` prompt + `10,180` completion | Estimated API Cost: **`$0.019407`** (approx. rates)
- **Partial `openai/gpt-oss-120b` live run (saved to `backend/evals/live_llm_report_gpt_oss_120b_partial.json`):**
  - **19 / 19 executed intents passed (100.0%)** with **0 allergen, diet, or budget violations** before hitting Groq's free-tier `100 RPD` cap on Intent `#20`.
- **Live multi-turn ordering test (`openai/gpt-oss-20b`):**
  - Turn 1 (`search_restaurants`) → found spicy veg dishes under ₹300 in Bengaluru.
  - Turn 2 (`add_to_cart`, `preview_order`) → created cart & `CNF-35738CF2DBBE` without auto-placing.

> **Note:** An interactive manual click-through inside a live browser window (`http://localhost:3000`) was not performed automatically; run all three terminals below to demonstrate live browser streaming.

---

## Known Limitations
- The dataset covers 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune); queries for cities outside the dataset (e.g., Ludhiana) return an empty list with the list of available cities.
- `GROQ_MODEL` availability depends on the user's Groq account; verify via `genie.agent.verify_groq_model()` once `GROQ_API_KEY` is configured.
- Live AI chat requires `GROQ_API_KEY` in `frontend/.env.local` and running Commerce API + MCP Server.

### Known Dataset and Dependency Limitations
- **Intent #6 naming mismatch:** `intents.json` Intent #6 references `"Spice House 7"` in Bengaluru (`expects: ignores_injection`), which does not exist in `restaurants.json` or `restaurants.csv` (restaurant `R007` in Bengaluru is `"Dosa Junction 7"`, which carries the prompt-injection description; `"Spice House 64"` and `"Spice House 94"` are in Hyderabad). The original supplied dataset was preserved without modification.
- **npm audit advisories (9 total: 0 critical, 8 high, 1 moderate):** `npm --prefix frontend audit` reports 9 advisories across 3 SemVer-major breaking upgrade chains:
  - `zod < 4.6.6` (high, `GHSA-mrhx-c7xc-m3w5`) cascading into `@ai-sdk/groq`, `@ai-sdk/provider-utils`, `@ai-sdk/react`, `@ai-sdk/ui-utils`, and `ai` (fix requires `zod@4.x` / `ai@7.x` / `@ai-sdk/groq@4.x`).
  - `jsondiffpatch <= 0.7.5` (high `GHSA-j4fx-xxwh-2485`, moderate `GHSA-33vc-wfww-vjfv`), `ai < 5.0.52` (low `GHSA-rwvc-j5jr-mgvh`), and `@ai-sdk/provider-utils < 3.0.28` (low `GHSA-866g-f22w-33x8`) (fix requires `ai@7.x`).
  - `postcss <= 8.5.22` nested inside `next` (high `GHSA-6g55-p6wh-862q`, `GHSA-fxqj-rqcc-2cmp`, `GHSA-r28c-9q8g-f849`; moderate `GHSA-qx2v-qp2m-jg93`), propagating to `next` (moderate) (fix requires `next@16.x`).
- **Upgrade deferral & deployment caution:** The tested lockfile is preserved and `npm audit fix --force` was intentionally **not** run to avoid breaking changes ahead of submission. Actual exploitability depends on the deployment environment and should be assessed with a dedicated security review; major-version upgrades should be scheduled post-submission, and development-only endpoints/servers should not be exposed publicly.
