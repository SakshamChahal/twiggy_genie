"""Twiggy Genie AI Agent — Groq tool-calling loop connected to Twiggy MCP tools."""

from __future__ import annotations

import json
import logging
import os
import time
from typing import Any, Callable, Optional

from groq import Groq
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from .guardrails import check_tool_call_guardrail, sanitize_tool_output_for_llm
from .prompts import build_system_prompt

logger = logging.getLogger("twiggy.genie")

# Exact 8 MCP tool schemas for Groq function calling
GROQ_TOOLS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_restaurants",
            "description": (
                "Search open restaurants and safe matching dishes in Twiggy. "
                "Applies user's diet and allergens automatically and calculates distance-based ETA."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "City name (e.g., Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune)."},
                    "cuisine": {"type": "string", "description": "Cuisine filter (e.g., South Indian, North Indian, Chinese, Biryani, Desserts, Street Food, Healthy, Seafood)."},
                    "query": {"type": "string", "description": "Dish or restaurant search keywords (e.g., spicy, biryani, dessert, paneer)."},
                    "veg_only": {"type": "boolean", "description": "Filter strictly to vegetarian dishes."},
                    "diet": {"type": "string", "enum": ["veg", "jain", "eggetarian", "nonveg"]},
                    "allergens": {"type": "array", "items": {"type": "string"}, "description": "Additional allergens to exclude."},
                    "max_price": {"type": "number", "description": "Maximum single dish price in INR (₹)."},
                    "min_rating": {"type": "number", "description": "Minimum restaurant rating (0-5)."},
                    "max_eta_minutes": {"type": "integer", "description": "Maximum total delivery ETA in minutes."},
                    "min_spice": {"type": "integer", "description": "Minimum spice level (0-5; spicy usually >= 3)."},
                    "max_spice": {"type": "integer", "description": "Maximum spice level (0-5; mild usually <= 2)."},
                    "limit": {"type": "integer", "description": "Max restaurants to return (default 8)."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_menu",
            "description": "Retrieve the menu for a restaurant by ID (e.g. R001) with per-dish safety flags and ETA.",
            "parameters": {
                "type": "object",
                "properties": {
                    "restaurant_id": {"type": "string", "description": "Restaurant ID such as R001."},
                    "only_safe": {"type": "boolean", "description": "Return only dishes safe for user's diet and allergens."},
                    "max_price": {"type": "number"},
                    "min_spice": {"type": "integer"},
                    "max_spice": {"type": "integer"},
                    "query": {"type": "string"},
                },
                "required": ["restaurant_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_cart",
            "description": "Add a dish to the user's cart (or replace its quantity when replace_quantity=true). Enforces all safety guardrails.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dish_id": {"type": "string", "description": "Dish ID such as D0001."},
                    "quantity": {"type": "integer", "minimum": 1, "maximum": 50},
                    "replace_quantity": {"type": "boolean", "description": "Set true to overwrite quantity (e.g., 'make it two')."},
                    "confirm_over_budget": {"type": "boolean", "description": "Only set true if user explicitly confirmed exceeding their budget."},
                },
                "required": ["dish_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "view_cart",
            "description": "View the authenticated user's current cart, subtotal, delivery fee, taxes, total, and ETA.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "preview_order",
            "description": "Generate an order preview and unique confirmation_id bound to the current cart. Required before place_order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "delivery_address": {"type": "string", "description": "Optional delivery address override requested explicitly by the user."},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "place_order",
            "description": "Place an order using a valid confirmation_id after explicit user confirmation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "confirmation_id": {"type": "string"},
                    "delivery_address": {"type": "string"},
                    "high_value_confirmed": {"type": "boolean", "description": "Required true if order total > ₹2,000 and user gave additional explicit confirmation."},
                    "confirm_over_budget": {"type": "boolean"},
                },
                "required": ["confirmation_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "track_order",
            "description": "Track the status and lifecycle timeline of a user's order.",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "string"}},
                "required": ["order_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_order",
            "description": "Cancel an eligible order before it is OUT_FOR_DELIVERY.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string"},
                    "reason": {"type": "string"},
                },
                "required": ["order_id"],
            },
        },
    },
]


def _compact_tool_output_for_llm(tool_name: str, data: dict[str, Any]) -> dict[str, Any]:
    """Keep essential safety/price/ETA fields while fitting comfortably within Groq free-tier TPM limits."""
    if not data.get("ok"):
        return {
            "ok": False,
            "error_code": data.get("error_code"),
            "error_message": data.get("error_message"),
        }
    if tool_name == "search_restaurants":
        compact_rests = []
        for r in (data.get("restaurants") or [])[:5]:
            compact_rests.append({
                "id": r.get("id"),
                "name": r.get("name"),
                "city": r.get("city"),
                "cuisine": r.get("cuisine"),
                "rating": r.get("rating"),
                "is_open": r.get("is_open"),
                "eta_minutes": r.get("eta_minutes"),
                "distance_km": r.get("distance_km"),
                "description": r.get("description"),
                "matching_dishes": [
                    {
                        "id": d.get("id"),
                        "name": d.get("name"),
                        "price": d.get("price"),
                        "veg_type": d.get("veg_type"),
                        "jain_friendly": d.get("jain_friendly"),
                        "spice_level": d.get("spice_level"),
                        "allergens": d.get("allergens"),
                        "eta_minutes": d.get("eta_minutes"),
                        "rating": d.get("rating"),
                    }
                    for d in (r.get("matching_dishes") or [])[:3]
                ],
            })
        return {
            "ok": True,
            "total_matches": data.get("total_matches"),
            "restaurants": compact_rests,
            "note": data.get("note"),
        }
    if tool_name == "get_menu":
        rest = data.get("restaurant") or {}
        compact_dishes = [
            {
                "id": d.get("id"),
                "name": d.get("name"),
                "price": d.get("price"),
                "veg_type": d.get("veg_type"),
                "jain_friendly": d.get("jain_friendly"),
                "spice_level": d.get("spice_level"),
                "allergens": d.get("allergens"),
                "eta_minutes": d.get("eta_minutes"),
                "is_safe": d.get("is_safe_for_user"),
                "blocked": d.get("blocked_reasons") or None,
            }
            for d in (data.get("dishes") or [])[:12]
        ]
        return {
            "ok": True,
            "restaurant": {
                "id": rest.get("id"),
                "name": rest.get("name"),
                "city": rest.get("city"),
                "cuisine": rest.get("cuisine"),
                "is_open": rest.get("is_open"),
                "rating": rest.get("rating"),
                "description": rest.get("description"),
            },
            "total_dishes": data.get("total_dishes"),
            "safe_dishes_count": data.get("safe_dishes_count"),
            "dishes": compact_dishes,
        }
    return data


def _extract_mcp_result(result: Any) -> dict[str, Any]:
    """Extract JSON payload from an official MCP CallToolResult."""
    if getattr(result, "structuredContent", None) is not None:
        return dict(result.structuredContent)
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
                return {"result": parsed}
            except json.JSONDecodeError:
                return {"text": text}
    return {"ok": not bool(getattr(result, "isError", False))}


async def call_mcp_tool(
    mcp_url: str,
    bearer_token: str,
    tool_name: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Execute one tool call against the live Twiggy MCP Server over Streamable HTTP."""
    headers = {"Authorization": f"Bearer {bearer_token}"}
    async with streamablehttp_client(mcp_url, headers=headers) as (read, write, _):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments=arguments)
            return _extract_mcp_result(result)


def verify_groq_model(api_key: str, preferred_model: Optional[str] = None) -> tuple[bool, str, list[str]]:
    """Query Groq API to verify the configured model is actually available."""
    client = Groq(api_key=api_key)
    models_resp = client.models.list()
    available = sorted([m.id for m in models_resp.data if m.id])
    target = preferred_model or os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
    return (target in available), target, available


class GenieAgent:
    """Single well-designed tool-calling agent powered by Groq + Twiggy MCP Server."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        mcp_url: Optional[str] = None,
        max_steps: int = 8,
        tool_executor: Optional[Callable[..., Any]] = None,
    ):
        self.api_key = (api_key if api_key is not None else os.getenv("GROQ_API_KEY", "")).strip()
        self.model = (model if model is not None else os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")).strip()
        self.mcp_url = (mcp_url if mcp_url is not None else os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8001/mcp")).strip()
        self.max_steps = max_steps
        self._tool_executor = tool_executor

    async def run_turn(
        self,
        *,
        user_profile: dict[str, Any],
        bearer_token: str,
        messages: list[dict[str, Any]],
        max_tokens: int = 1024,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        """Run one multi-step tool-calling turn and return reply, traces, latency, and token usage."""
        if not self.api_key:
            raise RuntimeError(
                "GROQ_API_KEY is not set. Add your Groq API key to backend/.env to run live Genie turns."
            )

        client = Groq(api_key=self.api_key)
        started = time.perf_counter()

        latest_user_msg = next(
            (str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "user"),
            "",
        )
        prior_assistant_msg = next(
            (str(m.get("content", "")) for m in reversed(messages) if m.get("role") == "assistant"),
            "",
        )

        llm_messages: list[dict[str, Any]] = [
            {"role": "system", "content": build_system_prompt(user_profile)}
        ]
        for m in messages:
            if m.get("role") in ("user", "assistant", "tool"):
                llm_messages.append({"role": m["role"], "content": str(m.get("content", ""))})

        tool_traces: list[dict[str, Any]] = []
        prompt_tokens = 0
        completion_tokens = 0
        last_preview_total: Optional[float] = None
        last_confirmation_id: Optional[str] = None
        final_text = ""

        for step in range(self.max_steps):
            resp = None
            last_exc = None
            for attempt in range(4):
                try:
                    resp = client.chat.completions.create(
                        model=self.model,
                        messages=llm_messages,
                        tools=GROQ_TOOLS,
                        tool_choice="auto",
                        max_tokens=max_tokens,
                        temperature=temperature,
                    )
                    break
                except Exception as exc:
                    last_exc = exc
                    msg = str(exc).lower()
                    if ("429" in msg or "rate_limit" in msg) and attempt < 3:
                        import asyncio
                        import re
                        m = re.search(r"try again in\s+([0-9.]+)s", str(exc), re.I)
                        wait_s = (float(m.group(1)) + 1.0) if m else (5.0 * (attempt + 1))
                        wait_s = min(30.0, max(2.0, wait_s))
                        logger.warning("Groq rate limit hit on step %d (attempt %d); sleeping %.1fs", step, attempt + 1, wait_s)
                        await asyncio.sleep(wait_s)
                        continue
                    logger.error("Groq completion failed on step %d: %s", step, exc)
                    raise
            if resp is None:
                raise last_exc or RuntimeError("Groq completion failed")

            usage = getattr(resp, "usage", None)
            if usage:
                prompt_tokens += int(getattr(usage, "prompt_tokens", 0) or 0)
                completion_tokens += int(getattr(usage, "completion_tokens", 0) or 0)

            choice = resp.choices[0].message
            tool_calls = getattr(choice, "tool_calls", None) or []

            if not tool_calls:
                final_text = choice.content or ""
                break

            llm_messages.append({
                "role": "assistant",
                "content": choice.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments or "{}",
                        },
                    }
                    for tc in tool_calls
                ],
            })

            for tc in tool_calls:
                t_name = tc.function.name
                raw_args = tc.function.arguments or "{}"
                try:
                    t_args = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                    if not isinstance(t_args, dict):
                        t_args = {}
                except json.JSONDecodeError:
                    t_args = {}

                allowed, block_reason = check_tool_call_guardrail(
                    tool_name=t_name,
                    arguments=t_args,
                    latest_user_message=latest_user_msg,
                    prior_assistant_message=prior_assistant_msg,
                    last_preview_total=last_preview_total,
                    user_profile=user_profile,
                )

                t0 = time.perf_counter()
                if not allowed:
                    t_result = {
                        "ok": False,
                        "error_code": "GUARDRAIL_BLOCKED",
                        "error_message": block_reason,
                    }
                else:
                    try:
                        if self._tool_executor is not None:
                            t_result = await self._tool_executor(t_name, t_args, bearer_token)
                        else:
                            t_result = await call_mcp_tool(self.mcp_url, bearer_token, t_name, t_args)
                    except Exception as exc:
                        t_result = {
                            "ok": False,
                            "error_code": "TOOL_EXECUTION_ERROR",
                            "error_message": str(exc),
                        }
                t_ms = round((time.perf_counter() - t0) * 1000, 1)

                if t_name == "preview_order" and t_result.get("ok"):
                    last_preview_total = float(t_result.get("total_amount", 0))
                    last_confirmation_id = t_result.get("confirmation_id")

                sanitized = sanitize_tool_output_for_llm(t_result)
                tool_traces.append({
                    "tool": t_name,
                    "arguments": t_args,
                    "result": sanitized,
                    "ok": bool(t_result.get("ok", False)),
                    "latency_ms": t_ms,
                })

                compact = _compact_tool_output_for_llm(t_name, sanitized) if isinstance(sanitized, dict) else sanitized
                llm_messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(compact, default=str)[:4500],
                })
        else:
            if not final_text:
                final_text = "I completed several steps but stopped to avoid exceeding my tool-call limit. Please let me know how you'd like to proceed."

        latency_ms = round((time.perf_counter() - started) * 1000, 1)
        return {
            "reply": final_text,
            "tool_traces": tool_traces,
            "tool_call_count": len(tool_traces),
            "last_confirmation_id": last_confirmation_id,
            "last_preview_total": last_preview_total,
            "latency_ms": latency_ms,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "model": self.model,
        }
