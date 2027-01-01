import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Activity, AlertTriangle, ArrowDownRight, ArrowUpRight, Bell, CandlestickChart,
  Check, ChevronDown, CircleHelp, Clock3, Gauge, LayoutDashboard, LineChart,
  ListFilter, LoaderCircle, Menu, Plus, RefreshCw, Search, Settings2, Shield,
  Star, X,
} from "lucide-react";
import Chart from "./Chart";
import {
  AnalysisResponse, BacktestResult, calculateRisk, createAlert, createJournal, createWatchlist,
  getAnalysis, getMarkets, getProviderDiagnostics, getStorageDiagnostic, listAlerts, listJournal,
  listWatchlist, Market, ProviderDiagnostic, RiskResult, runBacktest, StorageDiagnostic,
  deleteAlert, deleteJournal, deleteWatchlist, updateAlert,
} from "./api";

type Page = "Dashboard" | "Markets" | "Trading Charts" | "Market Scanner" | "Technical Analysis" |
  "Trading Signals" | "Risk Management" | "Backtesting" | "Trading Journal" | "Alerts" | "Portfolio" | "Settings";
type JournalTrade = {
  id: string; symbol: string; side: "LONG" | "SHORT"; entry: number; exit: number; stop: number | null;
  target: number | null; quantity: number; fees: number; reason: string; date: string;
};
type PriceAlert = { id: string; symbol: string; target: number; condition: "above" | "below"; triggered: boolean };
const pages: { name: Page; icon: typeof LayoutDashboard }[] = [
  { name: "Dashboard", icon: LayoutDashboard }, { name: "Markets", icon: LineChart },
  { name: "Trading Charts", icon: CandlestickChart }, { name: "Market Scanner", icon: ListFilter },
  { name: "Technical Analysis", icon: Activity }, { name: "Trading Signals", icon: Gauge },
  { name: "Risk Management", icon: Shield }, { name: "Backtesting", icon: Clock3 },
  { name: "Trading Journal", icon: Check }, { name: "Alerts", icon: Bell },
  { name: "Portfolio", icon: ArrowUpRight }, { name: "Settings", icon: Settings2 },
];
const intervals = ["15m", "1h", "4h", "1d", "1w", "1M"];
const symbols = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "BNBUSDT", "XRPUSDT", "DOGEUSDT", "ADAUSDT", "AVAXUSDT", "LINKUSDT", "DOTUSDT", "LTCUSDT", "BCHUSDT", "TRXUSDT"];
const categories = [
  ["all", "Tous"], ["crypto", "Crypto"], ["forex", "Forex"], ["stocks", "Stocks"],
  ["commodities", "Commodities"], ["indices", "Indices"], ["bonds", "Bonds"],
];
const money = (value: number | null | undefined, digits = 2) =>
  value === null || value === undefined || !Number.isFinite(value)
    ? "—"
    : new Intl.NumberFormat("fr-FR", { maximumFractionDigits: digits }).format(value);
const stored = <T,>(key: string, fallback: T): T => {
  try { const raw = localStorage.getItem(key); return raw ? JSON.parse(raw) as T : fallback; }
  catch { return fallback; }
};

export default function App() {
  const [page, setPage] = useState<Page>("Dashboard");
  const [mobileMenu, setMobileMenu] = useState(false);
  const [symbol, setSymbol] = useState("BTCUSDT");
  const [providerId, setProviderId] = useState("binance_spot");
  const [assetClass, setAssetClass] = useState("crypto");
  const [interval, setInterval] = useState("1d");
  const [markets, setMarkets] = useState<Market[]>([]);
  const [providerDiagnostics, setProviderDiagnostics] = useState<ProviderDiagnostic[]>([]);
  const [storageDiagnostic, setStorageDiagnostic] = useState<StorageDiagnostic | null>(null);
  const [analysis, setAnalysis] = useState<AnalysisResponse | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState("");
  const [search, setSearch] = useState("");
  const [submittedSearch, setSubmittedSearch] = useState("");
  const [marketFilter, setMarketFilter] = useState("all");
  const [favorites, setFavorites] = useState<string[]>(() => stored("northstar:favorites", ["BTCUSDT", "ETHUSDT"]));
  const [journal, setJournal] = useState<JournalTrade[]>(() => stored("northstar:journal", []));
  const [alerts, setAlerts] = useState<PriceAlert[]>(() => stored("northstar:alerts", []));
  const [risk, setRisk] = useState<RiskResult | null>(null);
  const [backtest, setBacktest] = useState<BacktestResult | null>(null);
  const [formError, setFormError] = useState("");
  const marketsRef = useRef(markets);

  const refresh = useCallback(async () => {
    setBusy(true);
    setError("");
    const [analysisResult, diagnosticResult, storageResult] = await Promise.allSettled([
      getAnalysis(symbol, interval, providerId, assetClass),
      getProviderDiagnostics(),
      getStorageDiagnostic(),
    ]);
    if (diagnosticResult.status === "fulfilled") setProviderDiagnostics(diagnosticResult.value);
    if (storageResult.status === "fulfilled") setStorageDiagnostic(storageResult.value);
    if (analysisResult.status === "fulfilled") {
      const analysisData = analysisResult.value;
      setAnalysis(analysisData);
      setLastUpdated(new Date().toISOString());
      const quoteBySymbol = new Map(marketsRef.current.filter((market) => market.price !== null).map((market) => [market.symbol, market.price!]));
      setAlerts((current) => current.map((alert) => {
        const quote = quoteBySymbol.get(alert.symbol) ?? (alert.symbol === symbol ? analysisData.analysis.price : undefined);
        if (alert.triggered || quote === undefined) return alert;
        const crossed = alert.condition === "above" ? quote >= alert.target : quote <= alert.target;
        if (!crossed) return alert;
        if (storageDiagnostic?.status === "CONNECTED") {
          void updateAlert(alert.id, { active: false, triggered_at: new Date().toISOString() }).catch(() => undefined);
        }
        return { ...alert, triggered: true };
      }));
      setError("");
    } else {
      setError(analysisResult.reason instanceof Error ? analysisResult.reason.message : "Impossible de charger l'analyse.");
    }
    if (diagnosticResult.status === "rejected" && analysisResult.status === "fulfilled") {
      setError("Diagnostic fournisseur indisponible.");
    }
    setBusy(false);
  }, [symbol, interval, providerId, assetClass, storageDiagnostic?.status]);

  useEffect(() => { void refresh(); }, [refresh]);
  useEffect(() => { marketsRef.current = markets; }, [markets]);
  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      void getMarkets(submittedSearch.trim(), marketFilter).then((result) => {
        if (active) setMarkets(result);
      }).catch((reason: unknown) => {
        if (active) setError(reason instanceof Error ? reason.message : "Catalogue de marchés indisponible.");
      });
    }, 300);
    return () => { active = false; window.clearTimeout(timer); };
  }, [submittedSearch, marketFilter]);
  useEffect(() => { localStorage.setItem("northstar:favorites", JSON.stringify(favorites)); }, [favorites]);
  useEffect(() => { localStorage.setItem("northstar:journal", JSON.stringify(journal)); }, [journal]);
  useEffect(() => { localStorage.setItem("northstar:alerts", JSON.stringify(alerts)); }, [alerts]);

  useEffect(() => {
    if (storageDiagnostic?.status !== "CONNECTED") return;
    let active = true;
    void Promise.all([listJournal(), listAlerts(), listWatchlist()])
      .then(async ([serverJournal, serverAlerts, serverWatchlist]) => {
        if (!active) return;
        if (serverJournal.length) {
          setJournal(serverJournal.map((trade) => ({
            id: trade.id,
            symbol: trade.symbol,
            side: trade.side,
            entry: trade.entry_price,
            exit: trade.exit_price,
            stop: trade.stop_price,
            target: trade.target_price,
            quantity: trade.quantity,
            fees: trade.fees,
            reason: trade.reason ?? "",
            date: trade.closed_at,
          })));
        }
        if (serverAlerts.length) {
          setAlerts(serverAlerts.map((alert) => ({
            id: alert.id,
            symbol: alert.symbol,
            target: alert.target_price,
            condition: alert.condition,
            triggered: Boolean(alert.triggered_at),
          })));
        }
        if (serverWatchlist.length) {
          setFavorites(serverWatchlist.map((item) => `${item.provider_id}:${item.symbol}`));
        }
        if (!serverJournal.length) {
          await Promise.all(journal.map((trade) => createJournal({
            symbol: trade.symbol,
            provider_id: "manual",
            side: trade.side,
            entry_price: trade.entry,
            exit_price: trade.exit,
            stop_price: trade.stop,
            target_price: trade.target,
            quantity: trade.quantity,
            fees: trade.fees,
            reason: trade.reason,
            opened_at: null,
            closed_at: trade.date,
          }).catch(() => null)));
        }
        if (!serverAlerts.length) {
          await Promise.all(alerts.map((alert) => createAlert({
            symbol: alert.symbol,
            provider_id: "manual",
            condition: alert.condition,
            target_price: alert.target,
            active: !alert.triggered,
          }).then((record) => ({ record, localId: alert.id })).catch(() => null)));
        }
        if (!serverWatchlist.length) {
          await Promise.all(favorites.map((key) => {
            const [providerId, ...symbolParts] = key.includes(":") ? key.split(":") : ["manual", key];
            const symbol = symbolParts.join(":") || key;
            const market = marketsRef.current.find((item) => item.symbol === symbol);
            return createWatchlist({
              symbol,
              provider_id: providerId,
              name: market?.name ?? null,
              asset_class: market?.asset_class ?? null,
            }).catch(() => null);
          }));
        }
        setError((current) => current.includes("PostgreSQL") ? "" : current);
      })
      .catch(() => {
        // Local storage remains the source of truth when PostgreSQL is unavailable.
      });
    return () => { active = false; };
  }, [storageDiagnostic?.status]);

  const activeMarket = markets.find((market) => market.symbol === symbol && market.provider_id === providerId);
  const availableSymbols = [...new Set([...symbols, ...markets.filter((market) => market.provider_id === providerId).map((market) => market.symbol)])];
  const activeProvider = providerDiagnostics.find((item) => item.provider_id === providerId);
  const activeStatus = activeProvider?.status ?? "DISCONNECTED";
  const displayedMarkets = useMemo(() => markets
    .filter((market) => (marketFilter === "all" || market.asset_class === marketFilter) &&
      `${market.symbol} ${market.name}`.toLowerCase().includes(submittedSearch.toLowerCase()))
    .sort((a, b) => (b.change_percent ?? -Infinity) - (a.change_percent ?? -Infinity)), [markets, marketFilter, submittedSearch]);
  const supportedMarkets = markets.filter((market) =>
    market.price !== null && (market.data_status === "CONNECTED" || market.data_status === "DELAYED"));
  const netJournal = journal.reduce((sum, trade) => sum +
    (trade.side === "LONG" ? trade.exit - trade.entry : trade.entry - trade.exit) * trade.quantity - trade.fees, 0);

  function isFavorite(market: Market) {
    return favorites.includes(market.symbol) || favorites.includes(`${market.provider_id}:${market.symbol}`);
  }
  function toggleFavorite(market: Market) {
    const key = `${market.provider_id}:${market.symbol}`;
    const isFavoriteItem = favorites.includes(key) || favorites.includes(market.symbol);
    setFavorites((items) => isFavoriteItem
      ? items.filter((item) => item !== key && item !== market.symbol)
      : [...items.filter((item) => item !== market.symbol), key]);
    if (isFavoriteItem) {
      if (storageDiagnostic?.status === "CONNECTED") {
        void listWatchlist().then((items) => {
          const row = items.find((item) => item.provider_id === market.provider_id && item.symbol === market.symbol);
          if (row) void deleteWatchlist(row.id);
        }).catch(() => undefined);
      }
    } else if (storageDiagnostic?.status === "CONNECTED") {
      void createWatchlist({
        symbol: market.symbol,
        provider_id: market.provider_id,
        name: market.name,
        asset_class: market.asset_class,
      }).catch(() => undefined);
    }
  }
  function selectInstrument(market: Market) {
    setSymbol(market.symbol);
    setProviderId(market.provider_id);
    setAssetClass(market.asset_class);
  }
  function submitSearch() {
    setSubmittedSearch(search.trim());
  }
  function selectSymbol(value: string) {
    const market = markets.find((item) => item.symbol === value);
    if (market) selectInstrument(market);
    else {
      setSymbol(value);
      setProviderId("binance_spot");
      setAssetClass("crypto");
    }
  }
  function saveRisk(form: FormData) {
    setFormError(""); setRisk(null);
    void calculateRisk({
      capital: Number(form.get("capital")), risk_percent: Number(form.get("risk")),
      entry: Number(form.get("entry")), stop: Number(form.get("stop")), target: Number(form.get("target")),
      side: String(form.get("side")), contract_multiplier: Number(form.get("multiplier")),
      quote_to_account: Number(form.get("conversion")), fee_percent: Number(form.get("fees")),
      leverage: form.get("leverage") === "" ? null : Number(form.get("leverage")),
    }).then(setRisk).catch((reason: unknown) => setFormError(reason instanceof Error ? reason.message : "Calcul du risque impossible."));
  }
  function saveJournal(form: FormData) {
    const entry = Number(form.get("entry")), exit = Number(form.get("exit")), quantity = Number(form.get("quantity")), fees = Number(form.get("fees"));
    if (![entry, exit, quantity, fees].every(Number.isFinite) || entry <= 0 || exit <= 0 || quantity <= 0 || fees < 0) {
      setFormError("Vérifiez les prix, quantité et frais.");
      return;
    }
    const stopInput = String(form.get("stop") ?? "");
    const targetInput = String(form.get("target") ?? "");
    const stop = stopInput ? Number(stopInput) : null;
    const target = targetInput ? Number(targetInput) : null;
    if ([stop, target].some((value) => value !== null && (!Number.isFinite(value) || value <= 0))) {
      setFormError("Le stop-loss et le take-profit doivent être des prix positifs.");
      return;
    }
    setFormError("");
    const trade = {
      id: crypto.randomUUID(), symbol: String(form.get("symbol")), side: String(form.get("side")) as "LONG" | "SHORT",
      entry, exit, stop, target, quantity, fees, reason: String(form.get("reason") || ""), date: new Date().toISOString(),
    };
    setJournal((items) => [trade, ...items]);
    if (storageDiagnostic?.status === "CONNECTED") {
      void createJournal({
        symbol: trade.symbol,
        provider_id: "manual",
        side: trade.side,
        entry_price: trade.entry,
        exit_price: trade.exit,
        stop_price: trade.stop,
        target_price: trade.target,
        quantity: trade.quantity,
        fees: trade.fees,
        reason: trade.reason,
        opened_at: null,
        closed_at: trade.date,
      }).then((record) => setJournal((items) => items.map((item) => item.id === trade.id ? {
        ...item,
        id: record.id,
      } : item))).catch(() => undefined);
    }
    (document.getElementById("journal-form") as HTMLFormElement | null)?.reset();
  }
  function addAlert(form: FormData) {
    const target = Number(form.get("target"));
    if (!Number.isFinite(target) || target <= 0) { setFormError("Le prix d'alerte doit être positif."); return; }
    setFormError("");
    const alert = { id: crypto.randomUUID(), symbol: String(form.get("symbol")), target, condition: String(form.get("condition")) as "above" | "below", triggered: false };
    setAlerts((items) => [alert, ...items]);
    if (storageDiagnostic?.status === "CONNECTED") {
      void createAlert({
        symbol: alert.symbol,
        provider_id: "manual",
        condition: alert.condition,
        target_price: alert.target,
        active: true,
      }).then((record) => setAlerts((items) => items.map((item) => item.id === alert.id ? { ...item, id: record.id } : item))).catch(() => undefined);
    }
    (document.getElementById("alert-form") as HTMLFormElement | null)?.reset();
  }

  return (
    <div className="app-shell">
      <aside className={`sidebar ${mobileMenu ? "sidebar-open" : ""}`}>
        <div className="brand"><div className="brand-mark">N</div><div><b>NORTHSTAR</b><small>MARKET TERMINAL</small></div></div>
        <div className="nav-label">WORKSPACE</div>
        <nav>{pages.map(({ name, icon: Icon }) =>
          <button key={name} className={`nav-item ${page === name ? "active" : ""}`} onClick={() => { setPage(name); setMobileMenu(false); }}>
            <Icon size={16} /><span>{name}</span>{name === "Alerts" && alerts.some((alert) => alert.triggered) && <i className="nav-dot" />}
          </button>)}</nav>
        <div className="sidebar-bottom">
          <div className="provider-card"><span className={`status-pip ${activeStatus.toLowerCase()}`} /> FOURNISSEURS{providerDiagnostics.length ? providerDiagnostics.map((item) => <div className="provider-health-row" key={item.provider_id}><b>{item.provider}</b><span className={`status-text ${item.status.toLowerCase()}`}>{item.status}</span></div>) : <small>Diagnostic en attente</small>}</div>
          <div className="sidebar-foot">Analysis only. No live trading.</div>
        </div>
      </aside>
      <main className="main">
        <header className="topbar">
          <button className="icon-btn menu-button" aria-label="Menu" onClick={() => setMobileMenu(!mobileMenu)}><Menu size={19} /></button>
          <div className="breadcrumb">MARKETS <span>/</span> <b>{page.toUpperCase()}</b></div>
          <div className="top-actions">
            <span className="market-clock"><span className={`status-pip ${activeStatus.toLowerCase()}`} /> {activeStatus} · {activeProvider?.provider ?? providerId}</span>
            <button className="icon-btn" title="Actualiser les données" onClick={() => void refresh()} disabled={busy}>{busy ? <LoaderCircle className="spin" size={17} /> : <RefreshCw size={17} />}</button>
            <div className="avatar">NS</div>
          </div>
        </header>
        <section className="content">
          {error && <div className="error-banner"><AlertTriangle size={17} /><span>{error}. Vérifiez le fournisseur sélectionné et réessayez.</span><button onClick={() => void refresh()}>Réessayer</button></div>}
          {renderPage()}
        </section>
        <footer className="footer"><span>Northstar · Terminal d'analyse</span><span>{lastUpdated ? `Données actualisées ${new Date(lastUpdated).toLocaleTimeString("fr-FR")}` : "En attente de données"}</span><span>{analysis?.provider ?? "Aucune source sélectionnée"} · PostgreSQL {storageDiagnostic?.status ?? "—"}</span></footer>
      </main>
    </div>
  );

  function pageTitle(eyebrow: string, title: string, desc: string) {
    return <div className="page-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{desc}</p></div><div className="updated"><span className={`status-pip ${activeStatus.toLowerCase()}`} /> {busy ? "Synchronisation…" : activeStatus} <ChevronDown size={14} /></div></div>;
  }
  function renderPage() {
    switch (page) {
      case "Dashboard": return dashboard();
      case "Markets": return marketsPage();
      case "Trading Charts": return chartPage();
      case "Technical Analysis": return technicalPage();
      case "Trading Signals": return signalsPage();
      case "Risk Management": return riskPage();
      case "Market Scanner": return scannerPage();
      case "Backtesting": return backtestPage();
      case "Trading Journal": return journalPage();
      case "Alerts": return alertsPage();
      case "Portfolio": return portfolioPage();
      case "Settings": return settingsPage();
    }
  }
  function dashboard() {
    const favoriteRows = markets.filter(isFavorite);
    return <>
      {pageTitle("MARKET OVERVIEW", "Dashboard", "Vue d'ensemble des marchés et de votre activité.")}
      <div className="stat-grid">
        <Stat label="COTATIONS DISPONIBLES" value={String(supportedMarkets.length || "—")} detail={supportedMarkets.length ? "Cours avec un statut exploitable" : "Aucune cotation connectée"} icon={<Activity size={17} />} />
        <Stat label="ACTIFS SUIVIS" value={String(favorites.length)} detail="Votre watchlist" icon={<Star size={17} />} />
        <Stat label="ALERTES ACTIVES" value={String(alerts.filter((alert) => !alert.triggered).length)} detail={`${alerts.filter((alert) => alert.triggered).length} déclenchée(s)`} icon={<Bell size={17} />} />
        <Stat label="RÉSULTAT JOURNAL" value={`${netJournal >= 0 ? "+" : ""}${money(netJournal)}`} detail={`${journal.length} trade(s) saisi(s)`} icon={<LineChart size={17} />} positive={netJournal >= 0} />
      </div>
      <div className="dashboard-grid">
        <section className="panel chart-panel">
          <div className="panel-head"><div><div className="eyebrow">PRICE ACTION · {analysis?.provider ?? "FOURNISSEUR"}</div><h2>{symbol}</h2></div><div className="chart-controls"><select aria-label="Instrument" value={symbol} onChange={(event) => selectSymbol(event.target.value)}>{availableSymbols.map((item) => <option key={item}>{item}</option>)}</select><select aria-label="Unité de temps" value={interval} onChange={(event) => setInterval(event.target.value)}>{intervals.map((item) => <option key={item} value={item}>{item}</option>)}</select></div></div>
          <div className="price-row"><strong>{money(analysis?.analysis.price)}</strong><span className={(activeMarket?.change_percent ?? 0) >= 0 ? "positive" : "negative"}>{activeMarket?.change_percent == null ? "variation 24h —" : `${activeMarket.change_percent >= 0 ? "+" : ""}${money(activeMarket.change_percent)}% 24h`}</span><span className="price-meta">SMA 20 {money(analysis?.analysis.sma20)}</span></div>
          {analysis?.candles?.length ? <Chart candles={analysis.candles} sma20={analysis.analysis.sma20} /> : <EmptyState text={busy ? "Chargement des chandeliers…" : "Aucune donnée de marché disponible."} />}
          <div className="chart-legend"><span><i className="legend-candle" /> {analysis?.provider ?? "Bougies"}</span><span><i className="legend-sma" /> SMA 20</span><span>Volume</span><span>{analysis?.quality ? `Données · ${analysis.quality.status} · ${new Date(analysis.quality.latest_timestamp).toLocaleString("fr-FR")}` : "Horodatage fournisseur indisponible"}</span></div>
        </section>
        <section className="panel signal-panel">
          <div className="panel-head"><div><div className="eyebrow">TECHNICAL SETUP</div><h2>Signal analysis</h2></div><button className="small-link" onClick={() => setPage("Trading Signals")}>Détails <ArrowUpRight size={14} /></button></div>
          <div className={`signal-badge ${analysis?.analysis.direction.toLowerCase() ?? "wait"}`}>{analysis?.analysis.direction ?? "WAIT"} <span>·</span> {analysis?.analysis.score ?? 0}/3</div>
          <p className="muted small">{analysis?.analysis.score_method ?? "En attente de données suffisantes."}</p>
          <div className="signal-facts"><Fact label="RSI (14)" value={money(analysis?.analysis.rsi14, 1)} /><Fact label="ATR (14)" value={money(analysis?.analysis.atr14)} /><Fact label="MACD" value={money(analysis?.analysis.macd, 4)} /></div>
          <div className="disclaimer-inline"><CircleHelp size={15} /> Signal heuristique éducatif, non validé comme probabilité et sans exécution d'ordre.</div>
        </section>
      </div>
      <div className="lower-grid">
        <section className="panel"><div className="panel-head"><div><div className="eyebrow">WATCHLIST</div><h2>Favoris</h2></div><button className="small-link" onClick={() => setPage("Markets")}>Tous les marchés <ArrowUpRight size={14} /></button></div><MarketTable rows={favoriteRows} onSelect={(market) => { selectInstrument(market); setPage("Trading Charts"); }} onFavorite={toggleFavorite} favorites={favorites} compact /></section>
        <section className="panel"><div className="panel-head"><div><div className="eyebrow">ACTIVITY</div><h2>Alertes récentes</h2></div><button className="small-link" onClick={() => setPage("Alerts")}>Voir tout <ArrowUpRight size={14} /></button></div>{alerts.length ? alerts.slice(0, 4).map((alert) => <div className="alert-row" key={alert.id}><span className={alert.triggered ? "alert-icon triggered" : "alert-icon"}><Bell size={14} /></span><span><b>{alert.symbol}</b><small>Prix {alert.condition === "above" ? "≥" : "≤"} {money(alert.target)}</small></span><i className={alert.triggered ? "status-triggered" : ""}>{alert.triggered ? "Déclenchée" : "Surveillance"}</i></div>) : <EmptyState text="Aucune alerte. Créez-en une pour suivre un niveau de prix." />}</section>
      </div>
    </>;
  }
  function marketsPage() {
    return <>
      {pageTitle("INSTRUMENT UNIVERSE", "Markets", "Catalogue des fournisseurs; les cours sont affichés lorsqu'ils sont disponibles.")}
      <section className="panel"><div className="toolbar"><div className="searchbox"><Search size={16} /><input placeholder="Recherche globale dans les catalogues fournisseurs…" value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") submitSearch(); }} /><button className="small-link" onClick={submitSearch}>Rechercher</button></div><div className="filter-row">{categories.map(([category, label]) => <button key={category} className={`filter-pill ${marketFilter === category ? "selected" : ""}`} onClick={() => setMarketFilter(category)}>{label}</button>)}</div></div><MarketTable rows={displayedMarkets} onSelect={(market) => { selectInstrument(market); setPage("Trading Charts"); }} onFavorite={toggleFavorite} favorites={favorites} /></section>
      <p className="section-note"><CircleHelp size={14} /> Seuls les instruments retournés par les catalogues des fournisseurs sont listés. Les catégories non connectées restent vides et les fournisseurs défaillants sont signalés dans Diagnostics.</p>
    </>;
  }
  function chartPage() {
    return <>{pageTitle("CHARTING", "Trading Charts", "Chandeliers, volumes et moyenne mobile sur données réelles disponibles.")}
      <section className="panel chart-panel full-chart"><div className="panel-head"><div><div className="eyebrow">{analysis?.provider ?? providerId} · {activeStatus}</div><h2>{symbol}</h2></div><div className="chart-controls"><select value={symbol} onChange={(event) => selectSymbol(event.target.value)}>{availableSymbols.map((item) => <option key={item}>{item}</option>)}</select><select value={interval} onChange={(event) => setInterval(event.target.value)}>{intervals.map((item) => <option key={item}>{item}</option>)}</select></div></div><div className="price-row"><strong>{money(analysis?.analysis.price)}</strong><span className="price-meta">RSI {money(analysis?.analysis.rsi14, 1)} · ATR {money(analysis?.analysis.atr14)}</span></div>{analysis?.candles?.length ? <Chart candles={analysis.candles} sma20={analysis.analysis.sma20} /> : <EmptyState text={busy ? "Chargement…" : "Aucune donnée fournisseur disponible."} />}{analysis?.quality.issues.map((issue) => <p className="warning-line" key={issue}><AlertTriangle size={14} />{issue}</p>)}</section></>;
  }
  function technicalPage() {
    const result = analysis?.analysis;
    return <>{pageTitle("INDICATORS", "Technical Analysis", "Indicateurs calculés sur la série du marché sélectionné; valeurs nulles si l'historique est insuffisant.")}
      <div className="toolbar panel"><label className="field-inline">Instrument<select value={symbol} onChange={(event) => selectSymbol(event.target.value)}>{availableSymbols.map((item) => <option key={item}>{item}</option>)}</select></label><label className="field-inline">Timeframe<select value={interval} onChange={(event) => setInterval(event.target.value)}>{intervals.map((item) => <option key={item}>{item}</option>)}</select></label></div>
      <div className="indicator-grid">{[
        ["RSI · 14", money(result?.rsi14, 2), "Momentum · Wilder RSI"], ["ATR · 14", money(result?.atr14), "Volatilité · Wilder smoothing"],
        ["SMA · 20", money(result?.sma20), "Tendance · moyenne simple"], ["SMA · 50", money(result?.sma50), "Tendance · moyenne simple"],
        ["MACD · 12/26", money(result?.macd, 5), "MACD line · EMA"], ["MACD signal · 9", money(result?.macd_signal, 5), "Signal EMA du MACD"],
      ].map(([label, value, detail]) => <div className="panel indicator-card" key={label}><div className="eyebrow">{label}</div><strong>{value}</strong><span>{detail}</span></div>)}</div>
      <div className="panel"><div className="panel-head"><div><div className="eyebrow">METHODOLOGY</div><h2>Conditions observées</h2></div><span className="data-chip">Source: {analysis?.provider ?? "—"} · {interval} · {analysis?.quality.status ?? "—"}</span></div>{result?.confirmations.length ? result.confirmations.map((text) => <div key={text} className="condition-row"><Check size={15} />{text}</div>) : <EmptyState text="Historique insuffisant pour les conditions SMA 20/50." />}</div>
    </>;
  }
  function signalsPage() {
    const result = analysis?.analysis;
    return <>{pageTitle("RULE-BASED ANALYSIS", "Trading Signals", "BUY / SELL / WAIT fondé sur critères transparents, pas sur une probabilité démontrée.")}
      <div className="signal-detail-layout"><section className="panel"><div className="eyebrow">DERNIÈRE ÉVALUATION · {symbol} · {interval}</div><div className={`signal-badge large ${result?.direction.toLowerCase() ?? "wait"}`}>{result?.direction ?? "WAIT"}</div><div className="signal-meta"><Fact label="Prix de référence" value={money(result?.price)} /><Fact label="Niveau d'invalidation" value={money(result?.atr14 && result.price ? result.price - result.atr14 * 1.5 : null)} /><Fact label="Stop / ATR × 1,5 (LONG indicatif)" value={money(result?.atr14 && result.price ? result.price - result.atr14 * 1.5 : null)} /><Fact label="Take-profit · R/R 2:1 (LONG indicatif)" value={money(result?.atr14 && result.price ? result.price + result.atr14 * 3 : null)} /></div><p className="disclaimer-inline"><AlertTriangle size={15} /> Ces niveaux sont purement indicatifs pour un scénario LONG. Pas d'ordre exécuté; frais, glissement et spécificités du marché non inclus.</p></section><section className="panel"><div className="eyebrow">SIGNAL RATIONALE</div><h2>Confluences</h2>{result?.confirmations.map((text) => <div className="condition-row" key={text}><Check size={15} />{text}</div>)}<div className="method-box">{result?.score_method ?? "Données en cours de chargement."}<br /><br />Pas d'analyse multi-timeframe à ce stade. Un score de critères concordants n'est ni une probabilité statistique, ni une recommandation.</div></section></div></>;
  }
  function riskPage() {
    return <>{pageTitle("POSITION SIZING", "Risk Management", "Sizing générique paramétré; renseignez le multiplicateur de contrat et la conversion de devise selon l'instrument.")}
      <div className="risk-layout"><form className="panel form-panel" onSubmit={(event) => { event.preventDefault(); saveRisk(new FormData(event.currentTarget)); }}><div className="panel-head"><div><div className="eyebrow">CALCULATOR</div><h2>Paramètres de position</h2></div></div><div className="form-grid">
        <Field label="Capital du compte" name="capital" value="10000" min="0.01" step="any" />
        <Field label="Risque (%)" name="risk" value="1" min="0.01" max="100" step="any" />
        <Field label="Prix d'entrée" name="entry" value={analysis?.analysis.price?.toFixed(4) ?? ""} min="0.00000001" step="any" />
        <Field label="Stop-loss" name="stop" value={analysis?.analysis.price && analysis.analysis.atr14 ? (analysis.analysis.price - 1.5 * analysis.analysis.atr14).toFixed(4) : ""} min="0.00000001" step="any" />
        <Field label="Take-profit" name="target" value={analysis?.analysis.price && analysis.analysis.atr14 ? (analysis.analysis.price + 3 * analysis.analysis.atr14).toFixed(4) : ""} min="0.00000001" step="any" />
        <label className="field-inline">Sens<select name="side"><option value="LONG">LONG</option><option value="SHORT">SHORT</option></select></label>
        <Field label="Multiplicateur contrat" name="multiplier" value="1" min="0.000001" step="any" />
        <Field label="Conversion devise → compte" name="conversion" value="1" min="0.000001" step="any" />
        <Field label="Frais estimés par côté (%)" name="fees" value="0.1" min="0" max="10" step="any" />
        <Field label="Levier (optionnel)" name="leverage" value="" min="1" max="200" step="any" required={false} />
      </div><button className="primary-btn" type="submit">Calculer la position <ArrowUpRight size={16} /></button>{formError && <p className="form-error">{formError}</p>}</form>
      <section className="panel result-panel"><div className="eyebrow">RISK SUMMARY</div><h2>Résultat théorique</h2>{risk ? <><div className="result-hero"><span>Quantité estimée</span><strong>{money(risk.quantity, 6)}</strong></div><div className="result-list"><Fact label="Budget de risque" value={money(risk.risk_budget)} /><Fact label="Perte max estimée, frais inclus au stop" value={money(risk.theoretical_loss)} /><Fact label="Profit estimé, frais déduits" value={money(risk.theoretical_profit)} /><Fact label="Exposition notionnelle" value={money(risk.exposure)} /><Fact label="Ratio risque / rendement brut" value={`1 : ${money(risk.risk_reward, 2)}`} /><Fact label="Frais estimés à la sortie" value={money(risk.fees_estimate)} /></div>{risk.warnings.map((warning) => <p className="warning-line" key={warning}><AlertTriangle size={14} />{warning}</p>)}</> : <EmptyState text="Renseignez le plan puis lancez le calcul." />}<p className="disclaimer-inline"><CircleHelp size={15} /> Le contrat, la valeur du pip/point et le change doivent être vérifiés auprès du fournisseur. Aucune formule universelle ne remplace les spécifications du marché.</p></section></div>
    </>;
  }
  function scannerPage() {
    return <>{pageTitle("MARKET SCANNER", "Scanner", "Filtre l'univers coté réellement disponible; tri par variation 24 h.")}
      <div className="toolbar panel"><div className="searchbox"><Search size={16} /><input placeholder="Filtrer le catalogue fournisseur…" value={search} onChange={(event) => setSearch(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") submitSearch(); }} /><button className="small-link" onClick={submitSearch}>Rechercher</button></div><span className="data-chip"><ListFilter size={14} /> {displayedMarkets.length} instruments</span></div><section className="panel"><MarketTable rows={displayedMarkets.filter((market) => market.data_status === "CONNECTED" || market.data_status === "DELAYED")} onSelect={(market) => { selectInstrument(market); setPage("Trading Charts"); }} onFavorite={toggleFavorite} favorites={favorites} /></section><p className="section-note">Filtrage avancé par RSI, MACD, ATR et breakout sera disponible lorsque l'historique sera validé pour l'instrument. Aucun signal ou prix n'est inventé.</p></>;
  }
  function backtestPage() {
    return <>{pageTitle("HISTORICAL SIMULATION", "Backtesting", "Croisement SMA exécuté à l'ouverture de la bougie suivante pour limiter le look-ahead bias.")}
      <section className="panel"><div className="toolbar"><label className="field-inline">Instrument<select value={symbol} onChange={(event) => selectSymbol(event.target.value)}>{availableSymbols.map((item) => <option key={item}>{item}</option>)}</select></label><label className="field-inline">Unité de temps<select value={interval} onChange={(event) => setInterval(event.target.value)}>{intervals.map((item) => <option key={item}>{item}</option>)}</select></label><button className="primary-btn" disabled={!analysis?.candles || busy} onClick={() => { setFormError(""); setBacktest(null); if (analysis) void runBacktest(analysis.candles, 20, 50).then(setBacktest).catch((reason: unknown) => setFormError(reason instanceof Error ? reason.message : "Backtest impossible.")); }}>Lancer le backtest <ArrowUpRight size={16} /></button></div>{formError && <p className="form-error">{formError}</p>}</section>
      {backtest ? <><div className="stat-grid"><Stat label="TRADES FERMÉS" value={String(backtest.trade_count)} detail="SMA 20/50 cross" icon={<Activity size={17} />} /><Stat label="RENDEMENT NET" value={`${money(backtest.net_return_percent)}%`} detail="Frais + slippage inclus" icon={<LineChart size={17} />} positive={backtest.net_return_percent >= 0} /><Stat label="TAUX GAGNANT" value={`${money(backtest.win_rate)}%`} detail="Sur trades fermés" icon={<Check size={17} />} /><Stat label="DRAWDOWN MAX" value={`${money(backtest.max_drawdown_percent)}%`} detail={`Profit factor ${money(backtest.profit_factor)}`} icon={<ArrowDownRight size={17} />} /></div><section className="panel"><div className="panel-head"><h2>Résultat de simulation</h2><span className="data-chip">{analysis?.candles.length} chandelles · {analysis?.provider}</span></div><p>{backtest.note}</p><p className="disclaimer-inline"><AlertTriangle size={15} /> Historique limité aux dernières bougies de l'API; pas de garantie de résultats futurs. Ordres ouverts en fin de fenêtre non comptabilisés.</p></section></> : <section className="panel"><EmptyState text="Lancez une simulation sur les données historiques disponibles." /></section>}</>;
  }
  function journalPage() {
    return <>{pageTitle("TRADE LOG", "Trading Journal", "Enregistrement manuel des trades clôturés, conservé dans ce navigateur uniquement.")}
      <form id="journal-form" className="panel form-panel" onSubmit={(event) => { event.preventDefault(); saveJournal(new FormData(event.currentTarget)); }}><div className="form-grid">
        <label className="field-inline">Instrument<select name="symbol">{availableSymbols.map((item) => <option key={item}>{item}</option>)}</select></label><label className="field-inline">Sens<select name="side"><option value="LONG">LONG</option><option value="SHORT">SHORT</option></select></label>
        <Field label="Entrée" name="entry" value="" min="0.00000001" step="any" /><Field label="Sortie" name="exit" value="" min="0.00000001" step="any" /><Field label="Stop-loss (facultatif)" name="stop" value="" min="0.00000001" step="any" required={false} /><Field label="Take-profit (facultatif)" name="target" value="" min="0.00000001" step="any" required={false} /><Field label="Quantité" name="quantity" value="" min="0.00000001" step="any" /><Field label="Frais totaux" name="fees" value="0" min="0" step="any" /><label className="field-inline span-all">Motif (facultatif)<input name="reason" maxLength={240} placeholder="Contexte ou raison de sortie" /></label>
      </div><button className="primary-btn" type="submit"><Plus size={16} /> Ajouter le trade clôturé</button>{formError && <p className="form-error">{formError}</p>}</form>
      <section className="panel"><div className="panel-head"><h2>Historique</h2><span className={`data-chip ${netJournal >= 0 ? "positive" : "negative"}`}>Net cumulé {money(netJournal)}</span></div>{journal.length ? <div className="table-scroll"><table><thead><tr><th>Date</th><th>Instrument</th><th>Sens</th><th>Entrée → sortie</th><th>Stop / cible</th><th>Quantité</th><th>Résultat net</th><th>Motif</th><th /></tr></thead><tbody>{journal.map((trade) => { const result = (trade.side === "LONG" ? trade.exit - trade.entry : trade.entry - trade.exit) * trade.quantity - trade.fees; return <tr key={trade.id}><td>{new Date(trade.date).toLocaleDateString("fr-FR")}</td><td className="strong">{trade.symbol}</td><td>{trade.side}</td><td>{money(trade.entry)} → {money(trade.exit)}</td><td>{money(trade.stop)} / {money(trade.target)}</td><td>{money(trade.quantity, 6)}</td><td className={result >= 0 ? "positive" : "negative"}>{money(result)}</td><td>{trade.reason || "—"}</td>      <td><button className="icon-btn" aria-label="Supprimer le trade" onClick={() => { setJournal((items) => items.filter((item) => item.id !== trade.id)); if (storageDiagnostic?.status === "CONNECTED") void deleteJournal(trade.id).catch(() => undefined); }}><X size={15} /></button></td></tr>; })}</tbody></table></div> : <EmptyState text="Aucun trade enregistré." />}</section></>;
  }
  function alertsPage() {
    return <>{pageTitle("PRICE MONITOR", "Alerts", "Alertes de prix évaluées lors de l'actualisation des cotations dans l'application.")}
      <form id="alert-form" className="panel form-panel" onSubmit={(event) => { event.preventDefault(); addAlert(new FormData(event.currentTarget)); }}><div className="form-grid"><label className="field-inline">Instrument<select name="symbol">{availableSymbols.map((item) => <option key={item}>{item}</option>)}</select></label><label className="field-inline">Condition<select name="condition"><option value="above">Prix supérieur ou égal</option><option value="below">Prix inférieur ou égal</option></select></label><Field label="Prix cible" name="target" value="" min="0.00000001" step="any" /></div><button className="primary-btn" type="submit"><Plus size={16} /> Créer l'alerte</button>{formError && <p className="form-error">{formError}</p>}</form>
      <section className="panel"><div className="panel-head"><h2>Alertes enregistrées</h2><span className="data-chip">{storageDiagnostic?.status === "CONNECTED" ? "PostgreSQL + navigateur" : "État local · navigateur"}</span></div>{alerts.length ? alerts.map((alert) => <div className="alert-row alert-list" key={alert.id}><span className={alert.triggered ? "alert-icon triggered" : "alert-icon"}><Bell size={14} /></span><span><b>{alert.symbol}</b><small>Prix {alert.condition === "above" ? "≥" : "≤"} {money(alert.target)}</small></span><i className={alert.triggered ? "status-triggered" : ""}>{alert.triggered ? "Déclenchée" : "En attente"}</i><button className="icon-btn" aria-label="Supprimer alerte" onClick={() => { setAlerts((items) => items.filter((item) => item.id !== alert.id)); if (storageDiagnostic?.status === "CONNECTED") void deleteAlert(alert.id).catch(() => undefined); }}><X size={15} /></button></div>) : <EmptyState text="Aucune alerte configurée." />}</section><p className="section-note">Pas de notifications en arrière-plan ni par e-mail pour le moment; les seuils sont testés lors d'un rafraîchissement réussi de l'application.</p></>;
  }
  function portfolioPage() {
    return <>{pageTitle("ACCOUNT OVERVIEW", "Portfolio", "Vue agrégée du journal local. Aucun compte de courtage n'est connecté.")}
      <div className="stat-grid"><Stat label="TRADES JOURNALISÉS" value={String(journal.length)} detail="Clôturés, saisie manuelle" icon={<Activity size={17} />} /><Stat label="RÉSULTAT NET JOURNAL" value={`${netJournal >= 0 ? "+" : ""}${money(netJournal)}`} detail="Après frais saisis" icon={<LineChart size={17} />} positive={netJournal >= 0} /><Stat label="ALERTES DE PRIX" value={String(alerts.filter((alert) => !alert.triggered).length)} detail="Navigateur local" icon={<Bell size={17} />} /><Stat label="EXÉCUTION" value="Désactivée" detail="Aucune connexion broker" icon={<Shield size={17} />} /></div><div className="panel"><p className="disclaimer-inline"><CircleHelp size={16} /> Le journal est local à ce navigateur. Aucune position réelle ni solde de courtage n'est lu ou transmis.</p></div></>;
  }
  function settingsPage() {
    return <>{pageTitle("CONFIGURATION", "Settings", "Diagnostics vérifiés des API et du stockage; les clés restent côté backend.")}
      <section className="panel settings-list">{providerDiagnostics.map((item) => <div className="setting-row" key={item.provider_id}><div><b>{item.provider}</b><small>{item.categories.join(", ")} · {item.details}</small><small>Vérifié {new Date(item.checked_at).toLocaleString("fr-FR")}</small></div><span className={`status-text ${item.status.toLowerCase()}`}><i className={`status-pip ${item.status.toLowerCase()}`} />{item.status}</span></div>)}<div className="setting-row"><div><b>PostgreSQL</b><small>{storageDiagnostic?.details ?? "Diagnostic indisponible."}</small></div><span className={`status-text ${(storageDiagnostic?.status ?? "DISCONNECTED").toLowerCase()}`}>{storageDiagnostic?.status ?? "DISCONNECTED"}</span></div><div className="setting-row"><div><b>Trading réel</b><small>Les routes d'exécution ne sont pas présentes.</small></div><span className="status-disabled">Désactivé</span></div></section><section className="panel"><h2>Configuration backend</h2><p className="muted">Voir <code>.env.example</code> pour les variables. TWELVE_DATA_API_KEY n'est lue que par le backend. Vérifiez la couverture, les délais, les licences et le forfait fournisseur.</p></section></>;
  }
}

function Stat({ label, value, detail, icon, positive }: { label: string; value: string; detail: string; icon: React.ReactNode; positive?: boolean }) {
  return <div className="panel stat-card"><div className="stat-top"><span>{label}</span><i>{icon}</i></div><strong className={positive === undefined ? "" : positive ? "positive" : "negative"}>{value}</strong><small>{detail}</small></div>;
}
function Fact({ label, value }: { label: string; value: string }) { return <div className="fact"><span>{label}</span><b>{value}</b></div>; }
function EmptyState({ text }: { text: string }) { return <div className="empty-state"><span className="empty-icon"><Activity size={19} /></span><p>{text}</p></div>; }
function Field({ label, name, value, min, max, step, required = true }: { label: string; name: string; value: string; min?: string; max?: string; step?: string; required?: boolean }) {
  return <label className="field-inline">{label}<input name={name} type="number" defaultValue={value} min={min} max={max} step={step} required={required} /></label>;
}
function MarketTable({ rows, onSelect, onFavorite, favorites, compact = false }: { rows: Market[]; onSelect: (market: Market) => void; onFavorite: (market: Market) => void; favorites: string[]; compact?: boolean }) {
  if (!rows.length) return <EmptyState text="Aucune cotation disponible pour ce filtre." />;
  return <div className="table-scroll"><table><thead><tr><th>INSTRUMENT</th>{!compact && <><th>CATÉGORIE / TYPE</th><th>MARCHÉ</th></>}<th>DERNIER PRIX</th><th>VAR. 24H</th>{!compact && <><th>VOLUME 24H</th><th>FOURNISSEUR / STATUT</th><th>SOURCE / UTC</th></>}<th /></tr></thead><tbody>{rows.map((market) => <tr key={`${market.provider_id}:${market.asset_class}:${market.symbol}`}><td><button className="market-name" disabled={market.data_status === "DISCONNECTED" || market.data_status === "ERROR"} onClick={() => onSelect(market)}><b>{market.symbol}</b><small>{market.name} · {market.quote_currency ?? "devise —"}</small></button></td>{!compact && <><td><span className="data-chip">{market.asset_class} · {market.instrument_type}</span></td><td>{market.market}</td></>}<td className="strong">{money(market.price, market.price && market.price < 1 ? 6 : 2)}</td><td className={market.change_percent == null ? "muted" : market.change_percent >= 0 ? "positive" : "negative"}>{market.change_percent == null ? "—" : `${market.change_percent >= 0 ? "+" : ""}${money(market.change_percent)}%`}</td>{!compact && <><td>{money(market.volume, 0)}</td><td><span className={`status-text ${market.data_status.toLowerCase()}`}>{market.provider} · {market.data_status}</span>{market.quality_issues.map((issue) => <small className="timestamp" key={issue}>{issue}</small>)}</td><td><span className="provider-label">{market.source}</span>{market.timestamp && <small className="timestamp">{new Date(market.timestamp).toLocaleString("fr-FR")}</small>}</td></>}<td><button className={`icon-btn favorite-btn ${favorites.includes(`${market.provider_id}:${market.symbol}`) || favorites.includes(market.symbol) ? "favorited" : ""}`} onClick={() => onFavorite(market)} aria-label="Favori"><Star size={15} /></button></td></tr>)}</tbody></table></div>;
}
