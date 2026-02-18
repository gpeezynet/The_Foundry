import { NextRequest, NextResponse } from "next/server";

type SearchResult = {
  symbol: string;
  name?: string;
  exchange?: string;
  type?: string;
};

type TwelveDataSymbolItem = {
  symbol?: string;
  instrument_name?: string;
  exchange?: string;
  mic_code?: string;
  type?: string;
};

type TwelveDataSymbolSearchResponse = {
  status?: string;
  message?: string;
  data?: TwelveDataSymbolItem[];
};

const FALLBACK_RESULTS: SearchResult[] = [
  { symbol: "AAPL", name: "Apple Inc." },
  { symbol: "MSFT", name: "Microsoft Corporation" },
  { symbol: "TSLA", name: "Tesla, Inc." },
  { symbol: "SPY", name: "SPDR S&P 500 ETF Trust" },
  { symbol: "AMZN", name: "Amazon.com, Inc." },
  { symbol: "NVDA", name: "NVIDIA Corporation" },
  { symbol: "META", name: "Meta Platforms, Inc." },
  { symbol: "GOOG", name: "Alphabet Inc." },
  { symbol: "QQQ", name: "Invesco QQQ Trust" },
  { symbol: "DIA", name: "SPDR Dow Jones Industrial Average ETF Trust" },
];

function fallbackSearch(query: string): SearchResult[] {
  const q = query.trim().toUpperCase();
  if (!q) {
    return [];
  }
  return FALLBACK_RESULTS.filter((item) => {
    const haystack = `${item.symbol} ${item.name ?? ""}`.toUpperCase();
    return haystack.includes(q);
  }).slice(0, 10);
}

function normalizeTwelveDataResults(items: TwelveDataSymbolItem[]): SearchResult[] {
  const seen = new Set<string>();
  const normalized: SearchResult[] = [];

  for (const item of items) {
    const symbol = (item.symbol ?? "").trim().toUpperCase();
    if (!symbol || seen.has(symbol)) {
      continue;
    }

    seen.add(symbol);
    normalized.push({
      symbol,
      name: item.instrument_name?.trim() || undefined,
      exchange: item.exchange?.trim() || item.mic_code?.trim() || undefined,
      type: item.type?.trim() || undefined,
    });

    if (normalized.length >= 10) {
      break;
    }
  }

  return normalized;
}

export async function GET(request: NextRequest) {
  const q = request.nextUrl.searchParams.get("q")?.trim() ?? "";
  if (!q) {
    return NextResponse.json({ q, results: [] });
  }

  const key = process.env.TWELVEDATA_API_KEY;
  if (!key) {
    return NextResponse.json({ q, results: fallbackSearch(q) });
  }

  const endpoint = new URL("https://api.twelvedata.com/symbol_search");
  endpoint.searchParams.set("symbol", q);
  endpoint.searchParams.set("apikey", key);

  try {
    const response = await fetch(endpoint, { cache: "no-store" });
    if (!response.ok) {
      return NextResponse.json({ q, results: fallbackSearch(q) });
    }

    const data = (await response.json()) as TwelveDataSymbolSearchResponse;
    if (data.status === "error" || !Array.isArray(data.data)) {
      return NextResponse.json({ q, results: fallbackSearch(q) });
    }

    const results = normalizeTwelveDataResults(data.data);
    return NextResponse.json({
      q,
      results: results.length > 0 ? results : fallbackSearch(q),
    });
  } catch {
    return NextResponse.json({ q, results: fallbackSearch(q) });
  }
}
