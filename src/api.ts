export type Candle = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number | null;
};

export type Market = {
  symbol: string;
  name: string;
  market: string;
  asset_class: string;
  provider_id: string;
  provider: string;
  quote_currency: string | null;
  instrument_type: string;
  intervals: string[];
  data_status: "CONNECTED" | "DISCONNECTED" | "DELAYED" | "ERROR";
  source: string;
  timestamp: string | null;
  price: number | null;
  change_percent: number | null;
  volume: number | null;
  quality_issues: string[];
};

export type ProviderDiagnostic = {
  provider_id: string;
  provider: string;
  categories: string[];
  status: "CONNECTED" | "DISCONNECTED" | "DELAYED" | "ERROR";
  checked_at: string;
  details: string;
};

export type StorageDiagnostic = { component: string; status: string; details: string };

export type Analysis = {
  price: number;
  sma20: number | null;
  sma50: number | null;
  rsi14: number | null;
  atr14: number | null;
  macd: number | null;
  macd_signal: number | null;
  direction: "BUY" | "SELL" | "WAIT";
  confirmations: string[];
  score: number;
  score_method: string;
};

export type AnalysisResponse = {
  symbol: string;
  interval: string;
  provider: string;
  provider_id: string;
  source: string;
  candles: Candle[];
  quality: {
    status: "CONNECTED" | "DELAYED";
    latest_timestamp: string;
    age_seconds: number;
    missing_bars: number | null;
    missing_volumes: number;
    issues: string[];
  };
  analysis: Analysis;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail ?? `Erreur API (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const getMarkets = (search = "", category = "") => {
  const params = new URLSearchParams();
  if (search) params.set("search", search);
  if (category && category !== "all") params.set("category", category);
  const query = params.toString();
  return request<Market[]>(`/api/markets${query ? `?${query}` : ""}`);
};

export const getProviderDiagnostics = () =>
  request<ProviderDiagnostic[]>("/api/providers/diagnostics");

export const getStorageDiagnostic = () =>
  request<StorageDiagnostic>("/api/storage/diagnostics");

export const getAnalysis = (symbol: string, interval: string, providerId: string, category: string) => {
  const params = new URLSearchParams({ symbol, interval, provider: providerId, category });
  return request<AnalysisResponse>(`/api/analysis?${params.toString()}`);
};

export const calculateRisk = (input: Record<string, number | string | null>) =>
  request<RiskResult>("/api/risk/calculate", { method: "POST", body: JSON.stringify(input) });

export type RiskResult = {
  quantity: number;
  exposure: number;
  risk_budget: number;
  theoretical_loss: number;
  theoretical_profit: number;
  stop_distance: number;
  target_distance: number;
  risk_reward: number;
  fees_estimate: number;
  warnings: string[];
};

export type BacktestResult = {
  trades: Array<{ entry: number; exit: number; return_percent: number }>;
  trade_count: number;
  win_rate: number;
  net_return_percent: number;
  profit_factor: number | null;
  max_drawdown_percent: number;
  expectancy_percent: number;
  note: string;
};

export const runBacktest = (
  candles: Candle[],
  fast: number,
  slow: number,
): Promise<BacktestResult> =>
  request<BacktestResult>("/api/backtest/sma-cross", {
    method: "POST",
    body: JSON.stringify({ candles, fast, slow, fee_percent: 0.1, slippage_percent: 0.05 }),
  });

export type JournalTradeRecord = {
  id: string;
  symbol: string;
  provider_id: string;
  side: "LONG" | "SHORT";
  entry_price: number;
  exit_price: number;
  stop_price: number | null;
  target_price: number | null;
  quantity: number;
  fees: number;
  reason: string | null;
  notes: string | null;
  opened_at: string | null;
  closed_at: string;
};

export type PriceAlertRecord = {
  id: string;
  symbol: string;
  provider_id: string;
  condition: "above" | "below";
  target_price: number;
  active: boolean;
  triggered_at: string | null;
  created_at: string;
};

export type WatchlistRecord = {
  id: string;
  symbol: string;
  provider_id: string;
  name: string | null;
  asset_class: string | null;
  added_at: string;
};

const persistenceHeaders = { "X-User-ID": "local-user" };

export const listJournal = () =>
  request<JournalTradeRecord[]>("/api/journal", { headers: persistenceHeaders });
export const createJournal = (trade: Record<string, unknown>) =>
  request<JournalTradeRecord>("/api/journal", { method: "POST", headers: persistenceHeaders, body: JSON.stringify(trade) });
export const updateJournal = (id: string, patch: Record<string, unknown>) =>
  request<JournalTradeRecord>(`/api/journal/${encodeURIComponent(id)}`, { method: "PATCH", headers: persistenceHeaders, body: JSON.stringify(patch) });
export const deleteJournal = (id: string) =>
  request<void>(`/api/journal/${encodeURIComponent(id)}`, { method: "DELETE", headers: persistenceHeaders });

export const listAlerts = () =>
  request<PriceAlertRecord[]>("/api/alerts", { headers: persistenceHeaders });
export const createAlert = (alert: Record<string, unknown>) =>
  request<PriceAlertRecord>("/api/alerts", { method: "POST", headers: persistenceHeaders, body: JSON.stringify(alert) });
export const updateAlert = (id: string, patch: Record<string, unknown>) =>
  request<PriceAlertRecord>(`/api/alerts/${encodeURIComponent(id)}`, { method: "PATCH", headers: persistenceHeaders, body: JSON.stringify(patch) });
export const deleteAlert = (id: string) =>
  request<void>(`/api/alerts/${encodeURIComponent(id)}`, { method: "DELETE", headers: persistenceHeaders });

export const listWatchlist = (category = "") => {
  const query = category ? `?category=${encodeURIComponent(category)}` : "";
  return request<WatchlistRecord[]>(`/api/watchlist${query}`, { headers: persistenceHeaders });
};
export const createWatchlist = (item: Record<string, unknown>) =>
  request<WatchlistRecord>("/api/watchlist", { method: "POST", headers: persistenceHeaders, body: JSON.stringify(item) });
export const deleteWatchlist = (id: string) =>
  request<void>(`/api/watchlist/${encodeURIComponent(id)}`, { method: "DELETE", headers: persistenceHeaders });
