/**
 * Server-side validation for editable platform settings.
 *
 * A safety invariant is not made editable just because it is stored in the same
 * table. These keys restate database and workflow guarantees, and the
 * validators refuse a value that would weaken them.
 */

export const EDITABLE_KEYS = new Set([
  "alerts.require_human_approval",
  "models.allow_automatic_promotion",
  "datasets.allow_public_by_default",
  "retention.policy",
  "data.freshness_thresholds",
  "data.enabled_products",
  "data.geographic_coverage",
  "notifications.default_preferences",
  "alerts.review_requirements",
  "analytics.approved_settings",
]);

const PRODUCTS = new Set(["open-meteo-forecast", "nasa-power-daily"]);
const CHANNELS = new Set(["in_app", "email", "sms", "whatsapp"]);
const SEVERITIES = new Set(["information", "advisory", "watch", "warning"]);

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return Boolean(value) && typeof value === "object" && !Array.isArray(value);
}

function numberInRange(value: unknown, min: number, max: number): boolean {
  return typeof value === "number" && Number.isFinite(value) && value >= min && value <= max;
}

export function validateSetting(key: string, value: unknown): string | null {
  if (!EDITABLE_KEYS.has(key)) {
    return "This setting is not editable through the administration API.";
  }

  switch (key) {
    case "alerts.require_human_approval":
      return value === true ? null : "Human approval is a safety invariant and cannot be disabled.";
    case "models.allow_automatic_promotion":
      return value === false ? null : "Automatic model promotion is never allowed.";
    case "datasets.allow_public_by_default":
      return value === false ? null : "Public-by-default datasets are never allowed.";
    case "retention.policy":
      return typeof value === "string" && value.trim().length > 0 && value.length <= 120
        ? null
        : "retention.policy must be a short decision label.";
    case "data.freshness_thresholds": {
      if (!isPlainObject(value)) return "Freshness thresholds must be an object.";
      const keys = [
        "forecast_recent_minutes",
        "forecast_delayed_minutes",
        "forecast_stale_minutes",
        "observation_recent_minutes",
        "observation_stale_minutes",
      ];
      for (const field of keys) {
        if (!numberInRange(value[field], 5, 100_000)) {
          return `${field} must be a number of minutes between 5 and 100000.`;
        }
      }
      if (
        Number(value.forecast_recent_minutes) >= Number(value.forecast_delayed_minutes) ||
        Number(value.forecast_delayed_minutes) >= Number(value.forecast_stale_minutes)
      ) {
        return "Forecast bands must increase: recent < delayed < stale.";
      }
      return null;
    }
    case "data.enabled_products": {
      if (!Array.isArray(value) || value.length === 0) {
        return "Enable at least one provider product.";
      }
      for (const product of value) {
        if (typeof product !== "string" || !PRODUCTS.has(product)) {
          return `Unknown provider product: ${String(product)}.`;
        }
      }
      return new Set(value).size === value.length ? null : "A product may appear only once.";
    }
    case "data.geographic_coverage": {
      if (!isPlainObject(value)) return "Geographic coverage must be an object.";
      if (typeof value.county_code !== "string" || !/^[0-9]{3}$/.test(value.county_code)) {
        return "county_code must be the three-digit official code (Nyeri = 019).";
      }
      if (value.level !== "constituency" && value.level !== "ward") {
        return "level must be constituency or ward.";
      }
      if (!numberInRange(value.units, 1, 1000)) return "units must be a positive count.";
      return null;
    }
    case "notifications.default_preferences": {
      if (!isPlainObject(value)) return "Notification defaults must be an object.";
      if (!Array.isArray(value.channels) || value.channels.length === 0) {
        return "At least one default channel is required.";
      }
      for (const channel of value.channels) {
        if (typeof channel !== "string" || !CHANNELS.has(channel)) {
          return `Unknown channel: ${String(channel)}.`;
        }
      }
      if (typeof value.minimum_severity !== "string" || !SEVERITIES.has(value.minimum_severity)) {
        return "minimum_severity is not a known alert severity.";
      }
      if (typeof value.quiet_hours !== "string" || !/^[0-2][0-9]:[0-5][0-9]-[0-2][0-9]:[0-5][0-9]$/.test(value.quiet_hours)) {
        return "quiet_hours must look like 22:00-06:00.";
      }
      return null;
    }
    case "alerts.review_requirements": {
      if (!isPlainObject(value)) return "Review requirements must be an object.";
      if (value.require_reviewer !== true || value.require_approver !== true) {
        return "A reviewer and an approver are required for every NCI alert.";
      }
      if (value.reviewer_may_publish !== false) {
        return "A reviewer may not publish; separation of duties is a safety invariant.";
      }
      if (value.experimental_publication !== "reviewed_only") {
        return "Experimental signals may only be published after review.";
      }
      if (value.official_warning_verification !== true) {
        return "An official warning must be verified before it is displayed.";
      }
      return null;
    }
    case "analytics.approved_settings": {
      if (!isPlainObject(value)) return "Analytical settings must be an object.";
      if (typeof value.baseline_key !== "string" || value.baseline_key.length > 64) {
        return "baseline_key must be a short stored baseline identifier.";
      }
      if (!numberInRange(value.minimum_completeness_pct, 0, 100)) {
        return "minimum_completeness_pct must be between 0 and 100.";
      }
      if (!Array.isArray(value.spi_scales) || value.spi_scales.length === 0) {
        return "spi_scales must list at least one scale.";
      }
      for (const scale of value.spi_scales) {
        if (![3, 6, 9, 12, 24].includes(scale)) return "SPI scales are limited to 3, 6, 9, 12 or 24 months.";
      }
      return null;
    }
    default:
      return "This setting is not editable through the administration API.";
  }
}

export const SETTING_LABELS: Record<string, string> = {
  "alerts.require_human_approval": "Human approval required",
  "models.allow_automatic_promotion": "Allow automatic model promotion",
  "datasets.allow_public_by_default": "Datasets public by default",
  "retention.policy": "Retention policy",
  "data.freshness_thresholds": "Data freshness thresholds",
  "data.enabled_products": "Enabled data products",
  "data.geographic_coverage": "Geographic coverage",
  "notifications.default_preferences": "Notification defaults",
  "alerts.review_requirements": "Alert review requirements",
  "analytics.approved_settings": "Approved analytical settings",
};
