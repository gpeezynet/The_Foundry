import { NextRequest, NextResponse } from "next/server";
import { getCached, setCached } from "@/lib/candleCache";

export const runtime = "nodejs";

type Candle = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

type CandleSource = "twelvedata" | "alphavantage";
type CacheStatus = "hit" | "miss";

type AlphaDailyPoint = Record<string, string>;
type AlphaResponse = {
  Note?: string;
  Information?: string;
  "Error Message"?: string;
  "Time Series (Daily)"?: Record<string, AlphaDailyPoint>;
};

type TwelveDataValue = {
  datetime: string;
  open: string;
  high: string;
  low: string;
  close: string;
  volume?: string;
};

type TwelveDataResponse = {
  status?: string;
  code?: number;
  message?: string;
  values?: TwelveDataValue[];
};

const SYMBOL_PATTERN = /^[A-Za-z0-9.\-]{1,15}$/;
const CACHE_TTL_MS = 6 * 60 * 60 * 1000;

function toUnixDayUtc(dateLike: string): number {
  const day = dateLike.slice(0, 10);
  return Math.floor(Date.parse(`${day}T00:00:00Z`) / 1000);
}

function sortAsc(candles: Candle[]): Candle[] {
  return candles.sort((a, b) => a.time - b.time);
}

function parseAlphaSeries(series: Record<string, AlphaDailyPoint>): Candle[] {
  const candles = Object.entries(series)
    .map(([date, point]) => {
      const time = toUnixDayUtc(date);
      const open = Number.parseFloat(point["1. open"]);
      const high = Number.parseFloat(point["2. high"]);
      const low = Number.parseFloat(point["3. low"]);
      const close = Number.parseFloat(point["4. close"]);
      const volume = Number.parseInt(point["5. volume"] ?? point["6. volume"], 10);

      if (
        Number.isNaN(time) ||
        Number.isNaN(open) ||
        Number.isNaN(high) ||
        Number.isNaN(low) ||
        Number.isNaN(close) ||
        Number.isNaN(volume)
      ) {
        return null;
      }

      return { time, open, high, low, close, volume };
    })
    .filter((candle): candle is Candle => candle !== null);

  return sortAsc(candles);
}

function parseTwelveDataValues(values: TwelveDataValue[]): Candle[] {
  const candles = values
    .map((point) => {
      const time = toUnixDayUtc(point.datetime);
      const open = Number.parseFloat(point.open);
      const high = Number.parseFloat(point.high);
      const low = Number.parseFloat(point.low);
      const close = Number.parseFloat(point.close);
      const volume = Number.parseInt(point.volume ?? "0", 10);

      if (
        Number.isNaN(time) ||
        Number.isNaN(open) ||
        Number.isNaN(high) ||
        Number.isNaN(low) ||
        Number.isNaN(close) ||
        Number.isNaN(volume)
      ) {
        return null;
      }

      return { time, open, high, low, close, volume };
    })
    .filter((candle): candle is Candle => candle !== null);

  return sortAsc(candles);
}

function resolveTwelveDataErrorStatus(message: string): number {
  const normalized = message.toLowerCase();
  if (
    normalized.includes("credit") ||
    normalized.includes("quota") ||
    normalized.includes("limit") ||
    normalized.includes("frequency")
  ) {
    return 429;
  }

  if (normalized.includes("api key") || normalized.includes("apikey")) {
    return 401;
  }

  if (normalized.includes("symbol")) {
    return 404;
  }

  return 400;
}

function isCacheFresh(fetchedAt: string): boolean {
  const parsed = Date.parse(fetchedAt);
  if (Number.isNaN(parsed)) {
    return false;
  }
  return Date.now() - parsed <= CACHE_TTL_MS;
}

function success(
  symbol: string,
  candles: Candle[],
  source: CandleSource,
  cache: CacheStatus,
  fetchedAt: string,
) {
  return NextResponse.json(
    { symbol, candles, source, cache, fetchedAt },
    { status: 200, headers: { "Cache-Control": "no-store" } },
  );
}

function cacheMissResponse(symbol: string, source: CandleSource, candles: Candle[]) {
  const fallbackFetchedAt = new Date().toISOString();
  setCached(symbol, source, candles);
  const persisted = getCached(symbol, source);
  return success(symbol, candles, source, "miss", persisted?.fetchedAt ?? fallbackFetchedAt);
}

export async function GET(request: NextRequest) {
  const symbolParam = request.nextUrl.searchParams.get("symbol")?.trim() ?? "";
  const symbol = symbolParam.toUpperCase();
  const refresh = request.nextUrl.searchParams.get("refresh") === "1";

  if (!symbol) {
    return NextResponse.json(
      { error: "Missing required query parameter: symbol" },
      { status: 400 },
    );
  }

  if (!SYMBOL_PATTERN.test(symbol)) {
    return NextResponse.json(
      { error: "Invalid symbol format. Use letters, numbers, dot, or dash." },
      { status: 400 },
    );
  }

  const twelveDataKey = process.env.TWELVEDATA_API_KEY;
  const alphaVantageKey = process.env.ALPHAVANTAGE_API_KEY;
  const source: CandleSource | null = twelveDataKey
    ? "twelvedata"
    : alphaVantageKey
      ? "alphavantage"
      : null;

  if (!source) {
    return NextResponse.json(
      {
        error:
          "Missing API key. Set TWELVEDATA_API_KEY (recommended) or ALPHAVANTAGE_API_KEY.",
      },
      { status: 500 },
    );
  }

  if (!refresh) {
    const cached = getCached(symbol, source);
    if (cached && isCacheFresh(cached.fetchedAt)) {
      return success(symbol, cached.candles, source, "hit", cached.fetchedAt);
    }
  }

  if (source === "twelvedata") {
    const endpoint = new URL("https://api.twelvedata.com/time_series");
    endpoint.searchParams.set("symbol", symbol);
    endpoint.searchParams.set("interval", "1day");
    endpoint.searchParams.set("outputsize", "5000");
    endpoint.searchParams.set("apikey", twelveDataKey as string);

    let response: Response;
    try {
      response = await fetch(endpoint, { cache: "no-store" });
    } catch {
      return NextResponse.json(
        { error: "Failed to connect to Twelve Data." },
        { status: 502 },
      );
    }

    if (!response.ok) {
      return NextResponse.json(
        { error: `Twelve Data returned HTTP ${response.status}.` },
        { status: 502 },
      );
    }

    let data: TwelveDataResponse;
    try {
      data = (await response.json()) as TwelveDataResponse;
    } catch {
      return NextResponse.json(
        { error: "Twelve Data returned invalid JSON." },
        { status: 502 },
      );
    }

    if (data.status === "error") {
      const message = data.message ?? "Twelve Data request failed.";
      return NextResponse.json(
        { error: message },
        { status: resolveTwelveDataErrorStatus(message) },
      );
    }

    if (!Array.isArray(data.values)) {
      return NextResponse.json(
        { error: "Twelve Data response did not include candle values." },
        { status: 502 },
      );
    }

    const candles = parseTwelveDataValues(data.values);
    if (candles.length === 0) {
      return NextResponse.json(
        { error: "No candle data available after parsing Twelve Data response." },
        { status: 502 },
      );
    }

    return cacheMissResponse(symbol, source, candles);
  }

  const endpoint = new URL("https://www.alphavantage.co/query");
  endpoint.searchParams.set("function", "TIME_SERIES_DAILY");
  endpoint.searchParams.set("symbol", symbol);
  endpoint.searchParams.set("outputsize", "compact");
  endpoint.searchParams.set("apikey", alphaVantageKey as string);

  let response: Response;
  try {
    response = await fetch(endpoint, { cache: "no-store" });
  } catch {
    return NextResponse.json(
      { error: "Failed to connect to Alpha Vantage." },
      { status: 502 },
    );
  }

  if (!response.ok) {
    return NextResponse.json(
      { error: `Alpha Vantage returned HTTP ${response.status}.` },
      { status: 502 },
    );
  }

  let data: AlphaResponse;
  try {
    data = (await response.json()) as AlphaResponse;
  } catch {
    return NextResponse.json(
      { error: "Alpha Vantage returned invalid JSON." },
      { status: 502 },
    );
  }

  if (data.Note) {
    return NextResponse.json(
      {
        error: "Alpha Vantage rate limit reached. Please wait and try again.",
        details: data.Note,
      },
      { status: 429 },
    );
  }

  if (data.Information) {
    return NextResponse.json(
      {
        error:
          "Alpha Vantage free keys only support compact (100 bars) and adjusted/full history is premium.",
        details: data.Information,
      },
      { status: 403 },
    );
  }

  if (data["Error Message"]) {
    return NextResponse.json(
      { error: "Symbol not found or invalid for this endpoint." },
      { status: 404 },
    );
  }

  const dailySeries = data["Time Series (Daily)"];
  if (!dailySeries) {
    return NextResponse.json(
      { error: "Daily series not found in Alpha Vantage response." },
      { status: 502 },
    );
  }

  const candles = parseAlphaSeries(dailySeries);
  if (candles.length === 0) {
    return NextResponse.json(
      { error: "No candle data available after parsing Alpha Vantage response." },
      { status: 502 },
    );
  }

  return cacheMissResponse(symbol, source, candles);
}
