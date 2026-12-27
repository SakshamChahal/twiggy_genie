export type DietType = "veg" | "jain" | "eggetarian" | "nonveg";

export interface UserProfile {
  user_id: string;
  email?: string | null;
  name: string;
  diet: DietType;
  allergens: string[];
  city?: string | null;
  budget?: number | null;
  address?: string | null;
  lat?: number | null;
  lng?: number | null;
  is_eval?: boolean;
}

export interface DishSummary {
  id: string;
  restaurant_id?: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[] | null;
  allergen_info_known?: boolean;
  price: number;
  prep_minutes: number;
  eta_minutes: number;
  rating: number;
  diet_compatible?: boolean;
  allergen_safe?: boolean;
  is_safe_for_user?: boolean;
  blocked_reasons?: string[];
}

export interface RestaurantSummary {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  prompt_injection_filtered?: boolean;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km: number;
  travel_minutes: number;
  eta_minutes: number;
  estimated_delivery_range?: string;
  min_dish_price?: number;
  max_dish_price?: number;
  safe_dish_count?: number;
  matching_dishes?: DishSummary[];
}

export interface CartItem {
  dish_id: string;
  restaurant_id: string;
  restaurant_name: string;
  name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  unit_price: number;
  prep_minutes: number;
  quantity: number;
  line_total: number;
}

export interface CartState {
  user_id: string;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  estimated_total: number;
  estimated_delivery_minutes: number;
  version: number;
  budget: number | null;
  budget_remaining: number | null;
  within_budget: boolean;
  requires_high_value_confirm: boolean;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  ttl_seconds: number;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total_amount: number;
  estimated_delivery_minutes: number;
  delivery_address: string;
  budget: number | null;
  within_budget: boolean;
  requires_high_value_confirm: boolean;
  warnings: string[];
  status: string;
}

export interface OrderStatusStep {
  status: string;
  timestamp: string;
  note: string;
}

export interface OrderRecord {
  order_id: string;
  user_id: string;
  confirmation_id?: string;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  taxes: number;
  total_amount: number;
  estimated_delivery_minutes: number;
  delivery_address: string;
  status: string;
  status_history: OrderStatusStep[];
  lifecycle_steps: string[];
  created_at: string;
  updated_at: string;
}

export interface ConversationSummary {
  conversation_id: string;
  title: string;
  messages: unknown[];
  created_at: string;
  updated_at: string;
}
