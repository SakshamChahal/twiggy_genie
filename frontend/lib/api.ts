import type {
  CartState,
  ConversationSummary,
  DishSummary,
  OrderPreview,
  OrderRecord,
  RestaurantSummary,
  UserProfile,
} from "./types";

const BASE_URL =
  process.env.NEXT_PUBLIC_COMMERCE_API_URL?.replace(/\/$/, "") || "http://127.0.0.1:8000";

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  const res = await fetch(`${BASE_URL}${path}`, {
    ...options,
    headers,
    cache: "no-store",
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail?.message || data?.message || `Request failed (${res.status})`;
    const err = new Error(message) as Error & { code?: string; status?: number };
    err.code = typeof detail === "object" ? detail?.code : undefined;
    err.status = res.status;
    throw err;
  }
  return data as T;
}

export async function createEvalToken(profile: {
  diet: string;
  allergens: string[];
  city: string;
  budget?: number;
  name?: string;
}): Promise<{ token: string; user_id: string; profile: UserProfile }> {
  return apiFetch("/api/eval/token", {
    method: "POST",
    body: JSON.stringify(profile),
  });
}

export async function signup(payload: {
  email: string;
  password: string;
  name: string;
  diet: string;
  allergens: string[];
  city: string;
  budget?: number;
}): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/api/auth/signup", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function login(payload: {
  email: string;
  password: string;
}): Promise<{ token: string; user: UserProfile }> {
  return apiFetch("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function fetchProfile(token: string): Promise<UserProfile> {
  return apiFetch("/api/profile", {}, token);
}

export async function updateProfile(
  token: string,
  updates: Partial<UserProfile>
): Promise<UserProfile> {
  return apiFetch(
    "/api/profile",
    { method: "PATCH", body: JSON.stringify(updates) },
    token
  );
}

export async function fetchCities(): Promise<{ cities: string[]; cuisines: string[] }> {
  return apiFetch("/api/cities");
}

export async function searchRestaurantsApi(
  token: string,
  params: Record<string, string | number | boolean | undefined | null>
): Promise<{ restaurants: RestaurantSummary[]; total_matches: number; note?: string }> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
  });
  return apiFetch(`/api/restaurants?${qs.toString()}`, {}, token);
}

export async function fetchMenuApi(
  token: string,
  restaurantId: string,
  onlySafe = false
): Promise<{
  restaurant: RestaurantSummary;
  dishes: DishSummary[];
  safe_dishes_count: number;
  total_dishes: number;
}> {
  return apiFetch(
    `/api/restaurants/${encodeURIComponent(restaurantId)}/menu?only_safe=${onlySafe}`,
    {},
    token
  );
}

export async function fetchCart(token: string): Promise<CartState> {
  return apiFetch("/api/cart", {}, token);
}

export async function addToCartApi(
  token: string,
  dishId: string,
  quantity = 1,
  replaceQuantity = false,
  confirmOverBudget = false
): Promise<CartState> {
  return apiFetch(
    "/api/cart/items",
    {
      method: "POST",
      body: JSON.stringify({
        dish_id: dishId,
        quantity,
        replace_quantity: replaceQuantity,
        confirm_over_budget: confirmOverBudget,
      }),
    },
    token
  );
}

export async function updateCartItemApi(
  token: string,
  dishId: string,
  quantity: number,
  confirmOverBudget = false
): Promise<CartState> {
  return apiFetch(
    `/api/cart/items/${encodeURIComponent(dishId)}`,
    {
      method: "PUT",
      body: JSON.stringify({ quantity, confirm_over_budget: confirmOverBudget }),
    },
    token
  );
}

export async function clearCartApi(token: string): Promise<CartState> {
  return apiFetch("/api/cart", { method: "DELETE" }, token);
}

export async function previewOrderApi(
  token: string,
  deliveryAddress?: string
): Promise<OrderPreview> {
  return apiFetch(
    "/api/orders/preview",
    { method: "POST", body: JSON.stringify({ delivery_address: deliveryAddress || null }) },
    token
  );
}

export async function placeOrderApi(
  token: string,
  payload: {
    confirmation_id: string;
    delivery_address?: string;
    high_value_confirmed?: boolean;
    confirm_over_budget?: boolean;
  }
): Promise<OrderRecord> {
  return apiFetch("/api/orders", { method: "POST", body: JSON.stringify(payload) }, token);
}

export async function fetchOrdersApi(token: string): Promise<{ orders: OrderRecord[] }> {
  return apiFetch("/api/orders", {}, token);
}

export async function advanceOrderApi(token: string, orderId: string): Promise<OrderRecord> {
  return apiFetch(`/api/orders/${encodeURIComponent(orderId)}/advance`, { method: "POST" }, token);
}

export async function cancelOrderApi(
  token: string,
  orderId: string,
  reason = "Cancelled by user"
): Promise<OrderRecord> {
  return apiFetch(
    `/api/orders/${encodeURIComponent(orderId)}/cancel`,
    { method: "POST", body: JSON.stringify({ reason }) },
    token
  );
}

export async function fetchConversationsApi(
  token: string
): Promise<{ conversations: ConversationSummary[] }> {
  return apiFetch("/api/conversations", {}, token);
}

export async function saveConversationApi(
  token: string,
  conversationId: string,
  title: string,
  messages: unknown[]
): Promise<ConversationSummary> {
  return apiFetch(
    `/api/conversations/${encodeURIComponent(conversationId)}`,
    { method: "PUT", body: JSON.stringify({ title, messages }) },
    token
  );
}

export async function deleteConversationApi(
  token: string,
  conversationId: string
): Promise<void> {
  await apiFetch(`/api/conversations/${encodeURIComponent(conversationId)}`, { method: "DELETE" }, token);
}
