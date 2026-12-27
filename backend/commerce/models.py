"""Pydantic request and response schemas for Twiggy Commerce API."""

from __future__ import annotations

from typing import Any, Literal, Optional
from pydantic import BaseModel, Field

DietType = Literal["veg", "jain", "eggetarian", "nonveg"]

ORDER_STATUSES = [
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
]


# --- Auth & Profile ---
class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=200)
    password: str = Field(..., min_length=6, max_length=128)
    name: str = Field(..., min_length=1, max_length=120)
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: Optional[str] = "Bengaluru"
    budget: Optional[float] = Field(default=None, gt=0)
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


class LoginRequest(BaseModel):
    email: str
    password: str


class EvalTokenRequest(BaseModel):
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: Optional[str] = None
    budget: Optional[float] = Field(default=None, gt=0)
    name: Optional[str] = None
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


class EvalTokenResponse(BaseModel):
    token: str
    user_id: str
    profile: dict[str, Any]


class ProfileUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    diet: Optional[str] = None
    allergens: Optional[list[str]] = None
    city: Optional[str] = None
    budget: Optional[float] = Field(default=None, ge=0)
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


class UserProfileResponse(BaseModel):
    user_id: str
    email: Optional[str] = None
    name: str
    diet: str
    allergens: list[str]
    city: Optional[str] = None
    budget: Optional[float] = None
    address: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    is_eval: bool = False


class AuthResponse(BaseModel):
    token: str
    token_type: str = "bearer"
    user: UserProfileResponse


# --- Cart ---
class AddToCartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)
    replace_quantity: bool = False
    confirm_over_budget: bool = False


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)
    confirm_over_budget: bool = False


class CartItem(BaseModel):
    dish_id: str
    restaurant_id: str
    restaurant_name: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: float
    prep_minutes: int
    quantity: int
    line_total: float


class CartResponse(BaseModel):
    user_id: str
    items: list[CartItem]
    item_count: int
    subtotal: float
    delivery_fee: float
    taxes: float
    estimated_total: float
    estimated_delivery_minutes: int
    version: int
    budget: Optional[float] = None
    budget_remaining: Optional[float] = None
    within_budget: bool = True
    requires_high_value_confirm: bool = False


# --- Orders ---
class PreviewOrderRequest(BaseModel):
    delivery_address: Optional[str] = None


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    delivery_address: Optional[str] = None
    high_value_confirmed: bool = False
    confirm_over_budget: bool = False


class CancelOrderRequest(BaseModel):
    reason: Optional[str] = "Cancelled by user"


class ConversationCreateRequest(BaseModel):
    title: str = "New Order Chat"


class ConversationSaveRequest(BaseModel):
    title: Optional[str] = None
    messages: list[dict[str, Any]] = Field(default_factory=list)
