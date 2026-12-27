"use client";

import React, { useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  CheckCircle2,
  XCircle,
  Loader2,
  Wrench,
  Clock,
  Star,
  Flame,
  Plus,
  ShieldAlert,
} from "lucide-react";
import type { DishSummary, OrderPreview, RestaurantSummary } from "@/lib/types";

interface ToolInvocationPart {
  toolCallId: string;
  toolName: string;
  args: Record<string, unknown>;
  state: "call" | "partial-call" | "result";
  result?: Record<string, unknown>;
}

interface ToolTraceCardProps {
  invocation: ToolInvocationPart;
  onQuickAddDish: (dishId: string) => void;
  onOpenConfirmPreview: (preview: OrderPreview) => void;
}

export function ToolTraceCard({
  invocation,
  onQuickAddDish,
  onOpenConfirmPreview,
}: ToolTraceCardProps) {
  const [expanded, setExpanded] = useState(false);
  const isDone = invocation.state === "result";
  const ok = isDone ? invocation.result?.ok !== false : null;
  const errorMsg = typeof invocation.result?.error_message === "string"
    ? invocation.result.error_message
    : null;

  const restaurants =
    invocation.toolName === "search_restaurants" && Array.isArray(invocation.result?.restaurants)
      ? (invocation.result.restaurants as RestaurantSummary[])
      : null;

  const previewData =
    invocation.toolName === "preview_order" && ok && invocation.result?.confirmation_id
      ? (invocation.result as unknown as OrderPreview)
      : null;

  return (
    <div className="my-2 space-y-2">
      {/* Compact MCP Tool Trace Pill */}
      <div
        className={`rounded-xl border text-xs overflow-hidden transition ${
          !isDone
            ? "border-orange-200 bg-orange-50/70"
            : ok
            ? "border-slate-200 bg-slate-50"
            : "border-rose-200 bg-rose-50"
        }`}
      >
        <button
          type="button"
          onClick={() => setExpanded((e) => !e)}
          className="w-full flex items-center justify-between px-3 py-2 text-left hover:bg-black/[0.02] transition"
        >
          <div className="flex items-center gap-2 min-w-0">
            {!isDone ? (
              <Loader2 className="w-3.5 h-3.5 text-twiggy-500 animate-spin shrink-0" />
            ) : ok ? (
              <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
            ) : (
              <XCircle className="w-3.5 h-3.5 text-rose-600 shrink-0" />
            )}
            <Wrench className="w-3 h-3 text-slate-400 shrink-0" />
            <span className="font-mono font-semibold text-slate-800 truncate">
              {invocation.toolName}
            </span>
            <span
              className={`px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase tracking-wide shrink-0 ${
                !isDone
                  ? "bg-orange-100 text-orange-700"
                  : ok
                  ? "bg-emerald-100 text-emerald-700"
                  : "bg-rose-100 text-rose-700"
              }`}
            >
              {!isDone ? "MCP Calling" : ok ? "OK" : "Blocked"}
            </span>
          </div>
          {expanded ? (
            <ChevronDown className="w-3.5 h-3.5 text-slate-400 shrink-0" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-slate-400 shrink-0" />
          )}
        </button>

        {errorMsg && !expanded && (
          <div className="px-3 pb-2 text-[11px] text-rose-700 flex items-start gap-1.5">
            <ShieldAlert className="w-3.5 h-3.5 shrink-0 mt-0.5" />
            <span>{errorMsg}</span>
          </div>
        )}

        {expanded && (
          <div className="px-3 pb-3 pt-1 border-t border-slate-200/70 space-y-2 bg-white">
            <div>
              <div className="text-[10px] font-semibold uppercase text-slate-400 mb-1">
                Arguments
              </div>
              <pre className="text-[11px] font-mono bg-slate-50 border border-slate-100 rounded-lg p-2 overflow-x-auto text-slate-700">
                {JSON.stringify(invocation.args, null, 2)}
              </pre>
            </div>
            {isDone && (
              <div>
                <div className="text-[10px] font-semibold uppercase text-slate-400 mb-1">
                  MCP Response
                </div>
                <pre className="text-[11px] font-mono bg-slate-50 border border-slate-100 rounded-lg p-2 overflow-x-auto max-h-56 text-slate-700">
                  {JSON.stringify(invocation.result, null, 2)}
                </pre>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Inline Restaurant Cards */}
      {restaurants && restaurants.length > 0 && (
        <div className="grid grid-cols-1 gap-2">
          {restaurants.slice(0, 4).map((r) => (
            <div
              key={r.id}
              className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm hover:border-twiggy-300 transition"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold text-sm text-slate-900">{r.name}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-500 font-mono">
                      {r.id}
                    </span>
                  </div>
                  <p className="text-xs text-slate-500">
                    {r.cuisine} · {r.city} · {r.distance_km} km
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="inline-flex items-center gap-0.5 text-xs font-semibold text-emerald-700 bg-emerald-50 px-1.5 py-0.5 rounded-md">
                    <Star className="w-3 h-3 fill-emerald-600 text-emerald-600" />
                    {r.rating}
                  </span>
                  <span className="inline-flex items-center gap-0.5 text-xs text-slate-600 bg-slate-100 px-1.5 py-0.5 rounded-md">
                    <Clock className="w-3 h-3" />
                    {r.eta_minutes}m
                  </span>
                </div>
              </div>

              {r.matching_dishes && r.matching_dishes.length > 0 && (
                <div className="mt-2.5 pt-2 border-t border-slate-100 space-y-1.5">
                  {r.matching_dishes.slice(0, 3).map((d: DishSummary) => (
                    <div
                      key={d.id}
                      className="flex items-center justify-between gap-2 text-xs"
                    >
                      <div className="flex items-center gap-1.5 min-w-0">
                        <span
                          className={`w-2 h-2 rounded-full shrink-0 ${
                            d.veg_type === "veg"
                              ? "bg-emerald-500"
                              : d.veg_type === "egg"
                              ? "bg-amber-500"
                              : "bg-rose-500"
                          }`}
                        />
                        <span className="font-medium text-slate-800 truncate">{d.name}</span>
                        {d.jain_friendly && (
                          <span className="text-[10px] px-1 rounded bg-lime-100 text-lime-700 font-semibold">
                            Jain
                          </span>
                        )}
                        {d.spice_level >= 3 && (
                          <Flame className="w-3 h-3 text-orange-500 shrink-0" />
                        )}
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="font-semibold text-slate-800">₹{d.price}</span>
                        <button
                          type="button"
                          onClick={() => onQuickAddDish(d.id)}
                          className="inline-flex items-center gap-0.5 px-2 py-1 rounded-lg bg-twiggy-50 hover:bg-twiggy-500 text-twiggy-600 hover:text-white font-semibold text-[11px] border border-twiggy-200 transition"
                        >
                          <Plus className="w-3 h-3" />
                          Add
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Inline Order Confirmation CTA */}
      {previewData && (
        <div className="rounded-xl border-2 border-twiggy-300 bg-twiggy-50/60 p-3.5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-xs font-semibold text-twiggy-800 flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4 text-twiggy-600" />
              Ready to Confirm ·{" "}
              <span className="font-mono">{previewData.confirmation_id}</span>
            </div>
            <p className="text-xs text-slate-600 mt-0.5">
              Total: <strong className="text-slate-900">₹{previewData.total_amount}</strong> · ETA{" "}
              {previewData.estimated_delivery_minutes} mins
              {previewData.requires_high_value_confirm && (
                <span className="ml-2 text-rose-700 font-semibold">
                  (High-value &gt; ₹2,000 confirmation required)
                </span>
              )}
            </p>
          </div>
          <button
            type="button"
            onClick={() => onOpenConfirmPreview(previewData)}
            className="px-3.5 py-2 rounded-xl bg-twiggy-500 hover:bg-twiggy-600 text-white text-xs font-semibold shadow-sm transition"
          >
            Review & Confirm Order
          </button>
        </div>
      )}
    </div>
  );
}
