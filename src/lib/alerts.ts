export type AlertDirection = "above" | "below";

export type Alert = {
  id: string;
  symbol: string;
  direction: AlertDirection;
  target: number;
  isActive: boolean;
  createdAt: string;
  lastCheckedAt?: string;
  triggeredAt?: string;
  lastClose?: number;
};

const ALERTS_KEY = "ltc_alerts";
const ALERTS_MAX_ITEMS = 25;
const SYMBOL_PATTERN = /^[A-Z0-9.\-]{1,15}$/;

function canUseStorage(): boolean {
  return typeof window !== "undefined" && typeof window.localStorage !== "undefined";
}

function normalizeSymbol(symbol: string): string {
  return symbol.trim().toUpperCase();
}

function sanitizeAlert(value: unknown): Alert | null {
  if (!value || typeof value !== "object") {
    return null;
  }

  const alert = value as Partial<Alert>;
  const id = typeof alert.id === "string" ? alert.id.trim() : "";
  const symbol = normalizeSymbol(typeof alert.symbol === "string" ? alert.symbol : "");
  const direction = alert.direction === "above" || alert.direction === "below" ? alert.direction : null;
  const target = typeof alert.target === "number" ? alert.target : Number.NaN;
  const createdAt = typeof alert.createdAt === "string" ? alert.createdAt : "";

  if (!id || !SYMBOL_PATTERN.test(symbol) || !direction || !Number.isFinite(target) || !createdAt) {
    return null;
  }

  const sanitized: Alert = {
    id,
    symbol,
    direction,
    target,
    isActive: Boolean(alert.isActive),
    createdAt,
  };

  if (typeof alert.lastCheckedAt === "string") {
    sanitized.lastCheckedAt = alert.lastCheckedAt;
  }
  if (typeof alert.triggeredAt === "string") {
    sanitized.triggeredAt = alert.triggeredAt;
  }
  if (typeof alert.lastClose === "number" && Number.isFinite(alert.lastClose)) {
    sanitized.lastClose = alert.lastClose;
  }

  return sanitized;
}

function sanitizeAlerts(alerts: Alert[]): Alert[] {
  const deduped: Alert[] = [];
  const seen = new Set<string>();

  for (const alert of alerts) {
    const sanitized = sanitizeAlert(alert);
    if (!sanitized || seen.has(sanitized.id)) {
      continue;
    }
    deduped.push(sanitized);
    seen.add(sanitized.id);

    if (deduped.length >= ALERTS_MAX_ITEMS) {
      break;
    }
  }

  return deduped;
}

function readAlerts(): Alert[] {
  if (!canUseStorage()) {
    return [];
  }

  try {
    const raw = window.localStorage.getItem(ALERTS_KEY);
    if (!raw) {
      return [];
    }
    const parsed = JSON.parse(raw);
    if (!Array.isArray(parsed)) {
      return [];
    }
    return sanitizeAlerts(parsed as Alert[]);
  } catch {
    return [];
  }
}

function writeAlerts(alerts: Alert[]): void {
  if (!canUseStorage()) {
    return;
  }

  try {
    window.localStorage.setItem(ALERTS_KEY, JSON.stringify(sanitizeAlerts(alerts)));
  } catch {
    // Ignore storage errors and keep best-effort behavior.
  }
}

export function getAlerts(): Alert[] {
  return readAlerts();
}

export function upsertAlert(alert: Alert): Alert[] {
  const sanitized = sanitizeAlert(alert);
  const existing = readAlerts();

  if (!sanitized) {
    return existing;
  }

  const index = existing.findIndex((item) => item.id === sanitized.id);
  let next: Alert[];

  if (index === -1) {
    next = [sanitized, ...existing];
  } else {
    next = [...existing];
    next[index] = sanitized;
  }

  next = sanitizeAlerts(next);
  writeAlerts(next);
  return next;
}

export function removeAlert(id: string): Alert[] {
  const targetId = id.trim();
  const next = readAlerts().filter((alert) => alert.id !== targetId);
  writeAlerts(next);
  return next;
}

export function toggleAlert(id: string): Alert[] {
  const targetId = id.trim();
  const next = readAlerts().map((alert) =>
    alert.id === targetId ? { ...alert, isActive: !alert.isActive } : alert,
  );
  writeAlerts(next);
  return next;
}

export function markTriggered(
  id: string,
  payload: { triggeredAt: string; lastCheckedAt: string; lastClose: number },
): Alert[] {
  const targetId = id.trim();
  const next = readAlerts().map((alert) =>
    alert.id === targetId
      ? {
          ...alert,
          isActive: false,
          triggeredAt: payload.triggeredAt,
          lastCheckedAt: payload.lastCheckedAt,
          lastClose: payload.lastClose,
        }
      : alert,
  );
  writeAlerts(next);
  return next;
}
