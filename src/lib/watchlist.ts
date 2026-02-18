const WATCHLIST_KEY = "ltc_watchlist";
const WATCHLIST_MAX_ITEMS = 25;
const SYMBOL_PATTERN = /^[A-Z0-9.\-]{1,15}$/;

function canUseStorage(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

function normalizeSymbol(symbol: string): string {
  return symbol.trim().toUpperCase();
}

function sanitizeWatchlist(symbols: string[]): string[] {
  const deduped: string[] = [];
  const seen = new Set<string>();

  for (const raw of symbols) {
    const symbol = normalizeSymbol(raw);
    if (!symbol || !SYMBOL_PATTERN.test(symbol) || seen.has(symbol)) {
      continue;
    }
    deduped.push(symbol);
    seen.add(symbol);

    if (deduped.length >= WATCHLIST_MAX_ITEMS) {
      break;
    }
  }

  return deduped;
}

function readWatchlist(): string[] {
  if (!canUseStorage()) {
    return [];
  }

  try {
    const raw = window.localStorage.getItem(WATCHLIST_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return sanitizeWatchlist(parsed.map((item) => String(item)));
  } catch {
    return [];
  }
}

function writeWatchlist(symbols: string[]): void {
  if (!canUseStorage()) {
    return;
  }

  const cleaned = sanitizeWatchlist(symbols);

  try {
    window.localStorage.setItem(WATCHLIST_KEY, JSON.stringify(cleaned));
  } catch {
    // Ignore storage quota/permissions errors and return best-effort state.
  }
}

export function getWatchlist(): string[] {
  return readWatchlist();
}

export function addToWatchlist(symbol: string): string[] {
  const normalized = normalizeSymbol(symbol);
  const existing = readWatchlist();

  if (!normalized || !SYMBOL_PATTERN.test(normalized)) {
    return existing;
  }

  const next = sanitizeWatchlist([normalized, ...existing]);
  writeWatchlist(next);
  return next;
}

export function removeFromWatchlist(symbol: string): string[] {
  const normalized = normalizeSymbol(symbol);
  const next = readWatchlist().filter((item) => item !== normalized);
  writeWatchlist(next);
  return next;
}
