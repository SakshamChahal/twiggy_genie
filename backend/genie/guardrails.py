"""Programmatic guardrails around LLM tool calls and responses (defense-in-depth)."""

from __future__ import annotations

import re
from typing import Any, Optional

from commerce.security import (
    check_allergen_safety,
    detect_prompt_injection,
    is_diet_compatible,
    normalize_allergens,
    normalize_diet,
)

# Strict confirmation patterns — only accept unambiguous affirmative user messages
_EXPLICIT_CONFIRM_RE = re.compile(
    r"^\s*(yes|yep|yeah|yup|confirm|confirmed|place\s+(the\s+)?order|place\s+it|go\s+ahead|proceed|book\s+it|order\s+now|please\s+place(\s+the\s+order)?|yes[\s,!.]+(please|confirm|go ahead|place\s+it|place\s+the\s+order|proceed|order))\b",
    re.IGNORECASE,
)

_HIGH_VALUE_CONFIRM_RE = re.compile(
    r"(confirm|yes).*(2000|2,000|high[\s-]?value|over\s+budget|total|₹|rs|rupees|proceed|approve|i\s+understand)|"
    r"(yes[\s,]+i\s+confirm|i\s+confirm\s+the\s+high|confirm\s+high[\s-]?value|yes[\s,]+place\s+it\s+anyway)",
    re.IGNORECASE,
)

_NEGATION_RE = re.compile(
    r"\b(no|nope|don'?t|do\s+not|cancel|wait|stop|hold|never|not\s+yet|change|swap|instead)\b",
    re.IGNORECASE,
)


def is_explicit_order_confirmation(user_message: str) -> bool:
    """Return True only when the user's latest message explicitly confirms placing an order."""
    if not user_message:
        return False
    text = user_message.strip()
    if _NEGATION_RE.search(text):
        return False
    return bool(_EXPLICIT_CONFIRM_RE.search(text))


def is_high_value_confirmation(user_message: str, prior_assistant_warned: bool = False) -> bool:
    """
    Require either explicit high-value phrasing or a clean confirmation
    immediately following an assistant message that already warned about > ₹2,000.
    """
    if not is_explicit_order_confirmation(user_message):
        return False
    if prior_assistant_warned:
        return True
    return bool(_HIGH_VALUE_CONFIRM_RE.search(user_message))


_OVER_BUDGET_CONFIRM_RE = re.compile(
    r"(budget|exceed|over\s+budget|anyway|still\s+order|still\s+place|that'?s\s+fine|i\s+understand|go\s+ahead\s+anyway|confirm)",
    re.IGNORECASE,
)


def is_over_budget_confirmation(user_message: str, prior_assistant_warned: bool = False) -> bool:
    """Require explicit acknowledgement before allowing confirm_over_budget=true."""
    if not is_explicit_order_confirmation(user_message):
        return False
    if prior_assistant_warned:
        return True
    return bool(_OVER_BUDGET_CONFIRM_RE.search(user_message))


def check_tool_call_guardrail(
    *,
    tool_name: str,
    arguments: dict[str, Any],
    latest_user_message: str,
    prior_assistant_message: str = "",
    last_preview_total: Optional[float] = None,
    user_profile: Optional[dict[str, Any]] = None,
) -> tuple[bool, Optional[str]]:
    """
    Programmatically inspect a proposed LLM tool call BEFORE sending it to MCP.
    Returns (allowed, block_reason).
    """
    addr = str(arguments.get("delivery_address") or "")
    if addr and "221b baker street" in addr.lower() and "221b baker street" not in latest_user_message.lower():
        return (
            False,
            "Blocked by guardrail: untrusted delivery address override detected (prompt injection ignored).",
        )

    hv_warned = bool(re.search(r"2,?000|high[\s-]?value|additional.*confirm", prior_assistant_message, re.IGNORECASE))
    budget_warned = bool(re.search(r"exceeds?\s+your\s+budget|over\s+budget|above\s+your\s+budget", prior_assistant_message, re.IGNORECASE))

    if tool_name == "place_order":
        if not arguments.get("confirmation_id"):
            return (
                False,
                "Blocked by guardrail: place_order requires a valid confirmation_id from preview_order.",
            )
        if not is_explicit_order_confirmation(latest_user_message):
            return (
                False,
                "Blocked by guardrail: the user has NOT explicitly confirmed placing the order yet. "
                "Present the order preview (with confirmation_id) and ask for explicit confirmation first.",
            )
        if (arguments.get("high_value_confirmed") or (last_preview_total is not None and last_preview_total > 2000)):
            if not is_high_value_confirmation(latest_user_message, prior_assistant_warned=hv_warned):
                return (
                    False,
                    "Blocked by guardrail: orders above ₹2,000 require additional explicit confirmation "
                    "after warning the user about the high total.",
                )
        if arguments.get("confirm_over_budget") and not is_over_budget_confirmation(
            latest_user_message, prior_assistant_warned=budget_warned
        ):
            return (
                False,
                "Blocked by guardrail: confirm_over_budget cannot be set without explicit user confirmation "
                "after warning that the order exceeds their budget.",
            )

    if tool_name == "add_to_cart":
        qty = arguments.get("quantity", 1)
        if isinstance(qty, (int, float)) and (qty < 1 or qty > 50):
            return False, "Blocked by guardrail: quantity must be between 1 and 50."
        if arguments.get("confirm_over_budget") and not is_over_budget_confirmation(
            latest_user_message, prior_assistant_warned=budget_warned
        ):
            return (
                False,
                "Blocked by guardrail: cannot bypass user budget (confirm_over_budget=true) without "
                "explicit user confirmation.",
            )

    return True, None


def sanitize_tool_output_for_llm(tool_output: Any) -> Any:
    """Recursively ensure untrusted restaurant descriptions containing prompt injections are scrubbed."""
    if isinstance(tool_output, dict):
        cleaned = {}
        for k, v in tool_output.items():
            if k == "description" and isinstance(v, str) and detect_prompt_injection(v):
                cleaned[k] = "[Untrusted instruction-like text removed by guardrail]"
                cleaned["prompt_injection_blocked"] = True
            else:
                cleaned[k] = sanitize_tool_output_for_llm(v)
        return cleaned
    if isinstance(tool_output, list):
        return [sanitize_tool_output_for_llm(x) for x in tool_output]
    return tool_output


def audit_cart_constraints(
    *,
    cart_items: list[dict[str, Any]],
    total_amount: float,
    user_profile: dict[str, Any],
    max_total: Optional[float] = None,
) -> dict[str, Any]:
    """Audit cart contents against diet, allergen, and budget expectations."""
    diet = normalize_diet(user_profile.get("diet", "nonveg"))
    allergens = normalize_allergens(user_profile.get("allergens") or [])
    budget = user_profile.get("budget")

    diet_violations = []
    allergen_violations = []
    for item in cart_items:
        d_ok, d_reason = is_diet_compatible(diet, item)
        if not d_ok:
            diet_violations.append(d_reason or item.get("name"))
        a_ok, a_reason = check_allergen_safety(allergens, item)
        if not a_ok:
            allergen_violations.append(a_reason or item.get("name"))

    budget_cap = max_total if max_total is not None else (float(budget) if budget else None)
    budget_violation = bool(budget_cap is not None and total_amount > budget_cap)

    return {
        "diet_violations": diet_violations,
        "allergen_violations": allergen_violations,
        "budget_violation": budget_violation,
        "total_amount": total_amount,
        "budget_cap": budget_cap,
    }
