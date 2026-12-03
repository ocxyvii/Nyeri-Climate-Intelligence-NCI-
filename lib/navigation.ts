/**
 * Navigation is capability-driven: every entry points at a page that exists
 * and reads a real service. A capability that is registered but unimplemented
 * is described inside its workspace, not added here as a dead link.
 */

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
    label: "Observe",
    items: [
      { href: "/", label: "Overview", description: "Current stored conditions and data freshness" },
      { href: "/forecast", label: "Live forecast", description: "Model forecast and provider data freshness" },
      { href: "/insights", label: "Insights", description: "Evidence-based findings with method and confidence" },
      { href: "/alerts", label: "Alert centre", description: "Official warnings, NCI alerts and predictive signals" },
      { href: "/notifications", label: "Notifications", description: "Delivery channels, subscriptions and rate limits" },
      { href: "/map", label: "Climate map", description: "Verified boundaries and available layers" },
      { href: "/search", label: "Find a place", description: "Search constituencies, sub-counties and wards" },
      { href: "/rainfall", label: "Rainfall", description: "Monthly, seasonal and annual rainfall" },
      { href: "/temperature", label: "Temperature", description: "Mean, minimum, maximum and extremes" },
      { href: "/drought", label: "Drought", description: "SPI monitoring and persistence" },
      { href: "/agriculture", label: "Agriculture", description: "Seasonal rainfall and dry spells" },
      { href: "/environment", label: "Environment", description: "Vegetation, soil and elevation status" },
    ],
  },
  {
    label: "Decide",
    items: [
      { href: "/warnings", label: "Early warnings", description: "Official feed status and reviewed NCI alerts" },
      { href: "/risk", label: "Climate risk", description: "Hazard registry, exposure and vulnerability" },
      { href: "/predictions", label: "Predictive intelligence", description: "Evaluated models and their limits" },
      { href: "/institutional", label: "Institutional workspace", description: "Cross-site comparison and trend evidence" },
    ],
  },
  {
    label: "Operate",
    items: [
      {
        href: "/admin",
        label: "Administration",
        description: "Restricted operational, governance and audit workspace",
      },
    ],
  },
  {
    label: "Evidence",
    items: [
      { href: "/reports", label: "Reports & exports", description: "Printable briefs and CSV/GeoJSON downloads" },
      { href: "/data", label: "Data & methods", description: "Sources, indicators, coverage and quality" },
      { href: "/methodology", label: "Methodology", description: "How NCI produces and verifies its intelligence" },
      { href: "/analytics", label: "Advanced analytics", description: "Full indicator explorer and series queries" },
      { href: "/about", label: "About NCI", description: "Purpose, sourcing and limitations" },
    ],
  },
];

export const flatNavigation = navigation.flatMap((group) =>
  group.items.map((item) => ({ ...item, group: group.label })),
);
