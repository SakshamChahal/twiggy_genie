"""Idempotent dataset importer for Twiggy Genie (v1) restaurants and dishes."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Optional

from pymongo import UpdateOne

from .config import settings
from .database import get_db
from .security import detect_prompt_injection, normalize_allergens

logger = logging.getLogger("twiggy.importer")


def load_json_file(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise ValueError(f"Expected JSON list in {path}, got {type(data).__name__}")
    return data


def import_dataset(dataset_dir: Optional[Path] = None) -> dict[str, Any]:
    """
    Idempotently upsert all restaurants and dishes from Twiggy Genie v1 JSON files
    into MongoDB. Running this multiple times never duplicates records.
    Preserves every dataset field and ID verbatim (R001..R120, D0001..D3000).
    """
    target_dir = dataset_dir or settings.resolve_dataset_dir()
    restaurants_path = target_dir / "restaurants.json"
    dishes_path = target_dir / "dishes.json"

    if not restaurants_path.exists() or not dishes_path.exists():
        raise FileNotFoundError(
            f"Dataset files not found in '{target_dir}'. "
            "Expected restaurants.json and dishes.json."
        )

    db = get_db()
    raw_restaurants = load_json_file(restaurants_path)
    raw_dishes = load_json_file(dishes_path)

    rest_ops: list[UpdateOne] = []
    injection_flagged = 0
    for r in raw_restaurants:
        doc = dict(r)
        # Preserve original description verbatim; record audit flag only
        has_inj = detect_prompt_injection(doc.get("description"))
        if has_inj:
            injection_flagged += 1
        doc["has_prompt_injection"] = has_inj
        rest_ops.append(
            UpdateOne({"id": doc["id"]}, {"$set": doc}, upsert=True)
        )

    if rest_ops:
        try:
            db["restaurants"].bulk_write(rest_ops, ordered=False)
        except TypeError:
            # Compatibility fallback for older mongomock versions vs pymongo>=4.12
            for op in rest_ops:
                db["restaurants"].update_one(op._filter, op._doc, upsert=True)

    dish_ops: list[UpdateOne] = []
    for d in raw_dishes:
        doc = dict(d)
        # Preserve missing/unknown allergen state if ever None; normalize list items
        if isinstance(doc.get("allergens"), list):
            doc["allergens"] = normalize_allergens(doc["allergens"])
        dish_ops.append(
            UpdateOne({"id": doc["id"]}, {"$set": doc}, upsert=True)
        )

    if dish_ops:
        try:
            db["dishes"].bulk_write(dish_ops, ordered=False)
        except TypeError:
            for op in dish_ops:
                db["dishes"].update_one(op._filter, op._doc, upsert=True)

    rest_count = db["restaurants"].count_documents({})
    dish_count = db["dishes"].count_documents({})

    summary = {
        "dataset_dir": str(target_dir),
        "source_restaurants": len(raw_restaurants),
        "source_dishes": len(raw_dishes),
        "db_restaurants": rest_count,
        "db_dishes": dish_count,
        "restaurants_flagged_prompt_injection": injection_flagged,
    }
    logger.info("Dataset import complete: %s", summary)
    return summary


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    result = import_dataset()
    print(json.dumps(result, indent=2))
