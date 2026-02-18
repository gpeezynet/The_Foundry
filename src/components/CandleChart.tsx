"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  CandlestickSeries,
  CandlestickData,
  IChartApi,
  ISeriesApi,
  UTCTimestamp,
  createChart,
} from "lightweight-charts";

export type Candle = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

type RangeKey = "1Q" | "2Q" | "YTD" | "1Y" | "5Y" | "MAX";

const RANGE_OPTIONS: RangeKey[] = ["1Q", "2Q", "YTD", "1Y", "5Y", "MAX"];

const RANGE_TO_DAYS: Partial<Record<RangeKey, number>> = {
  "1Q": 92,
  "2Q": 184,
  "1Y": 365,
  "5Y": 365 * 5,
};

function getRangeStartTime(candles: Candle[], range: RangeKey): number | null {
  if (range === "MAX" || candles.length === 0) {
    return null;
  }

  const latest = candles[candles.length - 1].time;
  if (range === "YTD") {
    const latestDate = new Date(latest * 1000);
    return Math.floor(Date.UTC(latestDate.getUTCFullYear(), 0, 1) / 1000);
  }

  const days = RANGE_TO_DAYS[range];
  if (!days) {
    return null;
  }

  return latest - days * 24 * 60 * 60;
}

function filterByRange(candles: Candle[], range: RangeKey): Candle[] {
  const startTime = getRangeStartTime(candles, range);
  if (!startTime) {
    return candles;
  }
  return candles.filter((candle) => candle.time >= startTime);
}

type CandleChartProps = {
  symbol: string;
  candles: Candle[];
};

export default function CandleChart({ symbol, candles }: CandleChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const [range, setRange] = useState<RangeKey>("1Y");

  const filteredCandles = useMemo(() => filterByRange(candles, range), [candles, range]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) {
      return;
    }

    const chart = createChart(container, {
      width: container.clientWidth,
      height: 480,
      layout: {
        background: { color: "#ffffff" },
        textColor: "#111827",
      },
      grid: {
        vertLines: { color: "#e5e7eb" },
        horzLines: { color: "#e5e7eb" },
      },
      rightPriceScale: {
        borderColor: "#d1d5db",
      },
      timeScale: {
        borderColor: "#d1d5db",
      },
    });

    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#16a34a",
      downColor: "#dc2626",
      wickUpColor: "#16a34a",
      wickDownColor: "#dc2626",
      borderVisible: false,
    });

    chartRef.current = chart;
    seriesRef.current = series;

    const resizeObserver = new ResizeObserver(() => {
      chart.applyOptions({ width: container.clientWidth });
    });
    resizeObserver.observe(container);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, []);

  useEffect(() => {
    if (!seriesRef.current || !chartRef.current) {
      return;
    }

    const data: CandlestickData<UTCTimestamp>[] = filteredCandles.map((candle) => ({
      time: candle.time as UTCTimestamp,
      open: candle.open,
      high: candle.high,
      low: candle.low,
      close: candle.close,
    }));

    seriesRef.current.setData(data);
    chartRef.current.timeScale().fitContent();
  }, [filteredCandles]);

  return (
    <section className="space-y-4">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <h2 className="text-xl font-semibold text-slate-900">{symbol} Candlesticks</h2>
        <p className="text-sm text-slate-600">Candles shown: {filteredCandles.length}</p>
      </div>

      <div className="flex flex-wrap gap-2">
        {RANGE_OPTIONS.map((option) => (
          <button
            key={option}
            type="button"
            onClick={() => setRange(option)}
            className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
              range === option
                ? "bg-slate-900 text-white"
                : "bg-slate-200 text-slate-700 hover:bg-slate-300"
            }`}
          >
            {option}
          </button>
        ))}
      </div>

      <div className="h-[480px] w-full rounded-md border border-slate-200 bg-white p-2">
        <div ref={containerRef} className="h-full w-full" />
      </div>
    </section>
  );
}
