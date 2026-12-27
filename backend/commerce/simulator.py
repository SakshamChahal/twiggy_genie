"""Order lifecycle simulator: PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import HTTPException, status

from .database import get_db
from .models import ORDER_STATUSES
from .orders import serialize_order

logger = logging.getLogger("twiggy.simulator")

STATUS_NOTES: dict[str, str] = {
    "PLACED": "Order received by Twiggy.",
    "ACCEPTED": "Restaurant accepted your order.",
    "PREPARING": "Chef is freshly preparing your dishes.",
    "OUT_FOR_DELIVERY": "Delivery partner picked up your order and is on the way.",
    "DELIVERED": "Order delivered! Enjoy your meal.",
}


def advance_order_status(order_id: str, *, user_id: Optional[str] = None) -> dict[str, Any]:
    """Advance an order to the next lifecycle state."""
    db = get_db()
    doc = db["orders"].find_one({"order_id": order_id.strip().upper()})
    if not doc:
        doc = db["orders"].find_one({"order_id": order_id.strip()})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Order '{order_id}' not found.",
        )
    if user_id and doc["user_id"] != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You are not authorized to advance this order.",
        )

    current = doc["status"]
    if current == "CANCELLED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cancelled orders cannot advance.",
        )
    if current == "DELIVERED":
        return serialize_order(doc)

    idx = ORDER_STATUSES.index(current) if current in ORDER_STATUSES else 0
    next_status = ORDER_STATUSES[min(idx + 1, len(ORDER_STATUSES) - 1)]
    now_iso = datetime.now(timezone.utc).isoformat()
    history = list(doc.get("status_history") or [])
    history.append({
        "status": next_status,
        "timestamp": now_iso,
        "note": STATUS_NOTES.get(next_status, f"Order moved to {next_status}."),
    })

    db["orders"].update_one(
        {"order_id": doc["order_id"]},
        {"$set": {"status": next_status, "status_history": history, "updated_at": now_iso}},
    )
    updated = db["orders"].find_one({"order_id": doc["order_id"]})
    return serialize_order(updated)


def advance_all_active_orders() -> int:
    """Advance every non-terminal order by one stage."""
    db = get_db()
    active = list(
        db["orders"].find({"status": {"$in": ORDER_STATUSES[:-1]}})
    )
    count = 0
    for doc in active:
        try:
            advance_order_status(doc["order_id"])
            count += 1
        except Exception as exc:
            logger.warning("Failed to advance order %s: %s", doc.get("order_id"), exc)
    return count


async def run_simulator_loop(interval_seconds: float, stop_event: asyncio.Event) -> None:
    """Optional background task to automatically progress active orders."""
    if interval_seconds <= 0:
        return
    logger.info("Starting order lifecycle simulator loop (interval=%ss)", interval_seconds)
    while not stop_event.is_set():
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
            break
        except asyncio.TimeoutError:
            advanced = advance_all_active_orders()
            if advanced:
                logger.info("Order simulator advanced %d active order(s).", advanced)
