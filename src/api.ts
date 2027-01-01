export type Candle = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

export type Market = {
  symbol: string;
  name: string;
  market: string;
  asset_class: string;
  provider: string | null;
  data_status: "available" | "provider_required";
  timestamp: string | null;
  price: number | null;
  change_percent: number | null;
  volume: number | null;
};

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
  candles: Candle[];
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

export const getMarkets = () => request<Market[]>("/api/markets");

export const getAnalysis = (symbol: string, interval: string) =>
  request<AnalysisResponse>(
    `/api/analysis?symbol=${encodeURIComponent(symbol)}&interval=${encodeURIComponent(interval)}`,
  );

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
