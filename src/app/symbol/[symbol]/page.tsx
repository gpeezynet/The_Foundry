"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { FormEvent, useEffect, useMemo, useState } from "react";
import CandleChart, { Candle } from "@/components/CandleChart";
import {
  Alert,
  AlertDirection,
  getAlerts,
  markTriggered,
  removeAlert,
  toggleAlert,
  upsertAlert,
} from "@/lib/alerts";
import { addToWatchlist, getWatchlist, removeFromWatchlist } from "@/lib/watchlist";

type CandleApiSuccess = {
  symbol: string;
  candles: Candle[];
  source: "twelvedata" | "alphavantage";
  cache: "hit" | "miss";
  fetchedAt: string;
};

type CandleApiError = {
  error: string;
  details?: string;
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

function createAlertId(): string {
  return `${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

export default function SymbolPage() {
  const params = useParams<{ symbol: string }>();
  const symbol = useMemo(() => (params?.symbol ?? "").toUpperCase(), [params?.symbol]);

  const [candles, setCandles] = useState<Candle[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState<"twelvedata" | "alphavantage" | null>(null);
  const [cacheStatus, setCacheStatus] = useState<"hit" | "miss" | null>(null);
  const [fetchedAt, setFetchedAt] = useState<string | null>(null);
  const [watchlist, setWatchlist] = useState<string[]>(() => getWatchlist());
  const [alerts, setAlerts] = useState<Alert[]>(() => getAlerts());
  const [direction, setDirection] = useState<AlertDirection>("above");
  const [target, setTarget] = useState("");
  const [alertMessage, setAlertMessage] = useState<string | null>(null);
  const [checkRunning, setCheckRunning] = useState(false);

  const inWatchlist = symbol ? watchlist.includes(symbol) : false;
  const symbolAlerts = useMemo(
    () => alerts.filter((alert) => alert.symbol === symbol),
    [alerts, symbol],
  );

  const quote = useMemo(() => {
    if (candles.length === 0) {
      return null;
    }

    const lastClose = candles[candles.length - 1].close;
    const prevClose = candles.length > 1 ? candles[candles.length - 2].close : lastClose;
    const change = lastClose - prevClose;
    const changePct = prevClose !== 0 ? (change / prevClose) * 100 : 0;

    return { lastClose, prevClose, change, changePct };
  }, [candles]);

  useEffect(() => {
    if (!symbol) {
      setError("Missing symbol in route.");
      setLoading(false);
      setCandles([]);
      setSource(null);
      setCacheStatus(null);
      setFetchedAt(null);
      return;
    }

    const controller = new AbortController();

    async function loadCandles() {
      setLoading(true);
      setError(null);

      try {
        const response = await fetch(`/api/candles?symbol=${encodeURIComponent(symbol)}`, {
          method: "GET",
          cache: "no-store",
          signal: controller.signal,
        });

        const payload = (await response.json()) as CandleApiSuccess | CandleApiError;

        if (!response.ok) {
          const message = "error" in payload ? payload.error : "Failed to load candle data.";
          const details = "details" in payload && payload.details ? ` ${payload.details}` : "";
          throw new Error(`${message}${details}`);
        }

        if (!("candles" in payload) || !Array.isArray(payload.candles)) {
          throw new Error("Invalid API response shape.");
        }

        setCandles(payload.candles);
        setSource(payload.source);
        setCacheStatus(payload.cache);
        setFetchedAt(payload.fetchedAt);
      } catch (caughtError) {
        if ((caughtError as Error).name === "AbortError") {
          return;
        }
        setCandles([]);
        setSource(null);
        setCacheStatus(null);
        setFetchedAt(null);
        setError((caughtError as Error).message);
      } finally {
        setLoading(false);
      }
    }

    void loadCandles();

    return () => controller.abort();
  }, [symbol]);

  const runSymbolAlertCheck = async () => {
    if (!symbol) {
      return;
    }

    const currentAlerts = getAlerts();
    setAlerts(currentAlerts);

    const targetAlerts = currentAlerts.filter((alert) => alert.symbol === symbol);
    if (targetAlerts.length === 0) {
      setAlertMessage("No alerts for this symbol.");
      return;
    }

    setCheckRunning(true);
    setAlertMessage(null);

    try {
      const response = await fetch("/api/check-alerts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbols: [symbol] }),
      });

      if (!response.ok) {
        throw new Error("Failed to run alert check.");
      }

      const payload = (await response.json()) as AlertCheckResponse;
      const snapshot = payload.results.find((item) => item.symbol === symbol);
      if (!snapshot) {
        setAlertMessage("No candle snapshot returned for this symbol.");
        return;
      }

      let nextAlerts = currentAlerts;
      let triggeredCount = 0;

      for (const originalAlert of targetAlerts) {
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
      setAlertMessage(
        `Check complete. ${triggeredCount} alert${triggeredCount === 1 ? "" : "s"} triggered.`,
      );
    } catch {
      setAlertMessage("Alert check failed. Please try again.");
    } finally {
      setCheckRunning(false);
    }
  };

  const onAddAlert = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const parsedTarget = Number.parseFloat(target);

    if (!symbol || !Number.isFinite(parsedTarget)) {
      setAlertMessage("Enter a valid numeric target.");
      return;
    }

    const created = new Date().toISOString();
    const newAlert: Alert = {
      id: createAlertId(),
      symbol,
      direction,
      target: parsedTarget,
      isActive: true,
      createdAt: created,
    };

    setAlerts(upsertAlert(newAlert));
    setTarget("");
    setAlertMessage("Alert added.");
  };

  return (
    <main className="min-h-screen bg-slate-50 px-6 py-10">
      <div className="mx-auto flex w-full max-w-5xl flex-col gap-6 rounded-xl border border-slate-200 bg-white p-6 shadow-sm sm:p-8">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <h1 className="text-2xl font-bold text-slate-900">{symbol || "Symbol"} Daily Chart</h1>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                if (!symbol) {
                  return;
                }
                if (inWatchlist) {
                  setWatchlist(removeFromWatchlist(symbol));
                } else {
                  setWatchlist(addToWatchlist(symbol));
                }
              }}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100"
            >
              {inWatchlist ? "Remove from watchlist" : "Add to watchlist"}
            </button>
            <Link
              href="/"
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-100"
            >
              Back
            </Link>
          </div>
        </div>

        {!loading && !error && quote ? (
          <section className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">
                  {symbol} <span className="text-sm font-medium text-slate-600">({source})</span>
                </h2>
                <p className="text-sm text-slate-600">
                  Cache: {cacheStatus} | Fetched:{" "}
                  {fetchedAt ? new Date(fetchedAt).toLocaleString() : "n/a"}
                </p>
              </div>
              <div className="text-right">
                <p className="text-2xl font-bold text-slate-900">${quote.lastClose.toFixed(2)}</p>
                <p
                  className={`text-sm font-semibold ${
                    quote.change >= 0 ? "text-emerald-700" : "text-rose-700"
                  }`}
                >
                  {quote.change >= 0 ? "+" : ""}
                  {quote.change.toFixed(2)} ({quote.change >= 0 ? "+" : ""}
                  {quote.changePct.toFixed(2)}%)
                </p>
              </div>
            </div>
          </section>
        ) : null}

        <section className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <h2 className="text-base font-semibold text-slate-900">Alerts</h2>
            <button
              type="button"
              onClick={() => void runSymbolAlertCheck()}
              disabled={checkRunning}
              className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {checkRunning ? "Checking..." : "Run check for this symbol"}
            </button>
          </div>

          <p className="text-xs text-slate-600">Alerts are evaluated against daily close.</p>

          <form onSubmit={onAddAlert} className="flex flex-col gap-2 sm:flex-row">
            <select
              value={direction}
              onChange={(event) => setDirection(event.target.value as AlertDirection)}
              className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900"
            >
              <option value="above">above</option>
              <option value="below">below</option>
            </select>
            <input
              type="number"
              inputMode="decimal"
              step="0.01"
              value={target}
              onChange={(event) => setTarget(event.target.value)}
              placeholder="Target close price"
              className="w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400"
            />
            <button
              type="submit"
              className="rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-700"
            >
              Add alert
            </button>
          </form>

          {alertMessage ? <p className="text-sm text-slate-600">{alertMessage}</p> : null}

          {symbolAlerts.length === 0 ? (
            <p className="text-sm text-slate-500">No alerts for this symbol.</p>
          ) : (
            <div className="space-y-2">
              {symbolAlerts.map((alert) => (
                <div
                  key={alert.id}
                  className="flex flex-col gap-2 rounded-md border border-slate-200 bg-white p-3"
                >
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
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

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => setAlerts(toggleAlert(alert.id))}
                      className="rounded-md border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
                    >
                      {alert.isActive ? "Disable" : "Enable"}
                    </button>
                    <button
                      type="button"
                      onClick={() => setAlerts(removeAlert(alert.id))}
                      className="rounded-md border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
                    >
                      Remove
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        setAlerts(
                          upsertAlert({
                            ...alert,
                            isActive: true,
                            triggeredAt: undefined,
                          }),
                        )
                      }
                      className="rounded-md border border-slate-300 bg-white px-3 py-1 text-xs font-medium text-slate-800 hover:bg-slate-100"
                    >
                      Clear Trigger (reactivate)
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {loading ? <p className="text-slate-600">Loading candles...</p> : null}

        {!loading && error ? (
          <div className="rounded-md border border-red-300 bg-red-50 p-4 text-red-700">
            <p>{error}</p>
          </div>
        ) : null}

        {!loading && !error && candles.length === 0 ? (
          <p className="text-slate-600">No candle data available.</p>
        ) : null}

        {!loading && !error && candles.length > 0 ? (
          <CandleChart symbol={symbol} candles={candles} />
        ) : null}
      </div>
    </main>
  );
}
