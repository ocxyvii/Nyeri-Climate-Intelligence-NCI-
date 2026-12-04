/** Shared formatting. All local times are Africa/Nairobi, source values keep their provenance. */

const NAIROBI = "Africa/Nairobi";

export function formatNumber(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("en-GB", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
}

export function formatCompact(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return value.toLocaleString("en-GB", { maximumFractionDigits: 0 });
}

export function signed(value: number | null | undefined, digits = 1, unit = ""): string {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  const prefix = value > 0 ? "+" : "";
  return `${prefix}${formatNumber(value, digits)}${unit ? ` ${unit}` : ""}`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: NAIROBI,
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(date);
}

export function formatTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: NAIROBI,
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

export function formatDayName(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", { timeZone: NAIROBI, weekday: "short", day: "2-digit", month: "short" }).format(date);
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: NAIROBI,
    day: "2-digit",
    month: "short",
    year: "numeric",
  }).format(date);
}

export function daysSince(iso: string | null | undefined, today = new Date("2026-11-29T00:00:00Z")): number | null {
  if (!iso) return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return Math.round((today.getTime() - date.getTime()) / 86_400_000);
}

/** Display name for an analytical monitoring point, which is a constituency. */
export function siteDisplayName(value: string): string {
  return value === "Mukurweni" ? "Mukurwe-ini" : value;
}

export function seasonSortValue(periodLabel: string): number {
  const [year, season] = periodLabel.split("-");
  return Number(year) * 2 + (season === "OND" ? 1 : 0);
}

export function titleCase(value: string): string {
  return value
    .replaceAll("_", " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

const UNIT_LABELS: Record<string, string> = {
  degC: "°C",
  mm: "mm",
  "mm per wet day": "mm/wet day",
  "mm/year": "mm/yr",
  "degC/year": "°C/yr",
  "m3 m-3": "m³/m³",
};

export function unitLabel(unit: string | null | undefined): string {
  if (!unit) return "";
  return UNIT_LABELS[unit] ?? unit;
}

export function percent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined) return "—";
  return `${formatNumber(value, digits)}%`;
}
