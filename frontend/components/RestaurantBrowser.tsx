"use client";

import React, { useEffect, useState } from "react";
import { Search, Star, Clock, Flame, Plus, ArrowLeft, ShieldAlert, Check } from "lucide-react";
import { fetchMenuApi, searchRestaurantsApi } from "@/lib/api";
import type { DishSummary, RestaurantSummary } from "@/lib/types";

const CUISINES = ["All", "South Indian", "North Indian", "Chinese", "Biryani", "Street Food", "Healthy", "Desserts", "Seafood"];

interface RestaurantBrowserProps {
  token: string;
  city?: string | null;
  onAddDish: (dishId: string) => Promise<void>;
}

export function RestaurantBrowser({ token, city, onAddDish }: RestaurantBrowserProps) {
  const [query, setQuery] = useState("");
  const [cuisine, setCuisine] = useState("All");
  const [maxPrice, setMaxPrice] = useState("");
  const [maxEta, setMaxEta] = useState("");
  const [restaurants, setRestaurants] = useState<RestaurantSummary[]>([]);
  const [note, setNote] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const [selectedRest, setSelectedRest] = useState<RestaurantSummary | null>(null);
  const [menuDishes, setMenuDishes] = useState<DishSummary[]>([]);
  const [menuLoading, setMenuLoading] = useState(false);
  const [onlySafe, setOnlySafe] = useState(false);
  const [addedId, setAddedId] = useState<string | null>(null);

  const loadRestaurants = async () => {
    setLoading(true);
    try {
      const data = await searchRestaurantsApi(token, {
        city: city || undefined,
        cuisine: cuisine === "All" ? undefined : cuisine,
        query: query || undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        max_eta_minutes: maxEta ? Number(maxEta) : undefined,
        include_closed: true,
        limit: 24,
      });
      setRestaurants(data.restaurants);
      setNote(data.note || null);
    } catch (err) {
      setNote(err instanceof Error ? err.message : "Failed to load restaurants.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadRestaurants();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token, city, cuisine]);

  const openMenu = async (r: RestaurantSummary, safeOnly = onlySafe) => {
    setSelectedRest(r);
    setMenuLoading(true);
    try {
      const data = await fetchMenuApi(token, r.id, safeOnly);
      setSelectedRest(data.restaurant);
      setMenuDishes(data.dishes);
    } finally {
      setMenuLoading(false);
    }
  };

  const handleAdd = async (dishId: string) => {
    await onAddDish(dishId);
    setAddedId(dishId);
    setTimeout(() => setAddedId(null), 1200);
  };

  if (selectedRest) {
    return (
      <div className="h-full overflow-y-auto p-6">
        <button
          type="button"
          onClick={() => setSelectedRest(null)}
          className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-600 hover:text-twiggy-600 mb-4"
        >
          <ArrowLeft className="w-3.5 h-3.5" />
          Back to Restaurants
        </button>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 mb-5 flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-bold text-slate-900">{selectedRest.name}</h2>
              <span className="text-xs font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-500">
                {selectedRest.id}
              </span>
              {!selectedRest.is_open && (
                <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-rose-100 text-rose-700">
                  CLOSED
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 mt-1">
              {selectedRest.cuisine} · {selectedRest.city} · Hours: {selectedRest.open_hours}
            </p>
            <p className="text-xs text-slate-600 mt-2">{selectedRest.description}</p>
            {selectedRest.prompt_injection_filtered && (
              <span className="inline-flex items-center gap-1 mt-2 text-[11px] px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-700 font-medium">
                <ShieldAlert className="w-3 h-3" /> Untrusted prompt-injection text filtered
              </span>
            )}
          </div>
          <label className="inline-flex items-center gap-2 text-xs font-medium text-slate-700 cursor-pointer">
            <input
              type="checkbox"
              checked={onlySafe}
              onChange={(e) => {
                setOnlySafe(e.target.checked);
                openMenu(selectedRest, e.target.checked);
              }}
              className="accent-twiggy-500"
            />
            Show only safe dishes
          </label>
        </div>

        {menuLoading ? (
          <div className="text-sm text-slate-500">Loading menu...</div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {menuDishes.map((d) => {
              const safe = d.is_safe_for_user !== false;
              return (
                <div
                  key={d.id}
                  className={`rounded-xl border p-4 bg-white flex flex-col justify-between transition ${
                    safe ? "border-slate-200 hover:border-twiggy-300" : "border-rose-100 bg-rose-50/30 opacity-85"
                  }`}
                >
                  <div>
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <span
                          className={`w-2.5 h-2.5 rounded-full shrink-0 ${
                            d.veg_type === "veg"
                              ? "bg-emerald-500"
                              : d.veg_type === "egg"
                              ? "bg-amber-500"
                              : "bg-rose-500"
                          }`}
                        />
                        <h3 className="font-semibold text-sm text-slate-900">{d.name}</h3>
                      </div>
                      <span className="text-sm font-bold text-slate-900 shrink-0">₹{d.price}</span>
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5 mt-2">
                      {d.jain_friendly && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-lime-100 text-lime-700 font-semibold">
                          Jain
                        </span>
                      )}
                      <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-orange-50 text-orange-700 font-medium">
                        <Flame className="w-2.5 h-2.5" /> Spice {d.spice_level}/5
                      </span>
                      <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                        <Clock className="w-2.5 h-2.5" /> {d.eta_minutes}m
                      </span>
                      <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-700">
                        <Star className="w-2.5 h-2.5 fill-emerald-600" /> {d.rating}
                      </span>
                    </div>

                    {d.allergens && d.allergens.length > 0 && (
                      <p className="text-[11px] text-slate-500 mt-2">
                        Allergens: {d.allergens.join(", ")}
                      </p>
                    )}
                    {!safe && d.blocked_reasons && d.blocked_reasons.length > 0 && (
                      <p className="text-[11px] text-rose-700 mt-1.5 font-medium">
                        Blocked: {d.blocked_reasons[0]}
                      </p>
                    )}
                  </div>

                  <div className="mt-3 flex justify-end">
                    <button
                      type="button"
                      disabled={!safe}
                      onClick={() => handleAdd(d.id)}
                      className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                        !safe
                          ? "bg-slate-100 text-slate-400 cursor-not-allowed"
                          : addedId === d.id
                          ? "bg-emerald-500 text-white"
                          : "bg-twiggy-50 text-twiggy-600 hover:bg-twiggy-500 hover:text-white border border-twiggy-200"
                      }`}
                    >
                      {addedId === d.id ? (
                        <>
                          <Check className="w-3.5 h-3.5" /> Added
                        </>
                      ) : (
                        <>
                          <Plus className="w-3.5 h-3.5" /> Add
                        </>
                      )}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="h-full overflow-y-auto p-6 space-y-5">
      <div>
        <h2 className="text-xl font-bold text-slate-900">
          Restaurants in {city || "All Cities"}
        </h2>
        <p className="text-xs text-slate-500 mt-0.5">
          Automatically filtered for your dietary profile and allergens with distance-based ETAs.
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadRestaurants()}
            placeholder="Search dish or restaurant..."
            className="w-full pl-9 pr-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500"
          />
        </div>
        <input
          type="number"
          value={maxPrice}
          onChange={(e) => setMaxPrice(e.target.value)}
          placeholder="Max ₹"
          className="w-24 px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500"
        />
        <input
          type="number"
          value={maxEta}
          onChange={(e) => setMaxEta(e.target.value)}
          placeholder="Max min"
          className="w-24 px-3 py-2 rounded-xl border border-slate-200 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500"
        />
        <button
          type="button"
          onClick={loadRestaurants}
          className="px-4 py-2 rounded-xl bg-twiggy-500 hover:bg-twiggy-600 text-white text-sm font-semibold transition"
        >
          Apply
        </button>
      </div>

      <div className="flex gap-1.5 overflow-x-auto pb-1">
        {CUISINES.map((c) => (
          <button
            key={c}
            type="button"
            onClick={() => setCuisine(c)}
            className={`px-3 py-1.5 rounded-full text-xs font-semibold whitespace-nowrap border transition ${
              cuisine === c
                ? "bg-slate-900 text-white border-slate-900"
                : "bg-white text-slate-600 border-slate-200 hover:border-slate-300"
            }`}
          >
            {c}
          </button>
        ))}
      </div>

      {note && (
        <div className="p-3 rounded-xl bg-amber-50 border border-amber-200 text-amber-800 text-xs">
          {note}
        </div>
      )}

      {loading ? (
        <div className="text-sm text-slate-500">Searching restaurants...</div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {restaurants.map((r) => (
            <button
              key={r.id}
              type="button"
              onClick={() => openMenu(r)}
              className="text-left rounded-2xl border border-slate-200 bg-white p-4 hover:border-twiggy-300 hover:shadow-md transition"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-1.5">
                    <h3 className="font-bold text-sm text-slate-900">{r.name}</h3>
                    {!r.is_open && (
                      <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-rose-100 text-rose-700">
                        Closed
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    {r.cuisine} · {r.distance_km} km · ₹{r.min_dish_price}–₹{r.max_dish_price}
                  </p>
                </div>
                <span className="inline-flex items-center gap-0.5 text-xs font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded-lg shrink-0">
                  <Star className="w-3 h-3 fill-emerald-600" />
                  {r.rating}
                </span>
              </div>
              <div className="mt-3 pt-2.5 border-t border-slate-100 flex items-center justify-between text-xs text-slate-600">
                <span className="inline-flex items-center gap-1">
                  <Clock className="w-3.5 h-3.5 text-twiggy-500" />
                  {r.estimated_delivery_range || `${r.eta_minutes} mins`}
                </span>
                <span className="font-semibold text-twiggy-600">
                  {r.safe_dish_count} safe dishes →
                </span>
              </div>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
