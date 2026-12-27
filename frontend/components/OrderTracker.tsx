"use client";

import React from "react";
import { CheckCircle2, Clock, FastForward, XCircle, Package } from "lucide-react";
import type { OrderRecord } from "@/lib/types";

const STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];

const STEP_LABELS: Record<string, string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "Out for Delivery",
  DELIVERED: "Delivered",
};

interface OrderTrackerProps {
  orders: OrderRecord[];
  onAdvance: (orderId: string) => Promise<void>;
  onCancel: (orderId: string) => Promise<void>;
  onRefresh: () => void;
}

export function OrderTracker({ orders, onAdvance, onCancel, onRefresh }: OrderTrackerProps) {
  return (
    <div className="h-full overflow-y-auto p-6 space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-slate-900">Your Orders</h2>
          <p className="text-xs text-slate-500 mt-0.5">
            Track live order lifecycle stages or simulate status progression.
          </p>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="px-3 py-1.5 rounded-xl border border-slate-200 text-xs font-semibold text-slate-600 hover:bg-slate-50"
        >
          Refresh
        </button>
      </div>

      {orders.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-slate-300 bg-slate-50 p-10 text-center">
          <Package className="w-8 h-8 text-slate-300 mx-auto mb-2" />
          <p className="text-sm font-semibold text-slate-600">No orders placed yet</p>
          <p className="text-xs text-slate-400 mt-1">
            Confirm an order in Genie Chat or from the Live Cart to track it here.
          </p>
        </div>
      ) : (
        <div className="space-y-4">
          {orders.map((order) => {
            const isCancelled = order.status === "CANCELLED";
            const isDelivered = order.status === "DELIVERED";
            const currentIdx = STEPS.indexOf(order.status);
            const canCancel = !isCancelled && !isDelivered && order.status !== "OUT_FOR_DELIVERY";

            return (
              <div
                key={order.order_id}
                className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm space-y-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-sm text-slate-900">
                        {order.order_id}
                      </span>
                      <span
                        className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${
                          isCancelled
                            ? "bg-rose-100 text-rose-700"
                            : isDelivered
                            ? "bg-emerald-100 text-emerald-700"
                            : "bg-twiggy-100 text-twiggy-700"
                        }`}
                      >
                        {order.status.replace(/_/g, " ")}
                      </span>
                    </div>
                    <p className="text-xs text-slate-500 mt-1">
                      {order.delivery_address} · ETA {order.estimated_delivery_minutes} mins ·{" "}
                      <strong className="text-slate-800">₹{order.total_amount.toFixed(2)}</strong>
                    </p>
                  </div>

                  <div className="flex items-center gap-2">
                    {!isCancelled && !isDelivered && (
                      <button
                        type="button"
                        onClick={() => onAdvance(order.order_id)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-twiggy-500 hover:bg-twiggy-600 text-white text-xs font-semibold transition"
                      >
                        <FastForward className="w-3.5 h-3.5" />
                        Advance Status
                      </button>
                    )}
                    {canCancel && (
                      <button
                        type="button"
                        onClick={() => onCancel(order.order_id)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold transition"
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        Cancel
                      </button>
                    )}
                  </div>
                </div>

                {/* Horizontal Timeline */}
                {!isCancelled && (
                  <div className="flex items-center justify-between pt-2">
                    {STEPS.map((st, idx) => {
                      const done = idx <= currentIdx;
                      return (
                        <React.Fragment key={st}>
                          <div className="flex flex-col items-center text-center min-w-[60px]">
                            <div
                              className={`w-7 h-7 rounded-full flex items-center justify-center border-2 transition ${
                                done
                                  ? "bg-twiggy-500 border-twiggy-500 text-white"
                                  : "bg-white border-slate-200 text-slate-300"
                              }`}
                            >
                              {done ? (
                                <CheckCircle2 className="w-4 h-4" />
                              ) : (
                                <Clock className="w-3.5 h-3.5" />
                              )}
                            </div>
                            <span
                              className={`text-[10px] mt-1 font-semibold ${
                                done ? "text-slate-900" : "text-slate-400"
                              }`}
                            >
                              {STEP_LABELS[st]}
                            </span>
                          </div>
                          {idx < STEPS.length - 1 && (
                            <div
                              className={`flex-1 h-0.5 mx-1 mb-4 ${
                                idx < currentIdx ? "bg-twiggy-500" : "bg-slate-200"
                              }`}
                            />
                          )}
                        </React.Fragment>
                      );
                    })}
                  </div>
                )}

                <div className="pt-3 border-t border-slate-100 flex flex-wrap gap-2">
                  {order.items.map((item) => (
                    <span
                      key={item.dish_id}
                      className="text-[11px] px-2.5 py-1 rounded-lg bg-slate-50 border border-slate-200 text-slate-700"
                    >
                      {item.quantity}x {item.name}
                    </span>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
