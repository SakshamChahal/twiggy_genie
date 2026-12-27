"use client";

import React from "react";
import {
  ShoppingBag,
  Minus,
  Plus,
  Trash2,
  Clock,
  AlertTriangle,
  ArrowRight,
  Flame,
} from "lucide-react";
import type { CartState } from "@/lib/types";

interface CartPanelProps {
  cart: CartState | null;
  loading: boolean;
  onUpdateQuantity: (dishId: string, quantity: number) => void;
  onClearCart: () => void;
  onPreviewOrder: () => void;
}

export function CartPanel({
  cart,
  loading,
  onUpdateQuantity,
  onClearCart,
  onPreviewOrder,
}: CartPanelProps) {
  const items = cart?.items || [];
  const budgetPct =
    cart?.budget && cart.budget > 0
      ? Math.min(100, Math.round((cart.estimated_total / cart.budget) * 100))
      : 0;

  return (
    <aside className="flex flex-col h-full bg-white border-l border-slate-200">
      <div className="px-4 py-4 border-b border-slate-200 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className="w-8 h-8 rounded-xl bg-twiggy-50 text-twiggy-600 flex items-center justify-center">
            <ShoppingBag className="w-4 h-4" />
          </div>
          <div>
            <h2 className="font-bold text-sm text-slate-900">Live Cart</h2>
            <p className="text-[11px] text-slate-500">
              {cart?.item_count || 0} item{(cart?.item_count || 0) === 1 ? "" : "s"}
              {cart?.estimated_delivery_minutes ? ` · ${cart.estimated_delivery_minutes}m ETA` : ""}
            </p>
          </div>
        </div>
        {items.length > 0 && (
          <button
            type="button"
            onClick={onClearCart}
            className="text-[11px] font-medium text-slate-400 hover:text-rose-600 transition"
          >
            Clear
          </button>
        )}
      </div>

      {/* Budget Progress Bar */}
      {cart?.budget && cart.budget > 0 && (
        <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-100">
          <div className="flex items-center justify-between text-[11px] mb-1">
            <span className="font-medium text-slate-600">Budget Tracker</span>
            <span
              className={`font-semibold ${
                cart.within_budget ? "text-emerald-700" : "text-rose-600"
              }`}
            >
              ₹{cart.estimated_total.toFixed(0)} / ₹{cart.budget.toFixed(0)}
            </span>
          </div>
          <div className="h-1.5 w-full rounded-full bg-slate-200 overflow-hidden">
            <div
              className={`h-full rounded-full transition-all ${
                !cart.within_budget
                  ? "bg-rose-500"
                  : budgetPct > 80
                  ? "bg-amber-500"
                  : "bg-emerald-500"
              }`}
              style={{ width: `${budgetPct}%` }}
            />
          </div>
        </div>
      )}

      {/* Items List */}
      <div className="flex-1 overflow-y-auto p-4 space-y-3">
        {items.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center px-4">
            <div className="w-12 h-12 rounded-2xl bg-slate-100 text-slate-400 flex items-center justify-center mb-3">
              <ShoppingBag className="w-6 h-6" />
            </div>
            <p className="text-sm font-semibold text-slate-700">Your cart is empty</p>
            <p className="text-xs text-slate-400 mt-1">
              Ask Genie to find dishes or browse restaurants to add items.
            </p>
          </div>
        ) : (
          items.map((item) => (
            <div
              key={item.dish_id}
              className="rounded-xl border border-slate-200 p-3 bg-white hover:border-slate-300 transition"
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-1.5">
                    <span
                      className={`w-2 h-2 rounded-full shrink-0 ${
                        item.veg_type === "veg"
                          ? "bg-emerald-500"
                          : item.veg_type === "egg"
                          ? "bg-amber-500"
                          : "bg-rose-500"
                      }`}
                    />
                    <span className="text-xs font-semibold text-slate-900 truncate">
                      {item.name}
                    </span>
                    {item.spice_level >= 3 && (
                      <Flame className="w-3 h-3 text-orange-500 shrink-0" />
                    )}
                  </div>
                  <p className="text-[11px] text-slate-500 truncate mt-0.5">
                    {item.restaurant_name} · ₹{item.unit_price}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onUpdateQuantity(item.dish_id, 0)}
                  className="text-slate-300 hover:text-rose-500 transition p-0.5"
                  aria-label="Remove item"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>

              <div className="flex items-center justify-between mt-2.5">
                <div className="inline-flex items-center rounded-lg border border-slate-200 bg-slate-50">
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => onUpdateQuantity(item.dish_id, item.quantity - 1)}
                    className="p-1.5 text-slate-600 hover:text-twiggy-600 disabled:opacity-50"
                  >
                    <Minus className="w-3 h-3" />
                  </button>
                  <span className="px-2.5 text-xs font-bold text-slate-800">{item.quantity}</span>
                  <button
                    type="button"
                    disabled={loading}
                    onClick={() => onUpdateQuantity(item.dish_id, item.quantity + 1)}
                    className="p-1.5 text-slate-600 hover:text-twiggy-600 disabled:opacity-50"
                  >
                    <Plus className="w-3 h-3" />
                  </button>
                </div>
                <span className="text-xs font-bold text-slate-900">
                  ₹{item.line_total.toFixed(0)}
                </span>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Bill Summary & Checkout CTA */}
      {items.length > 0 && cart && (
        <div className="p-4 border-t border-slate-200 bg-slate-50/70 space-y-3">
          {cart.requires_high_value_confirm && (
            <div className="flex items-start gap-2 p-2.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-[11px]">
              <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
              <span>Orders above ₹2,000 require additional explicit confirmation.</span>
            </div>
          )}

          <div className="space-y-1.5 text-xs">
            <div className="flex justify-between text-slate-600">
              <span>Subtotal</span>
              <span>₹{cart.subtotal.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-slate-600">
              <span>Delivery Fee</span>
              <span>₹{cart.delivery_fee.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-slate-600">
              <span>GST & Taxes (5%)</span>
              <span>₹{cart.taxes.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-sm font-bold text-slate-900 pt-2 border-t border-slate-200">
              <span>Total</span>
              <span>₹{cart.estimated_total.toFixed(2)}</span>
            </div>
          </div>

          <div className="flex items-center justify-between text-[11px] text-slate-500">
            <span className="inline-flex items-center gap-1">
              <Clock className="w-3.5 h-3.5 text-twiggy-500" />
              Est. delivery: <strong>{cart.estimated_delivery_minutes} mins</strong>
            </span>
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={onPreviewOrder}
            className="w-full py-2.5 px-4 rounded-xl bg-twiggy-500 hover:bg-twiggy-600 disabled:opacity-60 text-white text-sm font-semibold shadow-sm flex items-center justify-center gap-2 transition"
          >
            Preview Order
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      )}
    </aside>
  );
}
