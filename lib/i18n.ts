/**
 * Translation architecture.
 *
 * English is the reviewed source locale. Kiswahili strings are provided for
 * navigation and the shared shell so a locale switch can be added without
 * restructuring components. The switch is intentionally not exposed yet:
 * data-heavy pages contain provenance and safety wording that needs a
 * reviewed translation before it can be shown as Kiswahili.
 */

export const locales = ["en", "sw"] as const;
export type Locale = (typeof locales)[number];
export const defaultLocale: Locale = "en";

const en = {
  "nav.overview": "Overview",
  "nav.weather": "Weather",
  "nav.forecasts": "Forecasts",
  "nav.map": "Interactive Map",
  "nav.rainfall": "Rainfall",
  "nav.temperature": "Temperature",
  "nav.history": "Climate History",
  "nav.drought": "Drought",
  "nav.agriculture": "Agriculture",
  "nav.environment": "Environment",
  "nav.flood": "Flood and Heavy Rainfall Monitoring",
  "nav.risk": "Climate Risk",
  "nav.warnings": "Early Warnings",
  "nav.reports": "Reports",
  "nav.data": "Data and Methodology",
  "nav.about": "About NCI",
  "shell.location": "Location",
  "shell.dataThrough": "Observations through",
  "shell.skip": "Skip to content",
} as const;

const sw: Record<keyof typeof en, string> = {
  "nav.overview": "Muhtasari",
  "nav.weather": "Hali ya Hewa",
  "nav.forecasts": "Utabiri",
  "nav.map": "Ramani Mwingiliano",
  "nav.rainfall": "Mvua",
  "nav.temperature": "Joto",
  "nav.history": "Historia ya Tabianchi",
  "nav.drought": "Ukame",
  "nav.agriculture": "Kilimo",
  "nav.environment": "Mazingira",
  "nav.flood": "Ufuatiliaji wa Mafuriko na Mvua Kubwa",
  "nav.risk": "Hatari za Tabianchi",
  "nav.warnings": "Maonyo ya Mapema",
  "nav.reports": "Ripoti",
  "nav.data": "Data na Mbinu",
  "nav.about": "Kuhusu NCI",
  "shell.location": "Mahali",
  "shell.dataThrough": "Uchunguzi hadi",
  "shell.skip": "Ruka hadi maudhui",
};

export type MessageKey = keyof typeof en;
const dictionaries: Record<Locale, Record<MessageKey, string>> = { en, sw };

export function t(locale: Locale, key: MessageKey): string {
  return dictionaries[locale][key] ?? en[key];
}

/** Locale-aware date formatting hook for a future page-level locale switch. */
export function intlLocale(locale: Locale): string {
  return locale === "sw" ? "sw-KE" : "en-GB";
}
