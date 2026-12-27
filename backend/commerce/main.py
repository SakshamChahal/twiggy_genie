"""Twiggy Commerce API — FastAPI application."""

from __future__ import annotations

import asyncio
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware

from .auth import (
    create_access_token,
    create_user_record,
    get_current_user,
    serialize_user,
    verify_password,
)
from .cart import (
    add_to_cart,
    clear_cart,
    remove_from_cart,
    serialize_cart,
    update_cart_item,
)
from .config import settings
from .database import close_db, db_backend_name, get_db
from .importer import import_dataset
from .menus import get_menu
from .models import (
    AddToCartRequest,
    AuthResponse,
    CancelOrderRequest,
    ConversationCreateRequest,
    ConversationSaveRequest,
    EvalTokenRequest,
    EvalTokenResponse,
    LoginRequest,
    PlaceOrderRequest,
    PreviewOrderRequest,
    ProfileUpdateRequest,
    SignupRequest,
    UpdateCartItemRequest,
    UserProfileResponse,
)
from .orders import cancel_order, get_order, list_orders, place_order, preview_order
from .restaurants import search_restaurants
from .security import normalize_allergens, normalize_city, normalize_diet, resolve_user_coords
from .simulator import advance_order_status, run_simulator_loop

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
logger = logging.getLogger("twiggy.commerce")


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = asyncio.Event()
    sim_task: Optional[asyncio.Task] = None
    try:
        db = get_db()
        # Automatically import dataset on startup if DB is empty (idempotent)
        if db["restaurants"].count_documents({}) == 0 or db["dishes"].count_documents({}) == 0:
            try:
                summary = import_dataset()
                logger.info("Auto-seeded dataset on startup: %s", summary)
            except FileNotFoundError as exc:
                logger.warning("Dataset auto-import skipped: %s", exc)
        if settings.ORDER_SIMULATOR_INTERVAL_SECONDS > 0:
            sim_task = asyncio.create_task(
                run_simulator_loop(settings.ORDER_SIMULATOR_INTERVAL_SECONDS, stop_event)
            )
    except Exception as exc:
        logger.error("Startup database initialization warning: %s", exc)

    yield

    stop_event.set()
    if sim_task:
        sim_task.cancel()
    close_db()


app = FastAPI(
    title="Twiggy Commerce API",
    description="Backend commerce platform for Twiggy Genie with strict dietary, allergen, budget, and confirmation guardrails.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, Any]:
    try:
        db = get_db()
        return {
            "status": "ok",
            "service": "twiggy-commerce-api",
            "database": db_backend_name(),
            "restaurants": db["restaurants"].count_documents({}),
            "dishes": db["dishes"].count_documents({}),
        }
    except Exception as exc:
        return {
            "status": "degraded",
            "service": "twiggy-commerce-api",
            "database": db_backend_name(),
            "error": str(exc),
        }


# ---------------------------------------------------------------------------
# Evaluation Token Endpoint (MANDATORY)
# ---------------------------------------------------------------------------
@app.post("/api/eval/token", response_model=EvalTokenResponse)
def issue_eval_token(body: EvalTokenRequest) -> dict[str, Any]:
    try:
        user = create_user_record(
            name=body.name or f"Eval User ({body.diet})",
            diet=body.diet,
            allergens=body.allergens,
            city=body.city,
            budget=body.budget,
            address=body.address,
            lat=body.lat,
            lng=body.lng,
            is_eval=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    token = create_access_token(user["user_id"], extra={"is_eval": True})
    return {
        "token": token,
        "user_id": user["user_id"],
        "profile": serialize_user(user),
    }


# ---------------------------------------------------------------------------
# Auth & Profile Endpoints
# ---------------------------------------------------------------------------
@app.post("/api/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(body: SignupRequest) -> dict[str, Any]:
    try:
        user = create_user_record(
            email=body.email,
            password=body.password,
            name=body.name,
            diet=body.diet,
            allergens=body.allergens,
            city=body.city,
            budget=body.budget,
            address=body.address,
            lat=body.lat,
            lng=body.lng,
            is_eval=False,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    token = create_access_token(user["user_id"])
    return {"token": token, "token_type": "bearer", "user": serialize_user(user)}


@app.post("/api/auth/login", response_model=AuthResponse)
def login(body: LoginRequest) -> dict[str, Any]:
    db = get_db()
    user = db["users"].find_one({"email": body.email.strip().lower()})
    if not user or not user.get("password_hash") or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token = create_access_token(user["user_id"])
    return {"token": token, "token_type": "bearer", "user": serialize_user(user)}


@app.get("/api/profile", response_model=UserProfileResponse)
def get_profile(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return serialize_user(user)


@app.put("/api/profile", response_model=UserProfileResponse)
@app.patch("/api/profile", response_model=UserProfileResponse)
def update_profile(
    body: ProfileUpdateRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    updates: dict[str, Any] = {"updated_at": datetime.now(timezone.utc).isoformat()}
    try:
        if body.name is not None:
            updates["name"] = body.name.strip()
        if body.diet is not None:
            updates["diet"] = normalize_diet(body.diet)
        if body.allergens is not None:
            updates["allergens"] = normalize_allergens(body.allergens)
        if body.city is not None:
            city = normalize_city(body.city)
            updates["city"] = city
            coords = resolve_user_coords(city, body.lat, body.lng)
            if coords:
                updates["lat"] = coords[0]
                updates["lng"] = coords[1]
        elif body.lat is not None and body.lng is not None:
            updates["lat"] = float(body.lat)
            updates["lng"] = float(body.lng)
        if body.budget is not None:
            updates["budget"] = float(body.budget) if body.budget > 0 else None
        if body.address is not None:
            updates["address"] = body.address.strip()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    db = get_db()
    db["users"].update_one({"user_id": user["user_id"]}, {"$set": updates})
    refreshed = db["users"].find_one({"user_id": user["user_id"]})
    return serialize_user(refreshed)


# ---------------------------------------------------------------------------
# Metadata & Dataset Import
# ---------------------------------------------------------------------------
@app.get("/api/cities")
def list_cities() -> dict[str, Any]:
    db = get_db()
    return {
        "cities": sorted(db["restaurants"].distinct("city")),
        "cuisines": sorted(db["restaurants"].distinct("cuisine")),
    }


@app.post("/api/admin/import")
def trigger_import(x_admin_key: Optional[str] = Header(default=None)) -> dict[str, Any]:
    import hmac
    import os

    expected = os.getenv("ADMIN_API_KEY", "").strip()
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin import endpoint is disabled. Set ADMIN_API_KEY and pass X-Admin-Key header, or run 'python -m commerce.importer'.",
        )
    if not x_admin_key or not hmac.compare_digest(x_admin_key.strip(), expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Admin-Key header.",
        )
    return import_dataset()


# ---------------------------------------------------------------------------
# Restaurants & Menus
# ---------------------------------------------------------------------------
@app.get("/api/restaurants")
def api_search_restaurants(
    city: Optional[str] = Query(default=None),
    cuisine: Optional[str] = Query(default=None),
    query: Optional[str] = Query(default=None),
    veg_only: bool = Query(default=False),
    diet: Optional[str] = Query(default=None),
    allergens: Optional[str] = Query(default=None, description="Comma-separated allergens to exclude"),
    max_price: Optional[float] = Query(default=None, gt=0),
    min_rating: Optional[float] = Query(default=None, ge=0, le=5),
    max_eta_minutes: Optional[int] = Query(default=None, gt=0),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    include_closed: bool = Query(default=False),
    limit: int = Query(default=12, ge=1, le=50),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    allergen_list = [a.strip() for a in allergens.split(",") if a.strip()] if allergens else None
    try:
        return search_restaurants(
            user=user,
            city=city,
            cuisine=cuisine,
            query=query,
            veg_only=veg_only,
            diet=diet,
            allergens=allergen_list,
            max_price=max_price,
            min_rating=min_rating,
            max_eta_minutes=max_eta_minutes,
            min_spice=min_spice,
            max_spice=max_spice,
            include_closed=include_closed,
            limit=limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.get("/api/restaurants/{restaurant_id}/menu")
def api_get_menu(
    restaurant_id: str,
    only_safe: bool = Query(default=False),
    diet: Optional[str] = Query(default=None),
    allergens: Optional[str] = Query(default=None),
    max_price: Optional[float] = Query(default=None, gt=0),
    min_spice: Optional[int] = Query(default=None, ge=0, le=5),
    max_spice: Optional[int] = Query(default=None, ge=0, le=5),
    query: Optional[str] = Query(default=None),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    allergen_list = [a.strip() for a in allergens.split(",") if a.strip()] if allergens else None
    return get_menu(
        restaurant_id=restaurant_id,
        user=user,
        only_safe=only_safe,
        diet=diet,
        allergens=allergen_list,
        max_price=max_price,
        min_spice=min_spice,
        max_spice=max_spice,
        query=query,
    )


# ---------------------------------------------------------------------------
# Cart Endpoints (strictly user-isolated)
# ---------------------------------------------------------------------------
@app.get("/api/cart")
def api_get_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return serialize_cart(user)


@app.post("/api/cart/items")
def api_add_to_cart(
    body: AddToCartRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return add_to_cart(
        user=user,
        dish_id=body.dish_id,
        quantity=body.quantity,
        replace_quantity=body.replace_quantity,
        confirm_over_budget=body.confirm_over_budget,
    )


@app.put("/api/cart/items/{dish_id}")
@app.patch("/api/cart/items/{dish_id}")
def api_update_cart_item(
    dish_id: str,
    body: UpdateCartItemRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return update_cart_item(
        user=user,
        dish_id=dish_id,
        quantity=body.quantity,
        confirm_over_budget=body.confirm_over_budget,
    )


@app.delete("/api/cart/items/{dish_id}")
def api_remove_cart_item(
    dish_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return remove_from_cart(user=user, dish_id=dish_id)


@app.delete("/api/cart")
def api_clear_cart(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    clear_cart(user["user_id"])
    return serialize_cart(user)


# ---------------------------------------------------------------------------
# Orders & Confirmation Workflow
# ---------------------------------------------------------------------------
@app.post("/api/orders/preview")
def api_preview_order(
    body: PreviewOrderRequest = PreviewOrderRequest(),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return preview_order(user=user, delivery_address=body.delivery_address)


@app.post("/api/orders", status_code=status.HTTP_201_CREATED)
def api_place_order(
    body: PlaceOrderRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return place_order(
        user=user,
        confirmation_id=body.confirmation_id,
        delivery_address=body.delivery_address,
        high_value_confirmed=body.high_value_confirmed,
        confirm_over_budget=body.confirm_over_budget,
    )


@app.get("/api/orders")
def api_list_orders(
    limit: int = Query(default=20, ge=1, le=100),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    orders = list_orders(user=user, limit=limit)
    return {"orders": orders, "total": len(orders)}


@app.get("/api/orders/{order_id}")
def api_get_order(
    order_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return get_order(user=user, order_id=order_id)


@app.post("/api/orders/{order_id}/cancel")
def api_cancel_order(
    order_id: str,
    body: CancelOrderRequest = CancelOrderRequest(),
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return cancel_order(user=user, order_id=order_id, reason=body.reason)


@app.post("/api/orders/{order_id}/advance")
def api_advance_order(
    order_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    """Advance an authenticated user's order through the lifecycle simulator."""
    return advance_order_status(order_id, user_id=user["user_id"])


# ---------------------------------------------------------------------------
# Persistent Conversations (for Genie Web App)
# ---------------------------------------------------------------------------
@app.get("/api/conversations")
def api_list_conversations(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    db = get_db()
    docs = list(
        db["conversations"]
        .find({"user_id": user["user_id"]}, {"_id": 0})
        .sort("updated_at", -1)
        .limit(50)
    )
    return {"conversations": docs}


@app.post("/api/conversations", status_code=status.HTTP_201_CREATED)
def api_create_conversation(
    body: ConversationCreateRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    db = get_db()
    now_iso = datetime.now(timezone.utc).isoformat()
    doc = {
        "conversation_id": f"conv_{uuid.uuid4().hex[:12]}",
        "user_id": user["user_id"],
        "title": body.title.strip() or "New Order Chat",
        "messages": [],
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    db["conversations"].insert_one(dict(doc))
    return doc


@app.get("/api/conversations/{conversation_id}")
def api_get_conversation(
    conversation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    db = get_db()
    doc = db["conversations"].find_one(
        {"conversation_id": conversation_id, "user_id": user["user_id"]},
        {"_id": 0},
    )
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return doc


@app.put("/api/conversations/{conversation_id}")
def api_save_conversation(
    conversation_id: str,
    body: ConversationSaveRequest,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    db = get_db()
    now_iso = datetime.now(timezone.utc).isoformat()
    updates: dict[str, Any] = {"messages": body.messages, "updated_at": now_iso}
    if body.title:
        updates["title"] = body.title.strip()[:120]
    existing = db["conversations"].find_one({"conversation_id": conversation_id})
    if existing and existing["user_id"] != user["user_id"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden.")
    if not existing:
        doc = {
            "conversation_id": conversation_id,
            "user_id": user["user_id"],
            "title": (body.title or "New Order Chat").strip()[:120],
            "messages": body.messages,
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        db["conversations"].insert_one(dict(doc))
        return doc
    db["conversations"].update_one(
        {"conversation_id": conversation_id, "user_id": user["user_id"]},
        {"$set": updates},
    )
    return db["conversations"].find_one(
        {"conversation_id": conversation_id, "user_id": user["user_id"]},
        {"_id": 0},
    )


@app.delete("/api/conversations/{conversation_id}")
def api_delete_conversation(
    conversation_id: str,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    db = get_db()
    res = db["conversations"].delete_one({"conversation_id": conversation_id, "user_id": user["user_id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    return {"deleted": True, "conversation_id": conversation_id}
