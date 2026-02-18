import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";

type Candle = {
  close: number;
};

type CandleApiSuccess = {
  symbol: string;
  candles: Candle[];
  source: "twelvedata" | "alphavantage";
  cache: "hit" | "miss";
  fetchedAt: string;
};

type CheckResult = {
  symbol: string;
  lastClose: number;
  prevClose: number;
  fetchedAt: string;
  source: "twelvedata" | "alphavantage";
  cache: "hit" | "miss";
};

const SYMBOL_PATTERN = /^[A-Z0-9.\-]{1,15}$/;

function normalizeSymbols(value: unknown): string[] {
  if (!Array.isArray(value)) {
    return [];
  }

  const unique: string[] = [];
  const seen = new Set<string>();

  for (const raw of value) {
    const symbol = String(raw ?? "").trim().toUpperCase();
    if (!SYMBOL_PATTERN.test(symbol) || seen.has(symbol)) {
      continue;
    }
    unique.push(symbol);
    seen.add(symbol);
    if (unique.length >= 50) {
      break;
    }
  }

  return unique;
}

async function fetchCandleSnapshot(origin: string, symbol: string): Promise<CheckResult | null> {
  const url = new URL("/api/candles", origin);
  url.searchParams.set("symbol", symbol);

  const response = await fetch(url, { method: "GET", cache: "no-store" });
  if (!response.ok) {
    return null;
  }

  const payload = (await response.json()) as CandleApiSuccess;
  if (!Array.isArray(payload.candles) || payload.candles.length === 0) {
    return null;
  }

  const lastClose = payload.candles[payload.candles.length - 1].close;
  const prevClose =
    payload.candles.length > 1 ? payload.candles[payload.candles.length - 2].close : lastClose;

  return {
    symbol,
    lastClose,
    prevClose,
    fetchedAt: payload.fetchedAt,
    source: payload.source,
    cache: payload.cache,
  };
}

export async function POST(request: NextRequest) {
  let body: { symbols?: unknown };
  try {
    body = (await request.json()) as { symbols?: unknown };
  } catch {
    return NextResponse.json({ error: "Invalid JSON body." }, { status: 400 });
  }

  const symbols = normalizeSymbols(body.symbols);
  if (symbols.length === 0) {
    return NextResponse.json({ results: [] });
  }

  const origin = request.nextUrl.origin;
  const snapshots = await Promise.all(
    symbols.map(async (symbol) => {
      try {
        return await fetchCandleSnapshot(origin, symbol);
      } catch {
        return null;
      }
    }),
  );

  const results = snapshots.filter((item): item is CheckResult => item !== null);
  return NextResponse.json({ results });
}
