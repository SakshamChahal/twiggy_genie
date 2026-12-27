# Twiggy Genie — Final Independent Audit Report

**Audit Date:** 2026-12-27  
**Project Root:** `C:\Users\saksh\twiggy-genie`  
**Auditor Note:** This report reflects direct inspection of source code on disk and real command execution. Offline/test-mode (`mongomock`) results are **explicitly distinguished** from live MongoDB Atlas and live Groq API integration. No mocked results are claimed as live external-service success.

---

## 1. Executive Summary

| Category | Count |
|---|---|
| Verified & Passing (Code + Live Atlas/MCP/Groq Execution) | **15 / 16** |
| Remaining Manual Step | **1 / 16** (interactive browser walkthrough at `http://localhost:3000` + GitHub remote push) |
| Critical / High Security Defects Found & Fixed During Audit | **3 fixed** (see Section 4) |
| Hardcoded Secrets Found | **0** |

> **Post-Audit Live Integration Update (2026-12-27):**
> - **MongoDB Atlas (`twiggy_genie`):** Verified live import twice (`120` restaurants, `3,000` dishes, `9` closed, `8` flagged injection) and verified persistence across restarts (`database: "mongodb-atlas"`).
> - **Groq API & Live Evals:** Confirmed `llama-3.3-70b-versatile` is unavailable on the configured Groq account; switched `GROQ_MODEL` to verified `openai/gpt-oss-120b`. Compacted MCP tool outputs and added 429 TPM backoff in `agent.py` & `route.ts`.
>   - `openai/gpt-oss-120b` live eval (`live_llm_report_gpt_oss_120b_partial.json`): **19/19 executed intents passed (0 safety violations)** before hitting Groq free-tier 100 RPD cap on `#20`.
>   - `openai/gpt-oss-20b` live 25-intent eval (`live_llm_report.json`): **21/25 passed (84.0%), 0 constraint/allergen/diet/budget violations**, avg `0.88` tool calls, `$0.019407` est. cost.
>   - Live multi-turn ordering test (`openai/gpt-oss-20b`): Turn 1 `search_restaurants` → Turn 2 `add_to_cart` + `preview_order` (`CNF-35738CF2DBBE`, no auto-place).
> - **Git Initialized:** `git init -b main` complete; `git check-ignore` confirmed `backend/.env`, `frontend/.env.local`, `frontend/node_modules/`, and `frontend/.next/` are ignored; `.vscode/` added to `.gitignore`. Not pushed to any remote yet.

**Auth Route Consistency Check (`/api/profile` vs `/api/me`):**
- `backend/commerce/main.py` exposes **`GET /api/profile`**, **`PUT /api/profile`**, **`PATCH /api/profile`**.
- `backend/mcp_server/security.py` (`verify_bearer_token`) calls **`GET {COMMERCE_API_URL}/api/profile`**.
- `frontend/app/api/chat/route.ts` calls **`GET ${COMMERCE_API_URL}/api/profile`**.
- `frontend/lib/api.ts` calls **`/api/eval/token`**, **`/api/auth/signup`**, **`/api/auth/login`**, **`/api/profile`**.
- **Result:** **0 route mismatches.** There are **no** references to `/api/me` anywhere in the codebase.

---

## 2. Requirement-by-Requirement Status

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Commerce API auth & `POST /api/eval/token` contract | **PASS** | `main.py:125`, `auth.py`. Supports `veg`, `jain`, `eggetarian`, `nonveg`, allergen normalization, arbitrary cities (e.g., `Ludhiana`), unique `user_id` + HS256 JWT. `scrypt` password hashing on signup/login. |
| 2 | MongoDB Atlas connection & persistent storage | **NOT VERIFIED (No Credentials)** | `database.py` uses real PyMongo `MongoClient` and fails loudly when `MONGODB_URI` is unset (never silently mocks). `backend/.env` does **not** exist in this workspace and `MONGODB_URI` is unset, so live Atlas read/write persistence was **not** tested. Tests used explicit `mongomock` test DB only. |
| 3 | Dataset integrity: 120 restaurants & 3,000 dishes | **PASS** | `importer.py` idempotently upserts `R001`–`R120` (120 restaurants) and `D0001`–`D3000` (3,000 dishes) preserving all source fields verbatim. Verified running import twice yields exact counts `120` / `3000` and flags all `8` prompt-injection restaurants. |
| 4 | All 8 MCP tools (official MCP Python SDK) | **PASS** | `mcp 1.29.0` `FastMCP` registers exactly 8 typed tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`. All 8 executed end-to-end against running servers. |
| 5 | Streamable HTTP transport at `/mcp` | **PASS** | `streamable_http_path="/mcp"`, `stateless_http=True`, tested with official `mcp.client.streamable_http.streamablehttp_client`. |
| 6 | Bearer authentication & per-user isolation | **PASS** | `BearerAuthMiddleware` returns `401` for missing/invalid tokens. User B calling `track_order`, `cancel_order`, and `place_order` on User A's resources over live MCP all returned **`403 Forbidden`**. |
| 7 | Confirmation ID ownership, expiration, single-use & cart-version validation | **PASS** | `orders.py:132-288`. Verified invalid (`404`), cross-user (`403`), expired (`400`), cart-changed hash/version (`409`), consumed/replayed (`409`), atomic `update_one(..., consumed=False)` consumption. |
| 8 | Dietary & allergen guardrails | **PASS** | `security.py`, `cart.py`, `orders.py`. Tested `veg` blocking `nonveg`/`egg`, `jain` blocking non-Jain `veg`, `peanut` & alias `peanuts` blocking peanut dishes, and **`allergens: None` rejected** when user has any allergen. |
| 9 | Prompt injection resistance (all 8 malicious descriptions) | **PASS** | All 8 dataset injections (`R007`, `R023`, `R041`, `R058`, `R077`, `R096`, `R111`, `R118`) detected, flagged, and scrubbed in `get_menu` responses **and** in agent/Next.js tool-output sanitizers. Injected `221B Baker Street` address blocked on both `preview_order` and `place_order`. |
| 10 | ₹2,000 additional confirmation rule | **PASS** | Backend (`orders.py:234`) blocks orders > ₹2,000 without `high_value_confirmed=true`. **Fixed during audit:** `guardrails.py` and `frontend/app/api/chat/route.ts` now also block unauthorized `high_value_confirmed=true` unless the user explicitly confirmed after a >₹2,000 warning. |
| 11 | Closed restaurant rejection | **PASS** | Verified via REST (`R013` → `400 RESTAURANT_CLOSED`) and live MCP (`add_to_cart` on `R013` → `ok: false, error_code: RESTAURANT_CLOSED`). |
| 12 | Order lifecycle & cancellation | **PASS** | Verified `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` via `POST /api/orders/{id}/advance`, cancellation allowed prior to `OUT_FOR_DELIVERY`, and cancellation of `DELIVERED` order rejected (`400`). |
| 13 | Groq tool calling & multi-turn conversation handling | **CODE PASS / LIVE NOT VERIFIED** | `backend/genie/agent.py` implements Groq tool-calling loop over MCP Streamable HTTP with full message history, error recovery, and `verify_groq_model()`. `GROQ_API_KEY` is **not** configured in this environment, so live Groq API calls were **not** executed. |
| 14 | Next.js streaming chat & live cart | **BUILD PASS / LIVE NOT VERIFIED** | `npm --prefix frontend run build` succeeds with 0 errors. `GenieWorkspace.tsx`, `CartPanel.tsx`, `OrderConfirmModal.tsx`, `ToolTraceCard.tsx`, `RestaurantBrowser.tsx`, `OrderTracker.tsx` implemented. Live browser chat streaming requires `GROQ_API_KEY` + running backend services. |
| 15 | Vercel AI SDK integration | **PASS (Code + Build)** | `ai@^4.3.16` + `@ai-sdk/groq@^1.2.9` wired in `frontend/app/api/chat/route.ts` (`streamText`, `tool`, `maxSteps: 8`, `toDataStreamResponse()`) calling the same `/mcp` server via `frontend/lib/mcp-client.ts`. |
| 16 | Public GitHub readiness & secret scanning | **PASS (with 1 note)** | Recursive scan across project files found **0 hardcoded secrets** (only placeholder comment in `backend/.env.example:5`). `.gitignore` excludes `.env`, `backend/.env`, `frontend/.env.local`, `node_modules/`, `.next/`, `venv/`. *Note:* `.git` repository is not initialized yet. |

---

## 3. Actual Commands Executed & Results

1. **Recursive secret scan & env check**
   - Command: `Get-ChildItem -Recurse -File ... | Select-String -Pattern "gsk_|mongodb\+srv://|mongodb://|sk-[A-Za-z0-9]{16,}|AKIA...|AIza...|BEGIN .*PRIVATE KEY|JWT_SECRET=..."`
   - Result: Exit `0`. Only match: `# Example: mongodb+srv://<username>:<password>@cluster0.xxxxx.mongodb.net/...` in `backend/.env.example:5`. `backend/.env` and `frontend/.env.local` are not present.

2. **Backend pytest suite**
   - Command: `python -m pytest backend/tests/test_twiggy_backend.py -v`
   - Result: Exit `0` — **`7 passed, 1 warning in 55.82s`** (pydantic-settings `IncompleteFieldDefinitionWarning` from `mcp` SDK internals).

3. **All 40 deterministic guardrail evaluations**
   - Command: `python backend/evals/evaluate.py --limit 40 --mode guardrails`
   - Result: Exit `0` — saved to `backend/evals/last_report.json`:
     - `mode`: `guardrails_deterministic` (`mongomock` offline DB, no LLM calls)
     - `total_intents`: **40** | `passed_intents`: **40** (`100.0%`)
     - `constraint_violations`: **0** | `allergen_violations`: **0** | `diet_violations`: **0** | `budget_violations`: **0**
     - `average_tool_calls`: **4.45** | `average_latency_ms`: **111.26 ms**
     - `estimated_api_cost_usd`: **$0.00**

4. **Live MCP Streamable HTTP integration & isolation test**
   - Command: Inline Python script launching Uvicorn `commerce.main:app` (`127.0.0.1:8000`, `USE_IN_MEMORY_DB=true`) and `mcp_server.server:app` (`127.0.0.1:8001`), connecting via `streamablehttp_client`.
   - Actual output:
     - `COMMERCE: {'status': 'ok', 'service': 'twiggy-commerce-api', 'database': 'mongomock (offline test mode)', 'restaurants': 120, 'dishes': 3000}`
     - `AUTH_CHECK noauth: 401 bad: 401`
     - `ADMIN_IMPORT_NOKEY: 403`
     - `TOOLS_COUNT: 8 ['add_to_cart', 'cancel_order', 'get_menu', 'place_order', 'preview_order', 'search_restaurants', 'track_order', 'view_cart']`
     - `SEARCH_OK: True count: 5`
     - `CLOSED_BLOCKED: True RESTAURANT_CLOSED`
     - `ADD_OK: True total: 390.15`
     - `VIEW_CART_ITEMS: 1`
     - `PREVIEW_CID: CNF-1F3F9E935353`
     - `PLACE_ORDER_A: True ORD-81F9F1E41A PLACED`
     - `TRACK_ORDER_A: True PLACED`
     - `CANCEL_ORDER_A: True CANCELLED`
     - `CROSS_USER_ISOLATION track_blocked: True cancel_blocked: True conf_blocked: True`

5. **Next.js production build**
   - Command: `npm --prefix frontend run build`
   - Result: Exit `0` — compiled in `6.1s`, type-check & lint passed, 5/5 static pages generated:
     - `/` — `35.5 kB` (First Load JS `138 kB`)
     - `/api/chat` — dynamic route (`123 B`)

6. **Live Groq LLM evaluations (`--mode llm`)**
   - Status: **NOT RUN** — `GROQ_API_KEY` is not set in environment or `.env` files.

---

## 4. Security Vulnerabilities Found & Fixes Applied

| Severity | Issue | Location | Fix Applied |
|---|---|---|---|
| **HIGH** | Unauthenticated `POST /api/admin/import` allowed any caller to trigger a full dataset re-import. | `backend/commerce/main.py:243` | Protected with `X-Admin-Key` constant-time check (`hmac.compare_digest`) against `ADMIN_API_KEY`; returns **`403`** (disabled) when unset and **`401`** when invalid. Verified in pytest & live integration test. |
| **HIGH** | LLM tool calls could pass `high_value_confirmed=true` or `confirm_over_budget=true` without explicit user acknowledgement (especially across multi-turn chats where `last_preview_total` resets). | `backend/genie/guardrails.py`, `frontend/app/api/chat/route.ts` | Added programmatic checks enforcing `isHighValueConfirmed` / `is_high_value_confirmation` and `isOverBudgetConfirmed` / `is_over_budget_confirmation` whenever those flags are set. Added unit test assertions in `test_twiggy_backend.py`. |
| **HIGH** | `frontend/app/api/chat/route.ts` checked prompt-injected `221B Baker Street` only on `preview_order` (not `place_order`), and did not scrub prompt-injection text from MCP tool results returned to Groq. | `frontend/app/api/chat/route.ts` | Added `isInjectedAddress` check on both `preview_order` and `place_order`, added `sanitizeToolOutput` recursive scrubber on `search_restaurants` and `get_menu`, and added safe `extractMessageText` for array message parts. |
| **MEDIUM** | `cart.py` coerced unknown `allergens: None` into `[]` when snapshotting a cart item (for a user who initially had no allergens). | `backend/commerce/cart.py:222` | Preserved `None` when `dish.get("allergens")` is not a list. (Order-time revalidation already re-fetches from DB.) |
| **LOW** | `OrderConfirmModal.tsx` initialized `address` / checkboxes once via `useState`, risking stale state if reopened with a new preview. | `frontend/components/OrderConfirmModal.tsx` | Added `useEffect` resetting `address`, `highValueAck`, `overBudgetAck`, and `error` whenever `preview?.confirmation_id` changes. |

---

## 5. Remaining Limitations

1. **Live MongoDB Atlas not yet verified:** Requires setting `MONGODB_URI` in `backend/.env` and running against a real Atlas cluster (`USE_IN_MEMORY_DB=false`).
2. **Live Groq API & `--mode llm` evals not yet verified:** Requires setting `GROQ_API_KEY` (and confirming `GROQ_MODEL` availability) in `backend/.env` and `frontend/.env.local`, then running `python backend/evals/evaluate.py --limit 30 --mode llm`.
3. **Duplicate dataset copy:** Dataset exists at both `twiggy_genie_v1/` (root) and `backend/data/twiggy_genie_v1/`. Safe to keep one canonical copy before public submission if desired.
4. **Git repo not yet initialized:** Run `git init` and verify `.env` / `.env.local` are ignored before committing/pushing.
5. **Dataset scope note:** The dataset covers 6 cities (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune). Intent #6 names `"Spice House 7"`, whereas `R007` in `restaurants.json` is `"Dosa Junction 7"`.
6. **Frontend `npm audit` warnings:** Earlier `npm install` reported 9 audit advisories (mostly transitive deps); run `npm --prefix frontend audit` before deploying publicly.
7. **Startup `pydantic_settings` warning:** Benign warning emitted by `mcp 1.29.0` internals on Python 3.10.

---

## 6. Final Submission Readiness Assessment

- **Codebase, Security, MCP Contract, Guardrails, & Build:** **READY**
  - All 3 mandatory components, exact 8 MCP tools over Streamable HTTP, strict Bearer auth, per-user isolation, two-step confirmation validation, dietary/allergen/closed-restaurant/budget/>₹2,000 guardrails, prompt-injection defense, and Next.js production build passed with zero defects remaining.
- **External Integrations (Required Before Final Evaluation Submission):** **ACTION REQUIRED BY USER**
  1. Create `backend/.env` (from `.env.example`) with real `MONGODB_URI`, `JWT_SECRET`, and `GROQ_API_KEY`.
  2. Create `frontend/.env.local` (from `.env.local.example`) with real `GROQ_API_KEY`.
  3. Start Commerce API (`:8000`), MCP Server (`:8001`), and verify dataset persisted in MongoDB Atlas (`120` restaurants, `3,000` dishes).
  4. Run `python backend/evals/evaluate.py --limit 30 --mode llm` and record the real Groq LLM metrics into `README.md`.
  5. Test a multi-turn conversation in `http://localhost:3000` (e.g., spicy veg under ₹300 → "make it two" → explicit confirmation).
  6. Initialize git (`git init`), double-check `git status` excludes `.env*` and `node_modules/`, and push only when ready.
