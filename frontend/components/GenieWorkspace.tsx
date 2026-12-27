"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { useChat } from "ai/react";
import {
  Sparkles,
  Send,
  UtensilsCrossed,
  MessageSquare,
  Package,
  Plus,
  Trash2,
  ShieldCheck,
  ShoppingBag,
  Settings2,
  AlertCircle,
  CheckCircle2,
  X,
} from "lucide-react";
import {
  addToCartApi,
  advanceOrderApi,
  cancelOrderApi,
  clearCartApi,
  deleteConversationApi,
  fetchCart,
  fetchConversationsApi,
  fetchOrdersApi,
  fetchProfile,
  placeOrderApi,
  previewOrderApi,
  saveConversationApi,
  updateCartItemApi,
} from "@/lib/api";
import type {
  CartState,
  ConversationSummary,
  OrderPreview,
  OrderRecord,
  UserProfile,
} from "@/lib/types";
import { CartPanel } from "./CartPanel";
import { OrderConfirmModal } from "./OrderConfirmModal";
import { OrderTracker } from "./OrderTracker";
import { ProfileModal } from "./ProfileModal";
import { RestaurantBrowser } from "./RestaurantBrowser";
import { ToolTraceCard } from "./ToolTraceCard";

const TOKEN_STORAGE_KEY = "twiggy_genie_token";

const STARTER_PROMPTS = [
  "Order something spicy under ₹300 that arrives in 30 minutes",
  "Get me a light Jain lunch",
  "Something nice",
  "Show top-rated restaurants near me",
];

type ActiveTab = "chat" | "restaurants" | "orders";

export function GenieWorkspace() {
  const [token, setToken] = useState<string | null>(null);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [profileOpen, setProfileOpen] = useState(false);
  const [activeTab, setActiveTab] = useState<ActiveTab>("chat");
  const [cart, setCart] = useState<CartState | null>(null);
  const [cartLoading, setCartLoading] = useState(false);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [orders, setOrders] = useState<OrderRecord[]>([]);
  const [confirmPreview, setConfirmPreview] = useState<OrderPreview | null>(null);
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeConvId, setActiveConvId] = useState<string>(() => `conv_${Date.now()}`);
  const [toast, setToast] = useState<{ type: "ok" | "error"; text: string } | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const showToast = useCallback((type: "ok" | "error", text: string) => {
    setToast({ type, text });
    setTimeout(() => setToast(null), 4000);
  }, []);

  const refreshCart = useCallback(async (tok?: string | null) => {
    const activeToken = tok ?? token;
    if (!activeToken) return;
    try {
      const c = await fetchCart(activeToken);
      setCart(c);
    } catch {
      // Ignore silent refresh failures
    }
  }, [token]);

  const refreshOrders = useCallback(async (tok?: string | null) => {
    const activeToken = tok ?? token;
    if (!activeToken) return;
    try {
      const res = await fetchOrdersApi(activeToken);
      setOrders(res.orders);
    } catch {
      // Ignore silent refresh failures
    }
  }, [token]);

  const refreshConversations = useCallback(async (tok?: string | null) => {
    const activeToken = tok ?? token;
    if (!activeToken) return;
    try {
      const res = await fetchConversationsApi(activeToken);
      setConversations(res.conversations);
    } catch {
      // Ignore silent refresh failures
    }
  }, [token]);

  const {
    messages,
    input,
    handleInputChange,
    handleSubmit,
    setMessages,
    append,
    isLoading,
    error: chatError,
  } = useChat({
    api: "/api/chat",
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    onToolCall: async ({ toolCall }) => {
      // Refresh live cart whenever the agent mutates cart or order state
      if (
        toolCall.toolName === "add_to_cart" ||
        toolCall.toolName === "place_order" ||
        toolCall.toolName === "view_cart"
      ) {
        setTimeout(() => {
          refreshCart();
          if (toolCall.toolName === "place_order") refreshOrders();
        }, 400);
      }
    },
    onFinish: async () => {
      await refreshCart();
      await refreshOrders();
    },
  });

  // Restore saved token on mount
  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem(TOKEN_STORAGE_KEY) : null;
    if (!saved) {
      setProfileOpen(true);
      return;
    }
    fetchProfile(saved)
      .then((prof) => {
        setToken(saved);
        setUser(prof);
        refreshCart(saved);
        refreshOrders(saved);
        refreshConversations(saved);
      })
      .catch(() => {
        localStorage.removeItem(TOKEN_STORAGE_KEY);
        setProfileOpen(true);
      });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Auto-scroll chat
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, isLoading]);

  // Persist conversation when assistant finishes replying
  useEffect(() => {
    if (!token || isLoading || messages.length === 0) return;
    const firstUser = messages.find((m) => m.role === "user");
    const title = firstUser?.content ? String(firstUser.content).slice(0, 48) : "Order Chat";
    saveConversationApi(token, activeConvId, title, messages)
      .then(() => refreshConversations(token))
      .catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages.length, isLoading]);

  const handleAuthenticated = (newToken: string, profile: UserProfile) => {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken);
    setToken(newToken);
    setUser(profile);
    setMessages([]);
    setActiveConvId(`conv_${Date.now()}`);
    refreshCart(newToken);
    refreshOrders(newToken);
    refreshConversations(newToken);
    showToast("ok", `Session active for ${profile.city || "your profile"} (${profile.diet})`);
  };

  const handleQuickAddDish = async (dishId: string) => {
    if (!token) return;
    setCartLoading(true);
    try {
      const updated = await addToCartApi(token, dishId, 1);
      setCart(updated);
      showToast("ok", "Added dish to cart.");
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Could not add dish.");
    } finally {
      setCartLoading(false);
    }
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    if (!token) return;
    setCartLoading(true);
    try {
      const updated = await updateCartItemApi(token, dishId, qty);
      setCart(updated);
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Could not update cart.");
    } finally {
      setCartLoading(false);
    }
  };

  const handleClearCart = async () => {
    if (!token) return;
    setCartLoading(true);
    try {
      const updated = await clearCartApi(token);
      setCart(updated);
      showToast("ok", "Cart cleared.");
    } finally {
      setCartLoading(false);
    }
  };

  const handlePreviewOrder = async () => {
    if (!token) return;
    setCartLoading(true);
    try {
      const preview = await previewOrderApi(token);
      setConfirmPreview(preview);
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Preview failed.");
    } finally {
      setCartLoading(false);
    }
  };

  const handleConfirmPlaceOrder = async (opts: {
    confirmationId: string;
    highValueConfirmed: boolean;
    confirmOverBudget: boolean;
    deliveryAddress: string;
  }) => {
    if (!token) return;
    const order = await placeOrderApi(token, {
      confirmation_id: opts.confirmationId,
      high_value_confirmed: opts.highValueConfirmed,
      confirm_over_budget: opts.confirmOverBudget,
      delivery_address: opts.deliveryAddress,
    });
    setConfirmPreview(null);
    await refreshCart();
    await refreshOrders();
    setActiveTab("orders");
    showToast("ok", `Order ${order.order_id} placed successfully!`);
  };

  const handleAdvanceOrder = async (orderId: string) => {
    if (!token) return;
    try {
      await advanceOrderApi(token, orderId);
      await refreshOrders();
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Could not advance order.");
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    if (!token) return;
    try {
      await cancelOrderApi(token, orderId);
      await refreshOrders();
      showToast("ok", `Order ${orderId} cancelled.`);
    } catch (err) {
      showToast("error", err instanceof Error ? err.message : "Could not cancel order.");
    }
  };

  const startNewChat = () => {
    setActiveConvId(`conv_${Date.now()}`);
    setMessages([]);
    setActiveTab("chat");
  };

  const loadConversation = (c: ConversationSummary) => {
    setActiveConvId(c.conversation_id);
    setMessages((c.messages || []) as typeof messages);
    setActiveTab("chat");
  };

  const handleDeleteConversation = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!token) return;
    await deleteConversationApi(token, id);
    await refreshConversations();
    if (id === activeConvId) startNewChat();
  };

  return (
    <div className="h-screen flex flex-col lg:flex-row bg-white overflow-hidden">
      {/* Toast Notification */}
      {toast && (
        <div
          className={`fixed top-4 right-4 z-[60] flex items-center gap-2 px-4 py-2.5 rounded-xl shadow-lg border text-xs font-semibold transition ${
            toast.type === "ok"
              ? "bg-emerald-600 text-white border-emerald-700"
              : "bg-rose-600 text-white border-rose-700"
          }`}
        >
          {toast.type === "ok" ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0" />
          )}
          <span>{toast.text}</span>
          <button type="button" onClick={() => setToast(null)} className="ml-1 opacity-80 hover:opacity-100">
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Left Sidebar */}
      <aside className="lg:w-64 shrink-0 border-b lg:border-b-0 lg:border-r border-slate-200 bg-slate-50/70 flex flex-col">
        {/* Brand */}
        <div className="px-4 py-4 flex items-center justify-between border-b border-slate-200 bg-white">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-twiggy-500 to-orange-600 text-white flex items-center justify-center shadow-sm">
              <Sparkles className="w-5 h-5" />
            </div>
            <div>
              <h1 className="font-bold text-base text-slate-900 leading-none">
                Twiggy <span className="text-twiggy-500">Genie</span>
              </h1>
              <p className="text-[10px] font-medium text-slate-400 mt-0.5">
                MCP-Powered AI Ordering
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={() => setMobileCartOpen(true)}
            className="lg:hidden relative p-2 rounded-xl bg-twiggy-50 text-twiggy-600"
            aria-label="Open cart"
          >
            <ShoppingBag className="w-4 h-4" />
            {(cart?.item_count || 0) > 0 && (
              <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-twiggy-600 text-white text-[10px] font-bold flex items-center justify-center">
                {cart?.item_count}
              </span>
            )}
          </button>
        </div>

        {/* Navigation */}
        <nav className="p-2.5 flex lg:flex-col gap-1 border-b border-slate-200">
          {[
            { id: "chat", label: "Genie Chat", icon: MessageSquare },
            { id: "restaurants", label: "Restaurants", icon: UtensilsCrossed },
            { id: "orders", label: `Orders${orders.length ? ` (${orders.length})` : ""}`, icon: Package },
          ].map(({ id, label, icon: Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id as ActiveTab)}
              className={`flex items-center gap-2 px-3 py-2 rounded-xl text-xs font-semibold transition flex-1 lg:flex-none justify-center lg:justify-start ${
                activeTab === id
                  ? "bg-twiggy-500 text-white shadow-sm"
                  : "text-slate-600 hover:bg-white hover:text-slate-900"
              }`}
            >
              <Icon className="w-4 h-4" />
              {label}
            </button>
          ))}
        </nav>

        {/* Active User Profile Card */}
        {user && (
          <div className="hidden lg:block p-3 border-b border-slate-200">
            <div className="rounded-xl bg-white border border-slate-200 p-3 space-y-2">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1 text-[11px] font-bold text-emerald-700">
                  <ShieldCheck className="w-3.5 h-3.5" />
                  {user.diet.toUpperCase()}
                </span>
                <button
                  type="button"
                  onClick={() => setProfileOpen(true)}
                  className="text-[11px] text-twiggy-600 hover:underline inline-flex items-center gap-1 font-semibold"
                >
                  <Settings2 className="w-3 h-3" /> Edit
                </button>
              </div>
              <div className="text-xs text-slate-600">
                <span className="font-semibold text-slate-900">{user.city || "Any City"}</span>
                {user.budget ? ` · ₹${user.budget} max` : ""}
              </div>
              {user.allergens.length > 0 && (
                <div className="flex flex-wrap gap-1">
                  {user.allergens.map((a) => (
                    <span
                      key={a}
                      className="text-[10px] px-1.5 py-0.5 rounded-full bg-rose-50 text-rose-700 border border-rose-200 font-medium"
                    >
                      No {a.replace("_", " ")}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Conversation History (desktop) */}
        <div className="hidden lg:flex flex-col flex-1 overflow-hidden p-3">
          <div className="flex items-center justify-between mb-2 px-1">
            <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
              History
            </span>
            <button
              type="button"
              onClick={startNewChat}
              className="inline-flex items-center gap-1 text-[11px] font-semibold text-twiggy-600 hover:text-twiggy-700"
            >
              <Plus className="w-3.5 h-3.5" /> New Chat
            </button>
          </div>
          <div className="flex-1 overflow-y-auto space-y-1">
            {conversations.length === 0 ? (
              <p className="text-[11px] text-slate-400 px-1">No saved chats yet.</p>
            ) : (
              conversations.map((c) => (
                <div
                  key={c.conversation_id}
                  onClick={() => loadConversation(c)}
                  className={`group flex items-center justify-between gap-1 px-2.5 py-2 rounded-lg text-xs cursor-pointer transition ${
                    c.conversation_id === activeConvId
                      ? "bg-orange-50 text-twiggy-700 font-semibold"
                      : "text-slate-600 hover:bg-white"
                  }`}
                >
                  <span className="truncate">{c.title}</span>
                  <button
                    type="button"
                    onClick={(e) => handleDeleteConversation(c.conversation_id, e)}
                    className="opacity-0 group-hover:opacity-100 text-slate-400 hover:text-rose-500 p-0.5"
                  >
                    <Trash2 className="w-3 h-3" />
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </aside>

      {/* Center Stage */}
      <main className="flex-1 flex flex-col min-w-0 bg-white overflow-hidden">
        {activeTab === "chat" && (
          <>
            {/* Chat Header */}
            <header className="px-6 py-3.5 border-b border-slate-200 flex items-center justify-between bg-white">
              <div>
                <h2 className="font-bold text-sm text-slate-900">Twiggy Genie Assistant</h2>
                <p className="text-[11px] text-slate-500">
                  Real Groq streaming · 8 live MCP tools · Guardrails enforced server-side
                </p>
              </div>
              <button
                type="button"
                onClick={() => setProfileOpen(true)}
                className="lg:hidden px-2.5 py-1.5 rounded-lg border border-slate-200 text-xs font-semibold text-slate-700"
              >
                {user?.diet || "Profile"}
              </button>
            </header>

            {/* Messages */}
            <div className="flex-1 overflow-y-auto px-4 sm:px-6 py-5 space-y-4">
              {messages.length === 0 && (
                <div className="max-w-xl mx-auto pt-8 text-center space-y-5">
                  <div className="w-14 h-14 mx-auto rounded-2xl bg-gradient-to-br from-twiggy-500 to-orange-600 text-white flex items-center justify-center shadow-lg shadow-orange-200">
                    <Sparkles className="w-7 h-7" />
                  </div>
                  <div>
                    <h3 className="text-2xl font-bold text-slate-900">
                      What are you craving today?
                    </h3>
                    <p className="text-sm text-slate-500 mt-1.5">
                      Tell me your mood, budget, spice level, or delivery deadline. I automatically
                      respect your diet and allergen guardrails.
                    </p>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 text-left">
                    {STARTER_PROMPTS.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        disabled={!token}
                        onClick={() => append({ role: "user", content: prompt })}
                        className="p-3.5 rounded-xl border border-slate-200 bg-slate-50 hover:bg-twiggy-50 hover:border-twiggy-300 text-xs font-medium text-slate-700 transition"
                      >
                        &ldquo;{prompt}&rdquo;
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}
                >
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm leading-relaxed ${
                      m.role === "user"
                        ? "bg-twiggy-500 text-white rounded-br-sm shadow-sm"
                        : "bg-slate-50 border border-slate-200 text-slate-800 rounded-bl-sm w-full max-w-2xl"
                    }`}
                  >
                    {m.role === "assistant" &&
                      m.toolInvocations &&
                      m.toolInvocations.length > 0 && (
                        <div className="mb-2">
                          {m.toolInvocations.map((inv) => (
                            <ToolTraceCard
                              key={inv.toolCallId}
                              invocation={inv as unknown as Parameters<typeof ToolTraceCard>[0]["invocation"]}
                              onQuickAddDish={handleQuickAddDish}
                              onOpenConfirmPreview={(p) => setConfirmPreview(p)}
                            />
                          ))}
                        </div>
                      )}
                    {m.content && (
                      <div className="whitespace-pre-wrap">{m.content}</div>
                    )}
                  </div>
                </div>
              ))}

              {isLoading && (
                <div className="flex justify-start">
                  <div className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-slate-50 border border-slate-200 text-xs text-slate-500">
                    <Sparkles className="w-3.5 h-3.5 text-twiggy-500 animate-pulse" />
                    Genie is thinking & checking MCP tools...
                  </div>
                </div>
              )}

              {chatError && (
                <div className="max-w-2xl rounded-xl border border-rose-200 bg-rose-50 p-3.5 text-xs text-rose-700 flex items-start gap-2">
                  <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
                  <div>
                    <strong>Chat Error:</strong> {chatError.message}
                  </div>
                </div>
              )}
              <div ref={messagesEndRef} />
            </div>

            {/* Composer */}
            <form
              onSubmit={handleSubmit}
              className="px-4 sm:px-6 py-4 border-t border-slate-200 bg-white"
            >
              <div className="max-w-3xl mx-auto flex items-center gap-2 rounded-2xl border border-slate-200 bg-slate-50 px-3 py-2 focus-within:ring-2 focus-within:ring-twiggy-500 focus-within:border-twiggy-500 transition">
                <input
                  value={input}
                  onChange={handleInputChange}
                  disabled={!token || isLoading}
                  placeholder="Order something spicy under ₹300, or try 'make it two'..."
                  className="flex-1 bg-transparent text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none px-1"
                />
                <button
                  type="submit"
                  disabled={!token || isLoading || !input.trim()}
                  className="p-2.5 rounded-xl bg-twiggy-500 hover:bg-twiggy-600 disabled:opacity-40 text-white transition shrink-0"
                  aria-label="Send message"
                >
                  <Send className="w-4 h-4" />
                </button>
              </div>
              <p className="text-center text-[10px] text-slate-400 mt-2">
                Genie always previews your order and waits for explicit confirmation before charging or placing it.
              </p>
            </form>
          </>
        )}

        {activeTab === "restaurants" && token && (
          <RestaurantBrowser
            token={token}
            city={user?.city}
            onAddDish={handleQuickAddDish}
          />
        )}

        {activeTab === "orders" && (
          <OrderTracker
            orders={orders}
            onAdvance={handleAdvanceOrder}
            onCancel={handleCancelOrder}
            onRefresh={() => refreshOrders()}
          />
        )}
      </main>

      {/* Right Live Cart Panel (Desktop) */}
      <div className="hidden lg:block w-80 shrink-0 h-full">
        <CartPanel
          cart={cart}
          loading={cartLoading}
          onUpdateQuantity={handleUpdateQty}
          onClearCart={handleClearCart}
          onPreviewOrder={handlePreviewOrder}
        />
      </div>

      {/* Mobile Cart Drawer */}
      {mobileCartOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex justify-end bg-slate-900/50">
          <div className="w-80 max-w-[90vw] h-full bg-white shadow-xl relative">
            <button
              type="button"
              onClick={() => setMobileCartOpen(false)}
              className="absolute top-3 right-3 z-10 p-1.5 rounded-lg bg-slate-100 text-slate-600"
            >
              <X className="w-4 h-4" />
            </button>
            <CartPanel
              cart={cart}
              loading={cartLoading}
              onUpdateQuantity={handleUpdateQty}
              onClearCart={handleClearCart}
              onPreviewOrder={() => {
                setMobileCartOpen(false);
                handlePreviewOrder();
              }}
            />
          </div>
        </div>
      )}

      {/* Modals */}
      <ProfileModal
        open={profileOpen}
        onClose={() => setProfileOpen(false)}
        onAuthenticated={handleAuthenticated}
        canClose={Boolean(token)}
      />
      <OrderConfirmModal
        preview={confirmPreview}
        onClose={() => setConfirmPreview(null)}
        onConfirm={handleConfirmPlaceOrder}
      />
    </div>
  );
}
