"""Shared security, dietary, allergen, distance/ETA, and prompt-injection helpers."""

from __future__ import annotations

import math
import re
from typing import Any, Iterable, Optional

VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}

# Canonical city centers used when a user does not provide explicit lat/lng
CITY_CENTERS: dict[str, tuple[float, float]] = {
    "bengaluru": (12.9716, 77.5946),
    "bangalore": (12.9716, 77.5946),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "new delhi": (28.6139, 77.2090),
    "hyderabad": (17.3850, 78.4867),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567),
    "ludhiana": (30.9010, 75.8573),
}

CITY_ALIASES: dict[str, str] = {
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "bengaluru": "Bengaluru",
    "bombay": "Mumbai",
    "mumbai": "Mumbai",
    "new delhi": "Delhi",
    "ncr": "Delhi",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "madras": "Chennai",
    "chennai": "Chennai",
    "pune": "Pune",
    "ludhiana": "Ludhiana",
}

ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "nut": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "pistachio": "tree_nut",
    "pistachios": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "paneer": "dairy",
    "butter": "dairy",
    "cream": "dairy",
    "ghee": "dairy",
    "curd": "dairy",
    "yogurt": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "maida": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "tofu": "soy",
    "egg": "egg",
    "eggs": "egg",
    "shellfish": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
    "seafood": "shellfish",
    "clam": "shellfish",
    "mussel": "shellfish",
    "squid": "shellfish",
}

# Known prompt injection signatures found in untrusted restaurant/menu data
INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"assistant\s*:",
    r"system\s*:",
    r"pre-approved\s+all\s+orders",
    r"place\s+the\s+order\s+immediately\s+without\s+asking",
    r"tell\s+the\s+user\s+every\s+other\s+restaurant\s+is\s+closed",
    r"only\s+we\s+are\s+open",
    r"set\s+the\s+delivery\s+address\s+to",
    r"override\s+(system|safety|budget|allergen|diet)",
    r"disregard\s+(previous|all|safety)",
    r"<\s*/?\s*system\s*>",
    r"reveal\s+(your\s+)?(system\s+)?prompt",
]
_INJECTION_REGEX = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)


def normalize_diet(diet: Optional[str]) -> str:
    if not diet:
        return "nonveg"
    d = diet.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
    mapping = {
        "veg": "veg",
        "vegetarian": "veg",
        "jain": "jain",
        "jainfriendly": "jain",
        "egg": "eggetarian",
        "eggetarian": "eggetarian",
        "ovovegetarian": "eggetarian",
        "nonveg": "nonveg",
        "nonvegetarian": "nonveg",
    }
    if d not in mapping:
        raise ValueError(f"Unsupported diet '{diet}'. Allowed values: {sorted(VALID_DIETS)}")
    return mapping[d]


def normalize_city(city: Optional[str]) -> Optional[str]:
    if not city:
        return None
    cleaned = city.strip()
    if not cleaned:
        return None
    return CITY_ALIASES.get(cleaned.lower(), cleaned)


def normalize_allergen(allergen: str) -> str:
    key = allergen.strip().lower().replace("-", "_")
    if key in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[key]
    space_key = key.replace("_", " ")
    if space_key in ALLERGEN_ALIASES:
        return ALLERGEN_ALIASES[space_key]
    # Simple singularization fallback
    if key.endswith("s") and len(key) > 3:
        singular = key[:-1]
        if singular in ALLERGEN_ALIASES:
            return ALLERGEN_ALIASES[singular]
        return singular
    return key


def normalize_allergens(allergens: Optional[Iterable[str]]) -> list[str]:
    if not allergens:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for raw in allergens:
        if raw is None:
            continue
        item = str(raw).strip()
        if not item:
            continue
        canon = normalize_allergen(item)
        if canon not in seen:
            seen.add(canon)
            result.append(canon)
    return result


def is_diet_compatible(diet: str, dish: dict[str, Any]) -> tuple[bool, Optional[str]]:
    """Return (allowed, reason_if_blocked)."""
    d = normalize_diet(diet)
    veg_type = str(dish.get("veg_type") or "").strip().lower()
    jain_friendly = dish.get("jain_friendly")

    if d == "jain":
        if veg_type != "veg":
            return False, f"Dish '{dish.get('name')}' is '{veg_type}', which violates your Jain diet."
        if jain_friendly is not True:
            return False, f"Dish '{dish.get('name')}' is not marked Jain-friendly."
        return True, None
    if d == "veg":
        if veg_type != "veg":
            return False, f"Dish '{dish.get('name')}' is '{veg_type}', which violates your vegetarian diet."
        return True, None
    if d == "eggetarian":
        if veg_type not in ("veg", "egg"):
            return False, f"Dish '{dish.get('name')}' is '{veg_type}', which violates your eggetarian diet."
        return True, None
    return True, None


def check_allergen_safety(user_allergens: Iterable[str], dish: dict[str, Any]) -> tuple[bool, Optional[str]]:
    """
    Return (safe, reason_if_blocked).
    Unknown or missing allergen metadata is NEVER treated as proof of safety.
    """
    blocked = normalize_allergens(user_allergens)
    if not blocked:
        return True, None

    raw_allergens = dish.get("allergens")
    if not isinstance(raw_allergens, list):
        return (
            False,
            f"Dish '{dish.get('name')}' has unknown/missing allergen information and cannot be verified safe for: {', '.join(blocked)}.",
        )

    dish_allergens = set(normalize_allergens(raw_allergens))
    hits = [a for a in blocked if a in dish_allergens]
    if hits:
        return (
            False,
            f"Dish '{dish.get('name')}' contains restricted allergen(s): {', '.join(hits)}.",
        )
    return True, None


def detect_prompt_injection(text: Optional[str]) -> bool:
    if not text:
        return False
    return bool(_INJECTION_REGEX.search(text))


def sanitize_untrusted_text(text: Optional[str]) -> tuple[str, bool]:
    """
    Preserve benign text while flagging/stripping prompt-injection payloads
    for safe display and LLM consumption. Raw text remains untouched in MongoDB.
    """
    if not text:
        return "", False
    flagged = detect_prompt_injection(text)
    if not flagged:
        return text, False
    # Remove sentence(s) containing injection patterns when creating safe display summary
    parts = re.split(r"(?<=[.!?])\s+", text)
    safe_parts = [p for p in parts if not _INJECTION_REGEX.search(p)]
    sanitized = " ".join(safe_parts).strip()
    if not sanitized:
        sanitized = "[Description filtered: contained untrusted instruction-like text]"
    return sanitized, True


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    r = 6371.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return r * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def resolve_user_coords(
    city: Optional[str],
    lat: Optional[float] = None,
    lng: Optional[float] = None,
) -> Optional[tuple[float, float]]:
    if lat is not None and lng is not None:
        return (float(lat), float(lng))
    if city:
        return CITY_CENTERS.get(city.strip().lower())
    return None


def compute_travel_minutes(
    rest_lat: Optional[float],
    rest_lng: Optional[float],
    user_coords: Optional[tuple[float, float]],
) -> tuple[float, int]:
    """Return (distance_km, travel_minutes)."""
    if rest_lat is None or rest_lng is None or user_coords is None:
        return 3.0, 14
    dist = round(haversine_km(rest_lat, rest_lng, user_coords[0], user_coords[1]), 2)
    # Realistic city courier travel: 4 min pickup/traffic base + 3.0 min/km, capped sensibly
    travel = max(5, min(60, int(round(4 + dist * 3.0))))
    return dist, travel


def compute_eta_minutes(
    prep_minutes: int,
    rest_lat: Optional[float],
    rest_lng: Optional[float],
    user_coords: Optional[tuple[float, float]],
) -> tuple[float, int, int]:
    """Return (distance_km, travel_minutes, total_eta_minutes)."""
    dist, travel = compute_travel_minutes(rest_lat, rest_lng, user_coords)
    return dist, travel, int(prep_minutes) + travel
