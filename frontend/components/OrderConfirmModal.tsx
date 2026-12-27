"use client";

import React, { useEffect, useState } from "react";
import { ShieldCheck, Clock, MapPin, AlertTriangle, X, CheckCircle2 } from "lucide-react";
import type { OrderPreview } from "@/lib/types";

interface OrderConfirmModalProps {
  preview: OrderPreview | null;
  onClose: () => void;
  onConfirm: (opts: {
    confirmationId: string;
    highValueConfirmed: boolean;
    confirmOverBudget: boolean;
    deliveryAddress: string;
  }) => Promise<void>;
}

export function OrderConfirmModal({ preview, onClose, onConfirm }: OrderConfirmModalProps) {
  const [address, setAddress] = useState(preview?.delivery_address || "");
  const [highValueAck, setHighValueAck] = useState(false);
  const [overBudgetAck, setOverBudgetAck] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setAddress(preview?.delivery_address || "");
    setHighValueAck(false);
    setOverBudgetAck(false);
    setError(null);
  }, [preview?.confirmation_id, preview?.delivery_address]);

  if (!preview) return null;

  const needsHV = preview.requires_high_value_confirm;
  const needsBudget = !preview.within_budget;
  const canSubmit = (!needsHV || highValueAck) && (!needsBudget || overBudgetAck) && !submitting;

  const handleConfirm = async () => {
    setError(null);
    setSubmitting(true);
    try {
      await onConfirm({
        confirmationId: preview.confirmation_id,
        highValueConfirmed: highValueAck,
        confirmOverBudget: overBudgetAck,
        deliveryAddress: address || preview.delivery_address,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to place order.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
      <div className="w-full max-w-md rounded-2xl bg-white shadow-2xl border border-slate-200 overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-5 h-5 text-twiggy-500" />
            <div>
              <h2 className="font-bold text-sm text-slate-900">Explicit Order Confirmation</h2>
              <p className="text-[11px] font-mono text-slate-500">{preview.confirmation_id}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-400"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-5 space-y-4 max-h-[75vh] overflow-y-auto">
          {error && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">
              {error}
            </div>
          )}

          <div className="rounded-xl bg-slate-50 border border-slate-200 p-3 space-y-2">
            {preview.items.map((item) => (
              <div key={item.dish_id} className="flex justify-between text-xs">
                <span className="text-slate-700">
                  <strong>{item.quantity}x</strong> {item.name}
                </span>
                <span className="font-semibold text-slate-900">
                  ₹{item.line_total.toFixed(0)}
                </span>
              </div>
            ))}
            <div className="pt-2 mt-2 border-t border-slate-200 space-y-1 text-xs text-slate-600">
              <div className="flex justify-between">
                <span>Subtotal</span>
                <span>₹{preview.subtotal.toFixed(2)}</span>
              </div>
              <div className="flex justify-between">
                <span>Delivery + GST (5%)</span>
                <span>₹{(preview.delivery_fee + preview.taxes).toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-sm font-bold text-slate-900 pt-1">
                <span>Total Payable</span>
                <span>₹{preview.total_amount.toFixed(2)}</span>
              </div>
            </div>
          </div>

          <div>
            <label className="flex items-center gap-1.5 text-xs font-semibold text-slate-700 mb-1">
              <MapPin className="w-3.5 h-3.5 text-twiggy-500" />
              Delivery Address
            </label>
            <input
              value={address || preview.delivery_address}
              onChange={(e) => setAddress(e.target.value)}
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-twiggy-500"
            />
          </div>

          <div className="flex items-center gap-2 text-xs text-slate-600">
            <Clock className="w-4 h-4 text-twiggy-500" />
            Estimated arrival in <strong>{preview.estimated_delivery_minutes} minutes</strong>
          </div>

          {needsHV && (
            <label className="flex items-start gap-2.5 p-3 rounded-xl bg-amber-50 border border-amber-300 cursor-pointer">
              <input
                type="checkbox"
                checked={highValueAck}
                onChange={(e) => setHighValueAck(e.target.checked)}
                className="mt-0.5 accent-twiggy-500"
              />
              <span className="text-xs text-amber-900">
                <strong className="flex items-center gap-1">
                  <AlertTriangle className="w-3.5 h-3.5" /> High-Value Order (&gt; ₹2,000)
                </strong>
                I explicitly confirm placing this order of ₹{preview.total_amount.toFixed(2)}.
              </span>
            </label>
          )}

          {needsBudget && preview.budget && (
            <label className="flex items-start gap-2.5 p-3 rounded-xl bg-rose-50 border border-rose-200 cursor-pointer">
              <input
                type="checkbox"
                checked={overBudgetAck}
                onChange={(e) => setOverBudgetAck(e.target.checked)}
                className="mt-0.5 accent-rose-600"
              />
              <span className="text-xs text-rose-800">
                This total (₹{preview.total_amount.toFixed(2)}) exceeds my budget of ₹
                {preview.budget.toFixed(2)}. Place it anyway.
              </span>
            </label>
          )}
        </div>

        <div className="px-5 py-4 border-t border-slate-200 bg-slate-50 flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl border border-slate-200 bg-white text-xs font-semibold text-slate-600 hover:bg-slate-50"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={!canSubmit}
            onClick={handleConfirm}
            className="px-4 py-2 rounded-xl bg-twiggy-500 hover:bg-twiggy-600 disabled:opacity-50 text-white text-xs font-semibold flex items-center gap-1.5 shadow-sm transition"
          >
            <CheckCircle2 className="w-4 h-4" />
            {submitting ? "Placing Order..." : `Confirm & Place ₹${preview.total_amount.toFixed(0)}`}
          </button>
        </div>
      </div>
    </div>
  );
}
