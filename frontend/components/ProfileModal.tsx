"use client";

import React, { useState } from "react";
import { ShieldCheck, X, User, Sparkles, AlertCircle } from "lucide-react";
import { createEvalToken, login, signup } from "@/lib/api";
import type { DietType, UserProfile } from "@/lib/types";

const ALLERGENS = ["peanut", "tree_nut", "dairy", "gluten", "soy", "egg", "shellfish"];
const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune", "Ludhiana"];
const DIETS: { value: DietType; label: string; color: string }[] = [
  { value: "veg", label: "Vegetarian", color: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  { value: "jain", label: "Jain", color: "bg-lime-50 text-lime-700 border-lime-200" },
  { value: "eggetarian", label: "Eggetarian", color: "bg-amber-50 text-amber-700 border-amber-200" },
  { value: "nonveg", label: "Non-Veg", color: "bg-rose-50 text-rose-700 border-rose-200" },
];

interface ProfileModalProps {
  open: boolean;
  onClose: () => void;
  onAuthenticated: (token: string, user: UserProfile) => void;
  canClose: boolean;
}

export function ProfileModal({ open, onClose, onAuthenticated, canClose }: ProfileModalProps) {
  const [tab, setTab] = useState<"quick" | "login" | "signup">("quick");
  const [diet, setDiet] = useState<DietType>("veg");
  const [allergens, setAllergens] = useState<string[]>(["peanut"]);
  const [city, setCity] = useState("Bengaluru");
  const [budget, setBudget] = useState("500");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!open) return null;

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const budgetNum = budget.trim() ? Number(budget) : undefined;
      if (tab === "quick") {
        const res = await createEvalToken({
          diet,
          allergens,
          city,
          budget: budgetNum && budgetNum > 0 ? budgetNum : undefined,
          name: name.trim() || undefined,
        });
        onAuthenticated(res.token, res.profile);
      } else if (tab === "login") {
        const res = await login({ email, password });
        onAuthenticated(res.token, res.user);
      } else {
        const res = await signup({
          email,
          password,
          name: name.trim() || email.split("@")[0],
          diet,
          allergens,
          city,
          budget: budgetNum && budgetNum > 0 ? budgetNum : undefined,
        });
        onAuthenticated(res.token, res.user);
      }
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 backdrop-blur-sm p-4">
      <div className="w-full max-w-lg rounded-2xl bg-white shadow-2xl border border-slate-200 overflow-hidden">
        <div className="flex items-center justify-between px-6 py-4 bg-gradient-to-r from-twiggy-500 to-orange-600 text-white">
          <div className="flex items-center gap-2.5">
            <Sparkles className="w-5 h-5" />
            <div>
              <h2 className="font-semibold text-base leading-tight">Twiggy Genie Profile</h2>
              <p className="text-xs text-orange-100">Every session is isolated with its own Bearer token</p>
            </div>
          </div>
          {canClose && (
            <button
              onClick={onClose}
              className="p-1.5 rounded-lg hover:bg-white/20 transition"
              aria-label="Close"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        <div className="flex border-b border-slate-200 bg-slate-50">
          {[
            { id: "quick", label: "Quick Demo Profile", icon: ShieldCheck },
            { id: "login", label: "Sign In", icon: User },
            { id: "signup", label: "Create Account", icon: Sparkles },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => {
                setTab(id as "quick" | "login" | "signup");
                setError(null);
              }}
              className={`flex-1 flex items-center justify-center gap-1.5 py-3 text-xs font-semibold transition border-b-2 ${
                tab === id
                  ? "border-twiggy-500 text-twiggy-600 bg-white"
                  : "border-transparent text-slate-500 hover:text-slate-700"
              }`}
            >
              <Icon className="w-3.5 h-3.5" />
              {label}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="p-6 space-y-4">
          {error && (
            <div className="flex items-start gap-2 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">
              <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {(tab === "login" || tab === "signup") && (
            <div className="grid grid-cols-1 gap-3">
              {tab === "signup" && (
                <div>
                  <label className="block text-xs font-medium text-slate-600 mb-1">Full Name</label>
                  <input
                    required
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Priya Sharma"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500"
                  />
                </div>
              )}
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Email</label>
                <input
                  required
                  type="email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Password</label>
                <input
                  required
                  type="password"
                  minLength={6}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="At least 6 characters"
                  className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500"
                />
              </div>
            </div>
          )}

          {tab !== "login" && (
            <>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-2">Dietary Preference</label>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                  {DIETS.map((d) => (
                    <button
                      key={d.value}
                      type="button"
                      onClick={() => setDiet(d.value)}
                      className={`px-2.5 py-2 rounded-xl border text-xs font-semibold transition ${
                        diet === d.value
                          ? "border-twiggy-500 bg-twiggy-50 text-twiggy-700 ring-1 ring-twiggy-500"
                          : "border-slate-200 text-slate-600 hover:border-slate-300"
                      }`}
                    >
                      {d.label}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-2">
                  Allergens to Block (enforced server-side)
                </label>
                <div className="flex flex-wrap gap-1.5">
                  {ALLERGENS.map((a) => {
                    const active = allergens.includes(a);
                    return (
                      <button
                        key={a}
                        type="button"
                        onClick={() => toggleAllergen(a)}
                        className={`px-3 py-1.5 rounded-full text-xs font-medium border transition ${
                          active
                            ? "bg-rose-500 text-white border-rose-500 shadow-sm"
                            : "bg-slate-50 text-slate-600 border-slate-200 hover:border-slate-300"
                        }`}
                      >
                        {a.replace("_", " ")}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">City</label>
                  <select
                    value={city}
                    onChange={(e) => setCity(e.target.value)}
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-twiggy-500"
                  >
                    {CITIES.map((c) => (
                      <option key={c} value={c}>
                        {c}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Budget Limit (₹)
                  </label>
                  <input
                    type="number"
                    min={0}
                    value={budget}
                    onChange={(e) => setBudget(e.target.value)}
                    placeholder="e.g. 500"
                    className="w-full rounded-xl border border-slate-200 px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-twiggy-500"
                  />
                </div>
              </div>
            </>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full py-2.5 rounded-xl bg-twiggy-500 hover:bg-twiggy-600 disabled:opacity-60 text-white font-semibold text-sm shadow-sm transition"
          >
            {loading
              ? "Connecting..."
              : tab === "quick"
              ? "Start Isolated Genie Session"
              : tab === "login"
              ? "Sign In"
              : "Create Account & Start"}
          </button>
        </form>
      </div>
    </div>
  );
}
