import type { Messages } from "../i18n/locales/en";
import type { FactKind, FactName, FactValue } from "./types";

const LAKH = 100_000;
const CRORE = 10_000_000;

function trimNumber(value: number): string {
  return Number(value.toFixed(2)).toString();
}

export function formatInr(amount: number, t: Messages): string {
  if (amount >= CRORE) return `₹${trimNumber(amount / CRORE)} ${t.units.crore}`;
  if (amount >= LAKH) return `₹${trimNumber(amount / LAKH)} ${t.units.lakh}`;
  return `₹${amount.toLocaleString("en-IN")}`;
}

const LTR_ISOLATE = "\u2066";
const POP_ISOLATE = "\u2069";

export function formatHsn(code: string): string {
  const grouped = code.length > 4 ? `${code.slice(0, 4)} ${code.slice(4)}` : code;
  return `${LTR_ISOLATE}${grouped}${POP_ISOLATE}`;
}

export function choiceLabel(value: string, t: Messages): string {
  return (t.choices as Record<string, string>)[value] ?? value.replace(/_/g, " ");
}

export function factLabel(name: FactName, t: Messages): string {
  return t.facts[name];
}

export function formatValue(kind: FactKind, value: FactValue, t: Messages): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? t.units.yes : t.units.no;
  if (Array.isArray(value)) return value.join(", ");
  switch (kind) {
    case "money":
      return typeof value === "number" ? formatInr(value, t) : String(value);
    case "percentage":
      return `${value}%`;
    case "choice":
      return choiceLabel(String(value), t);
    case "hsn":
      return formatHsn(String(value));
    default:
      return String(value);
  }
}

export function formatDate(iso: string, locale: string): string {
  const date = new Date(iso.length === 10 ? `${iso}T00:00:00` : iso);
  if (Number.isNaN(date.getTime())) return iso;
  try {
    return new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", year: "numeric" }).format(date);
  } catch {
    return date.toISOString().slice(0, 10);
  }
}

export function toRupees(amount: number, unit: "rupees" | "lakh" | "crore"): number {
  const multiplier = unit === "crore" ? CRORE : unit === "lakh" ? LAKH : 1;
  return Math.round(amount * multiplier);
}
