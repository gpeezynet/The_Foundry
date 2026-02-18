import fs from "node:fs";
import path from "node:path";

type Candle = {
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
};

type CachedCandles = {
  candles: Candle[];
  fetchedAt: string;
};

const CACHE_DIR = path.join(process.cwd(), ".cache");

function ensureCacheDir(): void {
  if (!fs.existsSync(CACHE_DIR)) {
    fs.mkdirSync(CACHE_DIR, { recursive: true });
  }
}

function sanitizeSource(value: string): string {
  return value.trim().toLowerCase().replace(/[^a-z0-9._-]/g, "_");
}

function sanitizeSymbol(value: string): string {
  return value.trim().toUpperCase().replace(/[^A-Z0-9._-]/g, "_");
}

export function cacheKey(symbol: string, source: string): string {
  return `candles_${sanitizeSource(source)}_${sanitizeSymbol(symbol)}`;
}

function cacheFilePath(symbol: string, source: string): string {
  return path.join(CACHE_DIR, `${cacheKey(symbol, source)}.json`);
}

function isValidCandle(value: unknown): value is Candle {
  if (!value || typeof value !== "object") {
    return false;
  }

  const candle = value as Record<string, unknown>;
  return (
    typeof candle.time === "number" &&
    typeof candle.open === "number" &&
    typeof candle.high === "number" &&
    typeof candle.low === "number" &&
    typeof candle.close === "number" &&
    typeof candle.volume === "number"
  );
}

export function getCached(symbol: string, source: string): CachedCandles | null {
  try {
    ensureCacheDir();
    const filePath = cacheFilePath(symbol, source);
    if (!fs.existsSync(filePath)) {
      return null;
    }

    const raw = fs.readFileSync(filePath, "utf8");
    const parsed = JSON.parse(raw) as { candles?: unknown; fetchedAt?: unknown };

    if (!Array.isArray(parsed.candles) || typeof parsed.fetchedAt !== "string") {
      return null;
    }

    const candles = parsed.candles.filter(isValidCandle);
    if (candles.length !== parsed.candles.length || candles.length === 0) {
      return null;
    }

    return { candles, fetchedAt: parsed.fetchedAt };
  } catch {
    return null;
  }
}

export function setCached(symbol: string, source: string, candles: Candle[]): void {
  try {
    ensureCacheDir();
    const filePath = cacheFilePath(symbol, source);
    const payload: CachedCandles = {
      candles,
      fetchedAt: new Date().toISOString(),
    };
    fs.writeFileSync(filePath, JSON.stringify(payload), "utf8");
  } catch {
    // Best-effort cache only.
  }
}
