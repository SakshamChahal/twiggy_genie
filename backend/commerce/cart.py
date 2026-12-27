"""Cart operations with strict backend dietary, allergen, closed-restaurant, and budget guardrails."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status

from .config import settings
from .database import get_db
from .security import (
    check_allergen_safety,
    compute_travel_minutes,
    is_diet_compatible,
    resolve_user_coords,
)

DELIVERY_FEE = 30.0
TAX_RATE = 0.05


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def calculate_totals(items: list[dict[str, Any]]) -> tuple[float, float, float, float]:
    subtotal = round(sum(float(i["unit_price"]) * int(i["quantity"]) for i in items), 2)
    delivery_fee = DELIVERY_FEE if subtotal > 0 else 0.0
    taxes = round(subtotal * TAX_RATE, 2) if subtotal > 0 else 0.0
    total = round(subtotal + delivery_fee + taxes, 2)
    return subtotal, delivery_fee, taxes, total


def compute_cart_hash(items: list[dict[str, Any]]) -> str:
    canonical = sorted(
        [
            {
                "dish_id": i["dish_id"],
                "quantity": int(i["quantity"]),
                "unit_price": round(float(i["unit_price"]), 2),
            }
            for i in items
        ],
        key=lambda x: x["dish_id"],
    )
    payload = json.dumps(canonical, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _estimate_cart_eta(items: list[dict[str, Any]], user: dict[str, Any]) -> int:
    if not items:
        return 0
    db = get_db()
    rest_ids = list({i["restaurant_id"] for i in items})
    restaurants = {r["id"]: r for r in db["restaurants"].find({"id": {"$in": rest_ids}})}
    user_coords = resolve_user_coords(user.get("city"), user.get("lat"), user.get("lng"))
    max_eta = 0
    for item in items:
        rest = restaurants.get(item["restaurant_id"])
        if rest:
            _, travel = compute_travel_minutes(rest.get("lat"), rest.get("lng"), user_coords)
        else:
            travel = 14
        eta = int(item.get("prep_minutes", 20)) + travel
        if eta > max_eta:
            max_eta = eta
    return max_eta


def _get_raw_cart(user_id: str) -> dict[str, Any]:
    db = get_db()
    cart = db["carts"].find_one({"user_id": user_id})
    if not cart:
        return {
            "user_id": user_id,
            "items": [],
            "version": 0,
            "updated_at": _utcnow_iso(),
        }
    return cart


def serialize_cart(user: dict[str, Any], cart: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    raw = cart if cart is not None else _get_raw_cart(user["user_id"])
    items = list(raw.get("items") or [])
    subtotal, delivery_fee, taxes, total = calculate_totals(items)
    budget = user.get("budget")
    budget_val = float(budget) if budget is not None and float(budget) > 0 else None
    within_budget = (total <= budget_val) if budget_val is not None and total > 0 else True
    budget_remaining = round(budget_val - total, 2) if budget_val is not None else None

    return {
        "user_id": user["user_id"],
        "items": [
            {
                "dish_id": i["dish_id"],
                "restaurant_id": i["restaurant_id"],
                "restaurant_name": i["restaurant_name"],
                "name": i["name"],
                "veg_type": i["veg_type"],
                "jain_friendly": bool(i.get("jain_friendly", False)),
                "spice_level": int(i.get("spice_level", 0)),
                "allergens": list(i.get("allergens") or []),
                "unit_price": round(float(i["unit_price"]), 2),
                "prep_minutes": int(i["prep_minutes"]),
                "quantity": int(i["quantity"]),
                "line_total": round(float(i["unit_price"]) * int(i["quantity"]), 2),
            }
            for i in items
        ],
        "item_count": sum(int(i["quantity"]) for i in items),
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "taxes": taxes,
        "estimated_total": total,
        "estimated_delivery_minutes": _estimate_cart_eta(items, user),
        "version": int(raw.get("version", 0)),
        "budget": budget_val,
        "budget_remaining": budget_remaining,
        "within_budget": within_budget,
        "requires_high_value_confirm": total > settings.HIGH_VALUE_THRESHOLD,
    }


def validate_dish_for_user(
    *,
    dish: dict[str, Any],
    restaurant: dict[str, Any],
    user: dict[str, Any],
) -> None:
    """Enforce closed-restaurant, dietary, and allergen guardrails unconditionally."""
    if not restaurant.get("is_open", False):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "RESTAURANT_CLOSED",
                "message": f"Restaurant '{restaurant.get('name')}' ({restaurant.get('id')}) is currently closed and cannot accept orders.",
            },
        )

    diet_ok, diet_reason = is_diet_compatible(user.get("diet", "nonveg"), dish)
    if not diet_ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "DIETARY_VIOLATION",
                "message": diet_reason,
                "user_diet": user.get("diet"),
                "dish_veg_type": dish.get("veg_type"),
                "dish_jain_friendly": dish.get("jain_friendly"),
            },
        )

    allergen_ok, allergen_reason = check_allergen_safety(user.get("allergens") or [], dish)
    if not allergen_ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "ALLERGEN_VIOLATION",
                "message": allergen_reason,
                "user_allergens": user.get("allergens") or [],
                "dish_allergens": dish.get("allergens"),
            },
        )


def add_to_cart(
    *,
    user: dict[str, Any],
    dish_id: str,
    quantity: int = 1,
    replace_quantity: bool = False,
    confirm_over_budget: bool = False,
) -> dict[str, Any]:
    if quantity < 1 or quantity > 50:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Quantity must be between 1 and 50.",
        )

    db = get_db()
    dish = db["dishes"].find_one({"id": dish_id.strip().upper()})
    if not dish:
        dish = db["dishes"].find_one({"id": dish_id.strip()})
    if not dish:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish '{dish_id}' not found.",
        )

    restaurant = db["restaurants"].find_one({"id": dish["restaurant_id"]})
    if not restaurant:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Restaurant '{dish['restaurant_id']}' for dish '{dish['id']}' not found.",
        )

    # CRITICAL BACKEND GUARDRAILS (never skippable!)
    validate_dish_for_user(dish=dish, restaurant=restaurant, user=user)

    cart = _get_raw_cart(user["user_id"])
    items = [dict(i) for i in (cart.get("items") or [])]

    existing_idx = next((idx for idx, i in enumerate(items) if i["dish_id"] == dish["id"]), None)
    if existing_idx is not None:
        new_qty = quantity if replace_quantity else int(items[existing_idx]["quantity"]) + quantity
        items[existing_idx]["quantity"] = new_qty
        items[existing_idx]["unit_price"] = float(dish["price"])
        items[existing_idx]["line_total"] = round(float(dish["price"]) * new_qty, 2)
    else:
        items.append({
            "dish_id": dish["id"],
            "restaurant_id": restaurant["id"],
            "restaurant_name": restaurant["name"],
            "name": dish["name"],
            "veg_type": dish["veg_type"],
            "jain_friendly": bool(dish.get("jain_friendly", False)),
            "spice_level": int(dish.get("spice_level", 0)),
            "allergens": list(dish["allergens"]) if isinstance(dish.get("allergens"), list) else None,
            "unit_price": float(dish["price"]),
            "prep_minutes": int(dish["prep_minutes"]),
            "quantity": int(quantity),
            "line_total": round(float(dish["price"]) * int(quantity), 2),
        })

    # Budget guardrail check on projected total
    _, _, _, projected_total = calculate_totals(items)
    budget = user.get("budget")
    if budget is not None and float(budget) > 0 and projected_total > float(budget) and not confirm_over_budget:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "BUDGET_EXCEEDED",
                "message": (
                    f"Adding '{dish['name']}' (₹{float(dish['price']):.2f} x {quantity}) would bring your "
                    f"estimated total (incl. ₹{DELIVERY_FEE:.0f} delivery + 5% tax) to ₹{projected_total:.2f}, "
                    f"which exceeds your budget of ₹{float(budget):.2f}."
                ),
                "projected_total": projected_total,
                "budget": float(budget),
            },
        )

    new_version = int(cart.get("version", 0)) + 1
    updated = {
        "user_id": user["user_id"],
        "items": items,
        "version": new_version,
        "updated_at": _utcnow_iso(),
    }
    db["carts"].update_one({"user_id": user["user_id"]}, {"$set": updated}, upsert=True)
    return serialize_cart(user, updated)


def update_cart_item(
    *,
    user: dict[str, Any],
    dish_id: str,
    quantity: int,
    confirm_over_budget: bool = False,
) -> dict[str, Any]:
    db = get_db()
    cart = _get_raw_cart(user["user_id"])
    items = [dict(i) for i in (cart.get("items") or [])]
    target = dish_id.strip().upper()

    idx = next((i for i, item in enumerate(items) if item["dish_id"].upper() == target), None)
    if idx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dish '{dish_id}' is not in your cart.",
        )

    if quantity <= 0:
        items.pop(idx)
    else:
        dish = db["dishes"].find_one({"id": items[idx]["dish_id"]})
        restaurant = db["restaurants"].find_one({"id": items[idx]["restaurant_id"]})
        if dish and restaurant:
            validate_dish_for_user(dish=dish, restaurant=restaurant, user=user)
        items[idx]["quantity"] = int(quantity)
        items[idx]["line_total"] = round(float(items[idx]["unit_price"]) * int(quantity), 2)

        _, _, _, projected_total = calculate_totals(items)
        budget = user.get("budget")
        if budget is not None and float(budget) > 0 and projected_total > float(budget) and not confirm_over_budget:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "BUDGET_EXCEEDED",
                    "message": (
                        f"Updating quantity to {quantity} would bring your estimated total to "
                        f"₹{projected_total:.2f}, exceeding your budget of ₹{float(budget):.2f}."
                    ),
                    "projected_total": projected_total,
                    "budget": float(budget),
                },
            )

    new_version = int(cart.get("version", 0)) + 1
    updated = {
        "user_id": user["user_id"],
        "items": items,
        "version": new_version,
        "updated_at": _utcnow_iso(),
    }
    db["carts"].update_one({"user_id": user["user_id"]}, {"$set": updated}, upsert=True)
    return serialize_cart(user, updated)


def remove_from_cart(*, user: dict[str, Any], dish_id: str) -> dict[str, Any]:
    return update_cart_item(user=user, dish_id=dish_id, quantity=0)


def clear_cart(user_id: str) -> None:
    db = get_db()
    cart = _get_raw_cart(user_id)
    new_version = int(cart.get("version", 0)) + 1
    db["carts"].update_one(
        {"user_id": user_id},
        {"$set": {"items": [], "version": new_version, "updated_at": _utcnow_iso()}},
        upsert=True,
    )
