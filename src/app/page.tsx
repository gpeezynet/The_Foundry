"use client";

import { FormEvent, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Alert, getAlerts, markTriggered, upsertAlert } from "@/lib/alerts";
import { addToWatchlist, getWatchlist, removeFromWatchlist } from "@/lib/watchlist";

type SymbolSearchResult = {
  symbol: string;
  name?: string;
  exchange?: string;
  type?: string;
};

type SymbolSearchResponse = {
  q: string;
  results: SymbolSearchResult[];
};

type AlertCheckResult = {
  symbol: string;
  lastClose: number;
  prevClose: number;
  fetchedAt: string;
  source: "twelvedata" | "alphavantage";
  cache: "hit" | "miss";
};

type AlertCheckResponse = {
  results: AlertCheckResult[];
};

const QUICK_SYMBOLS = ["AAPL", "MSFT", "TSLA", "SPY"];

function alertStatus(alert: Alert): "ACTIVE" | "TRIGGERED" | "OFF" {
  if (alert.triggeredAt) {
    return "TRIGGERED";
  }
  return alert.isActive ? "ACTIVE" : "OFF";
}

function alertStatusClasses(alert: Alert): string {
  const status = alertStatus(alert);
  if (status === "TRIGGERED") {
    return alert.direction === "above"
      ? "bg-emerald-100 text-emerald-800"
      : "bg-rose-100 text-rose-800";
  }
  if (status === "ACTIVE") {
    return "bg-sky-100 text-sky-800";
  }
  return "bg-slate-200 text-slate-700";
}

export default function Home() {
  const router = useRouter();
  const blurTimer = useRef<number | null>(null);

  const [symbol, setSymbol] = useState("AAPL");
  const [watchlist, setWatchlist] = useState<string[]>(() => getWatchlist());
  const [alerts, setAlerts] = useState<Alert[]>(() => getAlerts());
  const [searchResults, setSearchResults] = useState<SymbolSearchResult[]>([]);
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchLoading, setSearchLoading] = useState(false);
  const [checkRunning, setCheckRunning] = useState(false);
  const [checkMessage, setCheckMessage] = useState<string | null>(null);

  const goToSymbol = (value: string) => {
    const normalized = value.trim().toUpperCase();
    if (!normalized) {
      return;
    }
    router.push(`/symbol/${encodeURIComponent(normalized)}`);
  };

  const onSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    goToSymbol(symbol);
  };

  const onAddToWatchlist = () => {
    setWatchlist(addToWatchlist(symbol));
  };

  const onRemoveFromWatchlist = (value: string) => {
    setWatchlist(removeFromWatchlist(value));
  };

  useEffect(() => {
    const query = symbol.trim();
    if (query.length < 1) {
      setSearchResults([]);
      setSearchOpen(false);
      return;
    }

    const controller = new AbortController();
    const timeout = window.setTimeout(async () => {
      setSearchLoading(true);
      try {
        const response = await fetch(`/api/symbol-search?q=${encodeURIComponent(query)}`, {
          method: "GET",
          cache: "no-store",
          signal: controller.signal,
        });

        if (!response.ok) {
          setSearchResults([]);
          setSearchOpen(false);
          return;
        }

        const payload = (await response.json()) as SymbolSearchResponse;
        const results = Array.isArray(payload.results) ? payload.results : [];
        setSearchResults(results);
        setSearchOpen(results.length > 0);
      } catch (error) {
        if ((error as Error).name === "AbortError") {
          return;
        }
        setSearchResults([]);
        setSearchOpen(false);
      } finally {
        setSearchLoading(false);
      }
    }, 200);

    return () => {
      controller.abort();
      window.clearTimeout(timeout);
    };
  }, [symbol]);

  const runAlertCheck = async (symbolsToCheck?: string[]) => {
    const currentAlerts = getAlerts();
    setAlerts(currentAlerts);

    const symbols =
      symbolsToCheck && symbolsToCheck.length > 0
        ? symbolsToCheck
        : [...new Set(currentAlerts.map((alert) => alert.symbol))];

    if (symbols.length === 0) {
      setCheckMessage("No alerts to check.");
      return;
    }

    setCheckRunning(true);
    setCheckMessage(null);

    try {
      const response = await fetch("/api/check-alerts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbols }),
      });

      if (!response.ok) {
        throw new Error("Alert check request failed.");
      }

      const payload = (await response.json()) as AlertCheckResponse;
      const snapshots = new Map(payload.results.map((item) => [item.symbol, item]));

      let nextAlerts = currentAlerts;
      let triggeredCount = 0;

      for (const originalAlert of currentAlerts) {
        const snapshot = snapshots.get(originalAlert.symbol);
        if (!snapshot) {
          continue;
        }

        const latestAlert = nextAlerts.find((alert) => alert.id === originalAlert.id);
        if (!latestAlert) {
          continue;
        }

        const nowIso = new Date().toISOString();
        const shouldTriggerAbove =
          latestAlert.direction === "above" &&
          latestAlert.isActive &&
          !latestAlert.triggeredAt &&
          snapshot.lastClose >= latestAlert.target &&
          snapshot.prevClose < latestAlert.target;
        const shouldTriggerBelow =
          latestAlert.direction === "below" &&
          latestAlert.isActive &&
          !latestAlert.triggeredAt &&
          snapshot.lastClose <= latestAlert.target &&
          snapshot.prevClose > latestAlert.target;

        if (shouldTriggerAbove || shouldTriggerBelow) {
          nextAlerts = markTriggered(latestAlert.id, {
            triggeredAt: nowIso,
            lastCheckedAt: nowIso,
            lastClose: snapshot.lastClose,
          });
          triggeredCount += 1;
        } else {
          nextAlerts = upsertAlert({
            ...latestAlert,
            lastCheckedAt: nowIso,
            lastClose: snapshot.lastClose,
          });
        }
      }

      setAlerts(nextAlerts);
      setCheckMessage(
        `Check complete. ${triggeredCount} alert${triggeredCount === 1 ? "" : "s"} triggered.`,
      );
    } catch {
      setCheckMessage("Alert check failed. Please try again.");
    } finally {
      setCheckRunning(false);
    }
  };

  return (
    <main className="min-h-screen bg-slate-50 px-6 py-12">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-8 rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <header className="space-y-2">
          <h1 className="text-3xl font-bold text-slate-900">LTC_Manager</h1>
          <p className="text-slate-600">
            Enter a ticker symbol to load daily candlestick history.
          </p>
        </header>

        <form onSubmit={onSubmit} className="flex flex-col gap-3">
          <div className="relative">
            <input
              value={symbol}
              onChange={(event) => setSymbol(event.target.value.toUpperCase())}
              onFocus={() => {
                if (searchResults.length > 0) {
                  setSearchOpen(true);
                }
              }}
              onBlur={() => {
                blurTimer.current = window.setTimeout(() => setSearchOpen(false), 120);
              }}
              placeholder="e.g. AAPL"
              className="w-full rounded-md border border-slate-300 bg-white px-4 py-2 text-slate-900 placeholder:text-slate-400 outline-none ring-slate-400 focus:ring-2"
            />

            {searchOpen && searchResults.length > 0 ? (
              <div className="absolute z-20 mt-1 max-h-72 w-full overflow-y-auto rounded-md border border-slate-200 bg-white shadow-lg">
                {searchResults.map((result) => (
                  <button
                    key={`${result.symbol}-${result.exchange ?? ""}`}
                    type="button"
                    onMouseDown={() => {
                      if (blurTimer.current !== null) {
                        window.clearTimeout(blurTimer.current);
                      }
                    }}
                    onClick={() => {
                      setSymbol(result.symbol);
                      setSearchOpen(false);
                      goToSymbol(result.symbol);
                    }}
                    className="flex w-full flex-col items-start gap-0.5 border-b border-slate-100 px-3 py-2 text-left last:border-b-0 hover:bg-slate-50"
                  >
                    <span className="text-sm font-semibold text-slate-900">{result.symbol}</span>
                    <span className="text-xs text-slate-600">
                      {result.name ?? "Unknown"}
                      {result.exchange ? ` | ${result.exchange}` : ""}
                      {result.type ? ` | ${result.type}` : ""}
                    </span>
                  </button>
                ))}
              </div>
            ) : null}
          </div>

          <div className="flex flex-col gap-3 sm:flex-row">
            <button
              type="button"
              onClick={onAddToWatchlist}
              className="rounded-md border border-slate-300 bg-white px-5 py-2 font-medium text-slate-900 hover:bg-slate-100"
            >
              Add
            </button>
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-5 py-2 font-medium text-white hover:bg-slate-700"
            >
              Open Chart
            </button>
            {searchLoading ? (
              <p className="self-center text-sm text-slate-500">Searching...</p>
            ) : null}
          </div>
        </form>

        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-700">
            Watchlist
          </h2>
          {watchlist.length === 0 ? (
            <p className="text-sm text-slate-500">No symbols saved yet.</p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {watchlist.map((watchSymbol) => (
                <div
                  key={watchSymbol}
                  className="flex items-center gap-1 rounded-md border border-slate-300 bg-white px-2 py-1"
                >
                  <button
                    type="button"
                    onClick={() => goToSymbol(watchSymbol)}
                    className="rounded px-2 py-1 text-sm font-medium text-slate-800 hover:bg-slate-100"
                  >
                    {watchSymbol}
                  </button>
                  <button
                    type="button"
                    onClick={() => onRemoveFromWatchlist(watchSymbol)}
                    aria-label={`Remove ${watchSymbol} from watchlist`}
                    className="rounded px-2 py-1 text-sm font-medium text-slate-500 hover:bg-slate-100 hover:text-slate-900"
                  >
                    X
                  </button>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-3">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-700">Alerts</h2>
            <button
              type="button"
              onClick={() => void runAlertCheck()}
              disabled={checkRunning}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {checkRunning ? "Checking..." : "Run Alert Check"}
            </button>
          </div>
          {checkMessage ? <p className="text-sm text-slate-600">{checkMessage}</p> : null}
          {alerts.length === 0 ? (
            <p className="text-sm text-slate-500">No alerts configured.</p>
          ) : (
            <div className="space-y-2">
              {alerts.map((alert) => (
                <div
                  key={alert.id}
                  className="flex flex-col gap-1 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="text-sm text-slate-800">
                    <span className="font-semibold">{alert.symbol}</span> {alert.direction}{" "}
                    <span className="font-semibold">{alert.target.toFixed(2)}</span>
                    {typeof alert.lastClose === "number" ? (
                      <span className="text-slate-600"> | last close {alert.lastClose.toFixed(2)}</span>
                    ) : null}
                  </div>
                  <span
                    className={`inline-flex w-fit rounded px-2 py-0.5 text-xs font-semibold ${alertStatusClasses(alert)}`}
                  >
                    {alertStatus(alert)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-700">
            Quick Symbols
          </h2>
          <div className="flex flex-wrap gap-2">
            {QUICK_SYMBOLS.map((quickSymbol) => (
              <button
                key={quickSymbol}
                type="button"
                onClick={() => goToSymbol(quickSymbol)}
                className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100"
              >
                {quickSymbol}
              </button>
            ))}
          </div>
        </section>
      </div>
    </main>
  );
}
