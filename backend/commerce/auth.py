"""Authentication, password hashing (scrypt), JWT tokens, and FastAPI user isolation."""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import jwt
from fastapi import Depends, Header, HTTPException, status

from .config import settings
from .database import get_db
from .security import normalize_allergens, normalize_city, normalize_diet, resolve_user_coords


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, salt_hex, hash_hex = stored_hash.split("$", 2)
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        actual = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def create_access_token(user_id: str, extra: Optional[dict[str, Any]] = None) -> str:
    now = _utcnow()
    payload: dict[str, Any] = {
        "sub": user_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.JWT_EXPIRE_MINUTES)).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.effective_jwt_secret(), algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    try:
        return jwt.decode(token, settings.effective_jwt_secret(), algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication token has expired.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc


def serialize_user(doc: dict[str, Any]) -> dict[str, Any]:
    return {
        "user_id": doc["user_id"],
        "email": doc.get("email"),
        "name": doc.get("name", "User"),
        "diet": doc.get("diet", "veg"),
        "allergens": list(doc.get("allergens") or []),
        "city": doc.get("city"),
        "budget": doc.get("budget"),
        "address": doc.get("address"),
        "lat": doc.get("lat"),
        "lng": doc.get("lng"),
        "is_eval": bool(doc.get("is_eval", False)),
    }


def create_user_record(
    *,
    name: str,
    diet: str,
    allergens: list[str],
    city: Optional[str],
    budget: Optional[float],
    email: Optional[str] = None,
    password: Optional[str] = None,
    address: Optional[str] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    is_eval: bool = False,
) -> dict[str, Any]:
    db = get_db()
    canon_diet = normalize_diet(diet)
    canon_allergens = normalize_allergens(allergens)
    canon_city = normalize_city(city)
    coords = resolve_user_coords(canon_city, lat, lng)

    if email:
        clean_email = email.strip().lower()
        existing = db["users"].find_one({"email": clean_email})
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )
    else:
        clean_email = None

    prefix = "eval_" if is_eval else "usr_"
    user_id = f"{prefix}{uuid.uuid4().hex[:16]}"
    now_iso = _utcnow().isoformat()

    doc: dict[str, Any] = {
        "user_id": user_id,
        "name": name.strip() or ("Eval User" if is_eval else "Twiggy User"),
        "diet": canon_diet,
        "allergens": canon_allergens,
        "city": canon_city,
        "budget": float(budget) if budget is not None and budget > 0 else None,
        "address": address or (f"{canon_city} City Center" if canon_city else "Default Delivery Address"),
        "lat": coords[0] if coords else None,
        "lng": coords[1] if coords else None,
        "is_eval": is_eval,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    if clean_email:
        doc["email"] = clean_email
    if password:
        doc["password_hash"] = hash_password(password)

    db["users"].insert_one(doc)
    return doc


def get_current_user(authorization: Optional[str] = Header(default=None)) -> dict[str, Any]:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header. Provide 'Authorization: Bearer <token>'.",
        )
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format. Expected 'Bearer <token>'.",
        )
    token = parts[1].strip()
    payload = decode_access_token(token)
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token is missing subject (user_id).",
        )
    db = get_db()
    user = db["users"].find_one({"user_id": user_id})
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user does not exist.",
        )
    return user
