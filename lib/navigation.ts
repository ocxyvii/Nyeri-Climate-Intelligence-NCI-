/**
 * Public navigation. The sixteen entries below are the product surface asked
 * for by the public experience. Additional operator, research and account
 * workspaces remain reachable from the secondary links and the footer; they
 * are not mixed into the public primary navigation.
 */

import { t } from "@/lib/i18n";

export type NavItem = {
  href: string;
  label: string;
  description: string;
  badge?: string;
};

export type NavGroup = {
  label: string;
  items: NavItem[];
};

export const navigation: NavGroup[] = [
  {
    label: "Now",
    items: [
      { href: "/", label: t("en", "nav.overview"), description: "What the record shows now, and how fresh it is" },
      { href: "/weather", label: t("en", "nav.weather"), description: "Current model conditions, hourly and daily detail" },
      { href: "/forecast", label: t("en", "nav.forecasts"), description: "Short-range model outlook and model disagreement" },
      { href: "/map", label: t("en", "nav.map"), description: "Explore verified boundaries and monitoring points" },
    ],
  },
  {
    label: "Climate record",
    items: [
      { href: "/rainfall", label: t("en", "nav.rainfall"), description: "Recent, monthly, seasonal and annual rainfall" },
      { href: "/temperature", label: t("en", "nav.temperature"), description: "Mean, minimum, maximum and anomalies" },
      { href: "/history", label: t("en", "nav.history"), description: "Long-term records, seasons and trend evidence" },
      { href: "/drought", label: t("en", "nav.drought"), description: "SPI monitoring, persistence and limitations" },
    ],
  },
  {
    label: "Sectors and hazards",
    items: [
      { href: "/agriculture", label: t("en", "nav.agriculture"), description: "Field guidance, dry runs and seasonal rainfall evidence" },
      { href: "/environment", label: t("en", "nav.environment"), description: "Vegetation, soil and terrain availability" },
      { href: "/flood", label: t("en", "nav.flood"), description: "Heavy-rain monitoring without a flood model" },
      { href: "/risk", label: t("en", "nav.risk"), description: "Hazard, exposure and vulnerability evidence" },
    ],
  },
  {
    label: "Act",
    items: [
      { href: "/warnings", label: t("en", "nav.warnings"), description: "Official feed status and reviewed NCI alerts" },
      { href: "/reports", label: t("en", "nav.reports"), description: "Daily, weekly, agricultural and monitoring briefs" },
    ],
  },
  {
    label: "Reference",
    items: [
      { href: "/data", label: t("en", "nav.data"), description: "Sources, coverage, quality and method" },
      { href: "/about", label: t("en", "nav.about"), description: "Purpose, authority and limitations" },
    ],
  },
];

/** Workspaces that remain available but are not part of the public 16. */
export const secondaryNavigation: NavItem[] = [
  { href: "/crops", label: "Crop requirements", description: "Sourced crop profiles and distribution limits" },
  { href: "/insights", label: "Insights", description: "Rule-based findings with confidence" },
  { href: "/alerts", label: "Alert centre", description: "All alert states and review records" },
  { href: "/notifications", label: "Notifications", description: "Delivery channels and subscriptions" },
  { href: "/predictions", label: "Predictive intelligence", description: "Experimental models and evaluation" },
  { href: "/institutional", label: "Institutional workspace", description: "Cross-site comparison" },
  { href: "/analytics", label: "Analytics explorer", description: "Full indicator and series queries" },
  { href: "/search", label: "Find a place", description: "Search the verified geographic register" },
  { href: "/methodology", label: "Methodology", description: "How NCI produces and verifies intelligence" },
];

export const flatNavigation = navigation.flatMap((group) =>
  group.items.map((item) => ({ ...item, group: group.label })),
);
