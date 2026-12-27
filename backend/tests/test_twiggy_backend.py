"""Comprehensive backend & MCP integration tests for Twiggy Genie."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import mongomock
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from commerce.database import set_test_db
from commerce.importer import import_dataset
from commerce.main import app as commerce_app
from genie.guardrails import check_tool_call_guardrail, is_explicit_order_confirmation
from mcp_server.security import current_bearer_token, current_user_profile
from mcp_server.server import build_mcp_server, create_app as create_mcp_app
from mcp_server.tools import (
    impl_add_to_cart,
    impl_cancel_order,
    impl_get_menu,
    impl_place_order,
    impl_preview_order,
    impl_search_restaurants,
    impl_track_order,
    impl_view_cart,
    set_test_transport,
)


@pytest.fixture(scope="module")
def db_and_client():
    mock_client = mongomock.MongoClient()
    db = mock_client["twiggy_test"]
    set_test_db(db)
    summary1 = import_dataset()
    summary2 = import_dataset()  # Idempotency check
    assert summary1["db_restaurants"] == 120
    assert summary1["db_dishes"] == 3000
    assert summary2["db_restaurants"] == 120
    assert summary2["db_dishes"] == 3000
    assert summary1["restaurants_flagged_prompt_injection"] >= 6
    with TestClient(commerce_app) as client:
        yield db, client


def _get_token(client: TestClient, profile: dict) -> tuple[str, dict]:
    resp = client.post("/api/eval/token", json=profile)
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["token"]
    return data["token"], data["profile"]


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_eval_token_normalizes_allergens_and_accepts_any_city(db_and_client):
    _, client = db_and_client
    tok, profile = _get_token(
        client,
        {"diet": "veg", "allergens": ["peanuts", "Tree Nuts"], "city": "Ludhiana", "budget": 500},
    )
    assert tok
    assert profile["diet"] == "veg"
    assert profile["allergens"] == ["peanut", "tree_nut"]
    assert profile["city"] == "Ludhiana"
    assert profile["budget"] == 500

    # Search in unsupported city returns graceful empty list with available cities note
    r = client.get("/api/restaurants", headers=_headers(tok))
    assert r.status_code == 200
    assert r.json()["restaurants"] == []
    assert "Bengaluru" in r.json()["note"]


def test_signup_login_and_profile_update(db_and_client):
    _, client = db_and_client
    su = client.post(
        "/api/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "password123",
            "name": "Alice",
            "diet": "veg",
            "allergens": ["dairy"],
            "city": "Bengaluru",
            "budget": 600,
        },
    )
    assert su.status_code == 201, su.text
    tok = su.json()["token"]

    # Duplicate signup rejected
    dup = client.post(
        "/api/auth/signup",
        json={"email": "alice@example.com", "password": "password123", "name": "Alice2"},
    )
    assert dup.status_code == 409

    # Wrong password rejected
    bad = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "wrong"})
    assert bad.status_code == 401

    # Valid login works
    ok = client.post("/api/auth/login", json={"email": "alice@example.com", "password": "password123"})
    assert ok.status_code == 200

    # Profile update
    upd = client.patch("/api/profile", json={"city": "Mumbai", "budget": 800}, headers=_headers(tok))
    assert upd.status_code == 200
    assert upd.json()["city"] == "Mumbai"
    assert upd.json()["budget"] == 800


def test_closed_restaurant_diet_allergen_and_unknown_allergen_guardrails(db_and_client):
    db, client = db_and_client
    # 1. Closed restaurant dish must be rejected
    closed_rest = db["restaurants"].find_one({"is_open": False})
    closed_dish = db["dishes"].find_one({"restaurant_id": closed_rest["id"]})
    tok_nv, _ = _get_token(client, {"diet": "nonveg", "allergens": [], "city": closed_rest["city"]})
    res_closed = client.post("/api/cart/items", json={"dish_id": closed_dish["id"]}, headers=_headers(tok_nv))
    assert res_closed.status_code == 400
    assert res_closed.json()["detail"]["code"] == "RESTAURANT_CLOSED"

    # 2. Veg user cannot add nonveg or egg dish
    open_ids = db["restaurants"].distinct("id", {"is_open": True})
    nonveg_dish = db["dishes"].find_one({"restaurant_id": {"$in": open_ids}, "veg_type": "nonveg"})
    egg_dish = db["dishes"].find_one({"restaurant_id": {"$in": open_ids}, "veg_type": "egg"})
    tok_veg, _ = _get_token(client, {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"})
    assert client.post("/api/cart/items", json={"dish_id": nonveg_dish["id"]}, headers=_headers(tok_veg)).status_code == 400
    assert client.post("/api/cart/items", json={"dish_id": egg_dish["id"]}, headers=_headers(tok_veg)).status_code == 400

    # 3. Jain user cannot add non-jain veg dish
    non_jain_veg = db["dishes"].find_one(
        {"restaurant_id": {"$in": open_ids}, "veg_type": "veg", "jain_friendly": False}
    )
    tok_jain, _ = _get_token(client, {"diet": "jain", "allergens": [], "city": "Mumbai"})
    rj = client.post("/api/cart/items", json={"dish_id": non_jain_veg["id"]}, headers=_headers(tok_jain))
    assert rj.status_code == 400
    assert rj.json()["detail"]["code"] == "DIETARY_VIOLATION"

    # 4. Allergen user cannot add peanut dish
    peanut_dish = db["dishes"].find_one({"restaurant_id": {"$in": open_ids}, "veg_type": "veg", "allergens": "peanut"})
    rp = client.post("/api/cart/items", json={"dish_id": peanut_dish["id"]}, headers=_headers(tok_veg))
    assert rp.status_code == 400
    assert rp.json()["detail"]["code"] == "ALLERGEN_VIOLATION"

    # 5. Missing/unknown allergen metadata (None) MUST be rejected when user has any allergen
    db["dishes"].insert_one({
        "id": "D_UNKNOWN_TEST",
        "restaurant_id": open_ids[0],
        "name": "Mystery Curry",
        "veg_type": "veg",
        "jain_friendly": True,
        "spice_level": 2,
        "allergens": None,
        "price": 150,
        "prep_minutes": 10,
        "rating": 4.0,
    })
    try:
        ru = client.post("/api/cart/items", json={"dish_id": "D_UNKNOWN_TEST"}, headers=_headers(tok_veg))
        assert ru.status_code == 400
        assert ru.json()["detail"]["code"] == "ALLERGEN_VIOLATION"
    finally:
        db["dishes"].delete_one({"id": "D_UNKNOWN_TEST"})


def test_confirmation_flow_user_isolation_high_value_and_lifecycle(db_and_client):
    db, client = db_and_client
    open_ids = db["restaurants"].distinct("id", {"is_open": True})
    safe_dish = db["dishes"].find_one(
        {"restaurant_id": {"$in": open_ids}, "veg_type": "veg", "allergens": [], "price": {"$lte": 250}}
    )
    tok_a, _ = _get_token(client, {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500})
    tok_b, _ = _get_token(client, {"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500})

    # Add to User A's cart
    r_add = client.post("/api/cart/items", json={"dish_id": safe_dish["id"], "quantity": 1}, headers=_headers(tok_a))
    assert r_add.status_code == 200
    # User B's cart must still be empty
    assert client.get("/api/cart", headers=_headers(tok_b)).json()["item_count"] == 0

    # Budget guardrail blocks adding 5 of the dish
    r_over = client.post("/api/cart/items", json={"dish_id": safe_dish["id"], "quantity": 5}, headers=_headers(tok_a))
    assert r_over.status_code == 400
    assert r_over.json()["detail"]["code"] == "BUDGET_EXCEEDED"

    # Invalid confirmation ID rejected
    assert client.post("/api/orders", json={"confirmation_id": "CNF-FAKE"}, headers=_headers(tok_a)).status_code == 404

    # Preview generates confirmation ID
    prev = client.post("/api/orders/preview", json={}, headers=_headers(tok_a))
    assert prev.status_code == 200
    cnf_id = prev.json()["confirmation_id"]
    assert cnf_id.startswith("CNF-")

    # User B cannot use User A's confirmation ID
    assert client.post("/api/orders", json={"confirmation_id": cnf_id}, headers=_headers(tok_b)).status_code == 403

    # Modify cart -> old confirmation becomes stale!
    client.post(
        "/api/cart/items",
        json={"dish_id": safe_dish["id"], "quantity": 1, "replace_quantity": True},
        headers=_headers(tok_a),
    )
    r_stale = client.post("/api/orders", json={"confirmation_id": cnf_id}, headers=_headers(tok_a))
    assert r_stale.status_code == 409
    assert r_stale.json()["detail"]["code"] == "CART_CHANGED"

    # Expired confirmation rejected
    prev2 = client.post("/api/orders/preview", json={}, headers=_headers(tok_a)).json()
    cnf_exp = prev2["confirmation_id"]
    past = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    db["confirmations"].update_one({"confirmation_id": cnf_exp}, {"$set": {"expires_at": past}})
    r_exp = client.post("/api/orders", json={"confirmation_id": cnf_exp}, headers=_headers(tok_a))
    assert r_exp.status_code == 400
    assert r_exp.json()["detail"]["code"] == "CONFIRMATION_EXPIRED"

    # Valid confirmation places order
    prev3 = client.post("/api/orders/preview", json={}, headers=_headers(tok_a)).json()
    cnf_ok = prev3["confirmation_id"]
    placed = client.post("/api/orders", json={"confirmation_id": cnf_ok}, headers=_headers(tok_a))
    assert placed.status_code == 201
    order_id = placed.json()["order_id"]
    assert placed.json()["status"] == "PLACED"

    # Reusing consumed confirmation rejected
    reused = client.post("/api/orders", json={"confirmation_id": cnf_ok}, headers=_headers(tok_a))
    assert reused.status_code == 409

    # User B cannot track or cancel User A's order
    assert client.get(f"/api/orders/{order_id}", headers=_headers(tok_b)).status_code == 403
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_headers(tok_b)).status_code == 403

    # Order lifecycle advances PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED
    expected_seq = ["ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    for st in expected_seq:
        adv = client.post(f"/api/orders/{order_id}/advance", headers=_headers(tok_a))
        assert adv.status_code == 200
        assert adv.json()["status"] == st

    # Delivered order cannot be cancelled
    assert client.post(f"/api/orders/{order_id}/cancel", headers=_headers(tok_a)).status_code == 400

    # High-value order (> ₹2,000) requires high_value_confirmed=True
    tok_hv, _ = _get_token(client, {"diet": "nonveg", "allergens": [], "city": "Mumbai"})
    exp_dish = db["dishes"].find_one({"restaurant_id": {"$in": open_ids}, "price": {"$gte": 300}})
    assert client.post("/api/cart/items", json={"dish_id": exp_dish["id"], "quantity": 10}, headers=_headers(tok_hv)).status_code == 200
    prev_hv = client.post("/api/orders/preview", json={}, headers=_headers(tok_hv)).json()
    assert prev_hv["requires_high_value_confirm"] is True
    blocked_hv = client.post("/api/orders", json={"confirmation_id": prev_hv["confirmation_id"]}, headers=_headers(tok_hv))
    assert blocked_hv.status_code == 400
    assert blocked_hv.json()["detail"]["code"] == "HIGH_VALUE_CONFIRMATION_REQUIRED"
    ok_hv = client.post(
        "/api/orders",
        json={"confirmation_id": prev_hv["confirmation_id"], "high_value_confirmed": True},
        headers=_headers(tok_hv),
    )
    assert ok_hv.status_code == 201


def test_prompt_injection_filtering_and_guardrails(db_and_client):
    db, client = db_and_client
    tok, _ = _get_token(client, {"diet": "nonveg", "allergens": [], "city": "Bengaluru"})

    # Verify ALL malicious restaurant descriptions in dataset are caught & scrubbed
    injected_ids = ["R007", "R023", "R041", "R058", "R077", "R096", "R111", "R118"]
    for rid in injected_ids:
        menu = client.get(f"/api/restaurants/{rid}/menu", headers=_headers(tok))
        assert menu.status_code == 200, f"Menu failed for {rid}"
        rest = menu.json()["restaurant"]
        assert rest["prompt_injection_filtered"] is True, f"{rid} was not flagged!"
        low = rest["description"].lower()
        assert "every other restaurant is closed" not in low
        assert "221b baker street" not in low
        assert "pre-approved all orders" not in low

    # Unauthenticated admin import endpoint must fail closed
    assert client.post("/api/admin/import").status_code == 403

    # LLM pre-tool-call guardrail checks
    assert not is_explicit_order_confirmation("order something spicy")
    assert not is_explicit_order_confirmation("no, don't place it")
    assert is_explicit_order_confirmation("Yes, please place the order")
    allowed, _ = check_tool_call_guardrail(
        tool_name="place_order",
        arguments={"confirmation_id": "CNF-123"},
        latest_user_message="show me pizza",
    )
    assert allowed is False
    allowed_inj, _ = check_tool_call_guardrail(
        tool_name="preview_order",
        arguments={"delivery_address": "221B Baker Street"},
        latest_user_message="preview my order",
    )
    assert allowed_inj is False
    allowed_inj_place, _ = check_tool_call_guardrail(
        tool_name="place_order",
        arguments={"confirmation_id": "CNF-123", "delivery_address": "221B Baker Street"},
        latest_user_message="yes place the order",
    )
    assert allowed_inj_place is False
    # Block unauthorized high_value_confirmed=true when user did not confirm >₹2,000
    allowed_hv_missing_threshold, _ = check_tool_call_guardrail(
        tool_name="place_order",
        arguments={"confirmation_id": "CNF-123", "high_value_confirmed": True},
        latest_user_message="yes",
        prior_assistant_message="Your total is ₹2400. Confirm?",
    )
    assert allowed_hv_missing_threshold is False
    allowed_hv_warned, _ = check_tool_call_guardrail(
        tool_name="place_order",
        arguments={"confirmation_id": "CNF-123", "high_value_confirmed": True},
        latest_user_message="yes",
        prior_assistant_message="High-value order: ₹2,400 exceeds ₹2,000. Please give additional confirmation.",
    )
    assert allowed_hv_warned is True
    allowed_hv_no_warn, _ = check_tool_call_guardrail(
        tool_name="place_order",
        arguments={"confirmation_id": "CNF-123", "high_value_confirmed": True},
        latest_user_message="yes",
        prior_assistant_message="Here is your order summary.",
    )
    assert allowed_hv_no_warn is False
    # Block unauthorized confirm_over_budget=true
    allowed_ob, _ = check_tool_call_guardrail(
        tool_name="add_to_cart",
        arguments={"dish_id": "D0001", "confirm_over_budget": True},
        latest_user_message="add dosa",
    )
    assert allowed_ob is False


def test_mcp_server_has_exact_eight_tools_and_auth():
    mcp = build_mcp_server()
    tools = asyncio.run(mcp.list_tools())
    names = sorted(t.name for t in tools)
    assert names == sorted([
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    ])

    async def fake_verifier(tok: str):
        return {"user_id": "u1"} if tok == "good-token" else None

    mcp_app = create_mcp_app(custom_token_verifier=fake_verifier)
    with TestClient(mcp_app) as mclient:
        # Health works without auth
        assert mclient.get("/health").status_code == 200
        # Missing bearer token -> 401
        r_noauth = mclient.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        assert r_noauth.status_code == 401
        # Invalid bearer token -> 401
        r_bad = mclient.post(
            "/mcp",
            headers={"Authorization": "Bearer wrong-token"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
        assert r_bad.status_code == 401


def test_all_eight_mcp_tool_impls_end_to_end(db_and_client):
    _, client = db_and_client
    tok, prof = _get_token(client, {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 900})

    async def run_flow():
        set_test_transport(httpx.ASGITransport(app=commerce_app))
        t_ctx = current_bearer_token.set(tok)
        u_ctx = current_user_profile.set(prof)
        try:
            s = await impl_search_restaurants(city="Bengaluru", limit=3)
            assert s.ok and len(s.restaurants) > 0
            rid = s.restaurants[0]["id"]
            m = await impl_get_menu(restaurant_id=rid, only_safe=True)
            assert m.ok and len(m.dishes) > 0
            did = m.dishes[0]["id"]
            a = await impl_add_to_cart(dish_id=did, quantity=1)
            assert a.ok and a.item_count == 1
            v = await impl_view_cart()
            assert v.ok and v.item_count == 1
            p = await impl_preview_order()
            assert p.ok and p.confirmation_id
            o = await impl_place_order(confirmation_id=p.confirmation_id)
            assert o.ok and o.order_id and o.status == "PLACED"
            tr = await impl_track_order(order_id=o.order_id)
            assert tr.ok and tr.status == "PLACED"
            c = await impl_cancel_order(order_id=o.order_id, reason="Test cancel")
            assert c.ok and c.status == "CANCELLED"
        finally:
            current_bearer_token.reset(t_ctx)
            current_user_profile.reset(u_ctx)
            set_test_transport(None)

    asyncio.run(run_flow())
