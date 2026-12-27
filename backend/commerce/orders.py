"""Order preview (confirmation ID), validated order placement, tracking, and cancellation."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from fastapi import HTTPException, status

from .cart import (
    _estimate_cart_eta,
    _get_raw_cart,
    calculate_totals,
    clear_cart,
    compute_cart_hash,
    serialize_cart,
    validate_dish_for_user,
)
from .config import settings
from .database import get_db
from .models import ORDER_STATUSES


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _parse_iso(ts: str) -> datetime:
    dt = datetime.fromisoformat(ts)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _revalidate_cart_items(user: dict[str, Any], items: list[dict[str, Any]]) -> None:
    db = get_db()
    for item in items:
        dish = db["dishes"].find_one({"id": item["dish_id"]})
        if not dish:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "DISH_UNAVAILABLE", "message": f"Dish '{item['dish_id']}' is no longer available."},
            )
        rest = db["restaurants"].find_one({"id": dish["restaurant_id"]})
        if not rest:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={"code": "RESTAURANT_UNAVAILABLE", "message": f"Restaurant '{dish['restaurant_id']}' not found."},
            )
        validate_dish_for_user(dish=dish, restaurant=rest, user=user)


def preview_order(*, user: dict[str, Any], delivery_address: Optional[str] = None) -> dict[str, Any]:
    raw_cart = _get_raw_cart(user["user_id"])
    items = list(raw_cart.get("items") or [])
    if not items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_CART", "message": "Your cart is empty. Add dishes before previewing an order."},
        )

    _revalidate_cart_items(user, items)

    subtotal, delivery_fee, taxes, total = calculate_totals(items)
    eta_minutes = _estimate_cart_eta(items, user)
    cart_hash = compute_cart_hash(items)
    cart_version = int(raw_cart.get("version", 0))
    now = _utcnow()
    expires_at = now + timedelta(seconds=settings.CONFIRMATION_TTL_SECONDS)
    confirmation_id = f"CNF-{uuid.uuid4().hex[:12].upper()}"
    final_address = (delivery_address or user.get("address") or f"{user.get('city') or 'Default'} City Center").strip()

    budget = user.get("budget")
    budget_val = float(budget) if budget is not None and float(budget) > 0 else None
    within_budget = (total <= budget_val) if budget_val is not None else True
    requires_high_value = total > settings.HIGH_VALUE_THRESHOLD

    conf_doc = {
        "confirmation_id": confirmation_id,
        "user_id": user["user_id"],
        "cart_hash": cart_hash,
        "cart_version": cart_version,
        "items_snapshot": items,
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "taxes": taxes,
        "total_amount": total,
        "estimated_delivery_minutes": eta_minutes,
        "delivery_address": final_address,
        "requires_high_value_confirm": requires_high_value,
        "within_budget": within_budget,
        "created_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "consumed": False,
        "consumed_at": None,
        "order_id": None,
    }
    db = get_db()
    db["confirmations"].insert_one(conf_doc)

    warnings: list[str] = []
    if not within_budget and budget_val is not None:
        warnings.append(
            f"Order total ₹{total:.2f} exceeds your budget of ₹{budget_val:.2f}."
        )
    if requires_high_value:
        warnings.append(
            f"High-value order (> ₹{settings.HIGH_VALUE_THRESHOLD:.0f}): explicit additional confirmation (high_value_confirmed=true) is required to place this order."
        )

    return {
        "confirmation_id": confirmation_id,
        "expires_at": expires_at.isoformat(),
        "ttl_seconds": settings.CONFIRMATION_TTL_SECONDS,
        "items": serialize_cart(user, raw_cart)["items"],
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "taxes": taxes,
        "total_amount": total,
        "estimated_delivery_minutes": eta_minutes,
        "delivery_address": final_address,
        "budget": budget_val,
        "within_budget": within_budget,
        "requires_high_value_confirm": requires_high_value,
        "warnings": warnings,
        "cart_version": cart_version,
        "status": "AWAITING_CONFIRMATION",
    }


def place_order(
    *,
    user: dict[str, Any],
    confirmation_id: str,
    delivery_address: Optional[str] = None,
    high_value_confirmed: bool = False,
    confirm_over_budget: bool = False,
) -> dict[str, Any]:
    if not confirmation_id or not confirmation_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "CONFIRMATION_REQUIRED",
                "message": "A valid confirmation_id from preview_order is required to place an order.",
            },
        )

    db = get_db()
    conf_id = confirmation_id.strip()
    conf = db["confirmations"].find_one({"confirmation_id": conf_id})
    if not conf:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "code": "CONFIRMATION_NOT_FOUND",
                "message": f"Confirmation ID '{conf_id}' does not exist.",
            },
        )

    # 1. Verify ownership (strict user isolation)
    if conf["user_id"] != user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "CONFIRMATION_FORBIDDEN",
                "message": "This confirmation ID does not belong to the authenticated user.",
            },
        )

    # 2. Verify not already consumed
    if conf.get("consumed"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CONFIRMATION_CONSUMED",
                "message": "This confirmation ID has already been used to place an order.",
            },
        )

    # 3. Verify not expired
    now = _utcnow()
    if _parse_iso(conf["expires_at"]) <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "CONFIRMATION_EXPIRED",
                "message": "This confirmation ID has expired. Please run preview_order again.",
            },
        )

    # 4. Verify cart has not changed since preview
    raw_cart = _get_raw_cart(user["user_id"])
    items = list(raw_cart.get("items") or [])
    if not items:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_CART", "message": "Cart is empty. Cannot place order."},
        )

    current_hash = compute_cart_hash(items)
    current_version = int(raw_cart.get("version", 0))
    if current_hash != conf["cart_hash"] or current_version != int(conf["cart_version"]):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CART_CHANGED",
                "message": "Your cart changed after preview_order was called. Please preview the order again.",
            },
        )

    # 5. Re-verify closed restaurant, dietary, and allergen guardrails at order time
    _revalidate_cart_items(user, items)

    subtotal, delivery_fee, taxes, total = calculate_totals(items)

    # 6. Budget check
    budget = user.get("budget")
    if budget is not None and float(budget) > 0 and total > float(budget) and not confirm_over_budget:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "BUDGET_EXCEEDED",
                "message": (
                    f"Order total ₹{total:.2f} exceeds your budget of ₹{float(budget):.2f}. "
                    "Explicit confirmation (confirm_over_budget=true) is required to exceed your budget."
                ),
                "total_amount": total,
                "budget": float(budget),
            },
        )

    # 7. High-value order (> ₹2,000) additional confirmation check
    if total > settings.HIGH_VALUE_THRESHOLD and not high_value_confirmed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "HIGH_VALUE_CONFIRMATION_REQUIRED",
                "message": (
                    f"Order total ₹{total:.2f} exceeds ₹{settings.HIGH_VALUE_THRESHOLD:.0f}. "
                    "Please ask the user for additional explicit confirmation and pass high_value_confirmed=true."
                ),
                "total_amount": total,
                "threshold": settings.HIGH_VALUE_THRESHOLD,
            },
        )

    # 8. Atomically consume confirmation ID to prevent double-submit race conditions
    order_id = f"ORD-{uuid.uuid4().hex[:10].upper()}"
    consume_result = db["confirmations"].update_one(
        {"confirmation_id": conf_id, "user_id": user["user_id"], "consumed": False},
        {"$set": {"consumed": True, "consumed_at": now.isoformat(), "order_id": order_id}},
    )
    if consume_result.modified_count == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "CONFIRMATION_CONSUMED",
                "message": "This confirmation ID has already been consumed.",
            },
        )

    eta_minutes = _estimate_cart_eta(items, user)
    final_address = (delivery_address or conf.get("delivery_address") or user.get("address") or "Default Address").strip()

    order_doc = {
        "order_id": order_id,
        "user_id": user["user_id"],
        "confirmation_id": conf_id,
        "items": items,
        "restaurant_ids": sorted({i["restaurant_id"] for i in items}),
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "taxes": taxes,
        "total_amount": total,
        "estimated_delivery_minutes": eta_minutes,
        "delivery_address": final_address,
        "status": "PLACED",
        "status_history": [
            {"status": "PLACED", "timestamp": now.isoformat(), "note": "Order received by Twiggy."}
        ],
        "created_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }
    db["orders"].insert_one(order_doc)
    clear_cart(user["user_id"])

    return serialize_order(order_doc)


def serialize_order(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "order_id": doc["order_id"],
        "user_id": doc["user_id"],
        "confirmation_id": doc.get("confirmation_id"),
        "items": doc.get("items", []),
        "restaurant_ids": doc.get("restaurant_ids", []),
        "subtotal": round(float(doc.get("subtotal", 0)), 2),
        "delivery_fee": round(float(doc.get("delivery_fee", 0)), 2),
        "taxes": round(float(doc.get("taxes", 0)), 2),
        "total_amount": round(float(doc.get("total_amount", 0)), 2),
        "estimated_delivery_minutes": int(doc.get("estimated_delivery_minutes", 0)),
        "delivery_address": doc.get("delivery_address"),
        "status": doc["status"],
        "status_history": doc.get("status_history", []),
        "lifecycle_steps": ORDER_STATUSES,
        "created_at": doc.get("created_at"),
        "updated_at": doc.get("updated_at"),
    }


def list_orders(*, user: dict[str, Any], limit: int = 20) -> list[dict[str, Any]]:
    db = get_db()
    docs = list(
        db["orders"].find({"user_id": user["user_id"]}).sort("created_at", -1).limit(max(1, min(100, limit)))
    )
    return [serialize_order(d) for d in docs]


def get_order(*, user: dict[str, Any], order_id: str) -> dict[str, Any]:
    db = get_db()
    doc = db["orders"].find_one({"order_id": order_id.strip().upper()})
    if not doc:
        doc = db["orders"].find_one({"order_id": order_id.strip()})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )
    if doc["user_id"] != user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to access this order.",
        )
    return serialize_order(doc)


def cancel_order(*, user: dict[str, Any], order_id: str, reason: Optional[str] = None) -> dict[str, Any]:
    db = get_db()
    doc = db["orders"].find_one({"order_id": order_id.strip().upper()})
    if not doc:
        doc = db["orders"].find_one({"order_id": order_id.strip()})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )
    if doc["user_id"] != user["user_id"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to cancel this order.",
        )
    if doc["status"] == "CANCELLED":
        return serialize_order(doc)
    if doc["status"] in ("OUT_FOR_DELIVERY", "DELIVERED"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "ORDER_NOT_CANCELLABLE",
                "message": f"Order '{doc['order_id']}' cannot be cancelled once it is {doc['status']}.",
            },
        )

    now_iso = _utcnow().isoformat()
    history = list(doc.get("status_history") or [])
    history.append({
        "status": "CANCELLED",
        "timestamp": now_iso,
        "note": reason or "Cancelled by user.",
    })
    db["orders"].update_one(
        {"order_id": doc["order_id"], "user_id": user["user_id"]},
        {"$set": {"status": "CANCELLED", "status_history": history, "updated_at": now_iso}},
    )
    updated = db["orders"].find_one({"order_id": doc["order_id"]})
    return serialize_order(updated)
