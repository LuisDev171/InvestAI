const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1").replace(/\/$/, "");

export type User = { id: number; email: string; display_name: string; role: string; is_active: boolean };
export type TokenPair = { access_token: string; user: User };
export type Portfolio = { id: number; name: string; description: string | null; is_active: boolean; created_at: string; updated_at: string };
export type Asset = { id: number; ticker: string; name: string; asset_class: string; market: string; currency: string; is_active: boolean };
export type AssetList = { items: Asset[]; total: number; limit: number; offset: number };
export type Transaction = { id: number; portfolio_id: number; asset_id: number; side: "BUY" | "SELL"; quantity: string; unit_price: string; currency: string; idempotency_key: string; executed_at: string; created_at: string };
export type Position = { asset_id: number; ticker: string; asset_name: string; quantity: string; currency: string; net_cash_flow: string };
export type WatchlistItem = { id: number; asset_id: number; ticker: string; asset_name: string; asset_class: string; currency: string; created_at: string };

let accessToken: string | null = null;
let refreshInFlight: Promise<void> | null = null;

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) { super(message); this.name = "ApiError"; }
}

function csrfCookie(): string | null {
  const prefix = "investai_csrf=";
  const item = document.cookie.split("; ").find(value => value.startsWith(prefix));
  if (!item) return null;
  try { return decodeURIComponent(item.slice(prefix.length)); }
  catch { return null; }
}

function saveSession(pair: TokenPair) {
  accessToken = pair.access_token;
}

function clearSession() {
  accessToken = null;
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let message = `Falha na requisição (HTTP ${response.status}).`;
    try {
      const body = await response.json() as { detail?: unknown };
      if (typeof body.detail === "string") message = body.detail;
    } catch { /* Keep the safe generic message. */ }
    throw new ApiError(message, response.status);
  }
  if (response.status === 204) return undefined as T;
  return await response.json() as T;
}

async function refreshSession(): Promise<void> {
  if (refreshInFlight) return refreshInFlight;
  const csrf = csrfCookie();
  if (!csrf) throw new ApiError("Sua sessão expirou. Entre novamente.", 401);
  refreshInFlight = (async () => {
    try {
      const response = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST", credentials: "include",
        headers: { "X-CSRF-Token": csrf },
      });
      const pair = await parseResponse<TokenPair>(response);
      saveSession(pair);
    } catch (error) {
      clearSession();
      throw error;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

export async function restoreSession(): Promise<User> {
  await refreshSession();
  return request<User>("/auth/me");
}

async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) headers.set("Content-Type", "application/json");
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (response.status === 401 && retry && csrfCookie()) {
    try { await refreshSession(); return request<T>(path, init, false); }
    catch { clearSession(); throw new ApiError("Sua sessão expirou. Entre novamente.", 401); }
  }
  return parseResponse<T>(response);
}

export async function login(email: string, password: string): Promise<User> {
  const pair = await parseResponse<TokenPair>(await fetch(`${API_BASE}/auth/login`, {
    method: "POST", credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  }));
  saveSession(pair);
  return pair.user;
}

export async function register(email: string, displayName: string, password: string): Promise<void> {
  await parseResponse<{ message: string }>(await fetch(`${API_BASE}/auth/register`, {
    method: "POST", credentials: "include",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, display_name: displayName, password }),
  }));
}

export async function requestPasswordReset(email: string): Promise<void> {
  await parseResponse<{ message: string }>(await fetch(`${API_BASE}/auth/password/forgot`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  }));
}

export async function confirmEmail(token: string): Promise<void> {
  await parseResponse<{ message: string }>(await fetch(`${API_BASE}/auth/email/verification/confirm`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  }));
}

export async function resetPassword(token: string, newPassword: string): Promise<void> {
  await parseResponse<{ message: string }>(await fetch(`${API_BASE}/auth/password/reset`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token, new_password: newPassword }),
  }));
}

export async function logout(): Promise<void> {
  try { await request<void>("/auth/logout", { method: "POST", credentials: "include" }, false); }
  finally { clearSession(); }
}

export const api = {
  portfolios: () => request<Portfolio[]>("/portfolios"),
  createPortfolio: (name: string, description: string) => request<Portfolio>("/portfolios", {
    method: "POST", body: JSON.stringify({ name, description: description || null }),
  }),
  deactivatePortfolio: (id: number) => request<Portfolio>(`/portfolios/${id}/deactivate`, { method: "POST" }),
  transactions: (id: number) => request<Transaction[]>(`/portfolios/${id}/transactions`),
  positions: (id: number) => request<Position[]>(`/portfolios/${id}/positions`),
  createTransaction: (id: number, payload: {
    asset_id: number; side: "BUY" | "SELL"; quantity: string; unit_price: string;
    currency: string; idempotency_key: string; executed_at: string;
  }) => request<Transaction>(`/portfolios/${id}/transactions`, { method: "POST", body: JSON.stringify(payload) }),
  assets: () => request<AssetList>("/assets?limit=100&offset=0"),
  watchlist: () => request<WatchlistItem[]>("/watchlist"),
  addWatchlist: (assetId: number) => request<WatchlistItem>("/watchlist", {
    method: "POST", body: JSON.stringify({ asset_id: assetId }),
  }),
  removeWatchlist: (assetId: number) => request<void>(`/watchlist/${assetId}`, { method: "DELETE" }),
};
