/**
 * Deterministic field guidance built only from values NCI actually holds.
 *
 * This is not a crop model and not an official advisory. Every item carries
 * its evidence, validity window and the limitation that prevents a stronger
 * claim. Crop-specific advice is deliberately absent because NCI holds no
 * ward crop stage, variety, area or validated local threshold.
 */

import { formatDateTime, formatNumber, signed } from "@/lib/format";
import type { ForecastResponse } from "@/lib/live";

export type GuidanceStatus = "act" | "watch" | "normal" | "unavailable";

export type GuidanceItem = {
  id: string;
  question: string;
  status: GuidanceStatus;
  answer: string;
  action?: string;
  evidence: string[];
  validity: string;
  limitations: string[];
  source: string;
};

export type GuidanceInput = {
  site: string;
  forecast: ForecastResponse | null;
  monthly: { period_label: string; value: number } | null;
  anomaly: { value: number | null; detail?: Record<string, unknown> } | null;
  spi: { period_label: string; value: number | null } | null;
  latestSeason: { season: string; year: number; total_mm: number; departure_pct: number | null } | null;
};

const numberOrNull = (value: unknown): number | null =>
  typeof value === "number" && Number.isFinite(value) ? value : null;

function maxConsecutive(values: number[], predicate: (value: number) => boolean): number {
  let best = 0;
  let run = 0;
  for (const value of values) {
    if (predicate(value)) {
      run += 1;
      best = Math.max(best, run);
    } else {
      run = 0;
    }
  }
  return best;
}

export function buildFieldGuidance({
  site,
  forecast,
  monthly,
  anomaly,
  spi,
  latestSeason,
}: GuidanceInput): GuidanceItem[] {
  const items: GuidanceItem[] = [];
  const daily = forecast?.daily.days ?? [];
  const hourly = forecast?.hourly;
  const dailyRain = daily.map((day) => Number(day.precipitation_sum ?? 0));
  const rain7 = dailyRain.reduce((sum, value) => sum + value, 0);
  const wetDays7 = dailyRain.filter((value) => value >= 1).length;
  const dryDays7 = dailyRain.filter((value) => value < 1).length;
  const dryRun7 = maxConsecutive(dailyRain, (value) => value < 1);
  const rain24 = (hourly?.variables["precipitation"]?.values ?? [])
    .slice(0, 24)
    .reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const rain72 = (hourly?.variables["precipitation"]?.values ?? [])
    .slice(0, 72)
    .reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const peakHourly = hourly
    ? Math.max(0, ...(hourly.variables["precipitation"]?.values ?? []).slice(0, 72).map((value) => value ?? 0))
    : null;
  const soilValues = (hourly?.variables["soil_moisture_0_to_10cm"]?.values ?? []).filter(
    (value): value is number => value !== null && Number.isFinite(value),
  );
  const soilStart = soilValues[0] ?? null;
  const soilEnd = soilValues[soilValues.length - 1] ?? null;
  const soilChange = soilStart !== null && soilEnd !== null ? soilEnd - soilStart : null;
  const et0Values = hourly?.variables["et0_fao_evapotranspiration"]?.values ?? [];
  const et0_72 = et0Values.slice(0, 72).reduce<number>((sum, value) => sum + (value ?? 0), 0);
  const runValidity = forecast
    ? `Model run issued ${formatDateTime(forecast.run.generated_at)}; valid to ${formatDateTime(forecast.run.valid_to)}.`
    : "No current forecast run is stored.";
  const runLimitations = forecast
    ? [
        `Model output on a ${forecast.spatial_resolution} grid, not a farm measurement.`,
        forecast.freshness.state === "stale"
          ? `The run is stale (${forecast.freshness.label.toLowerCase()}); use it as context, not a current nowcast.`
          : `Freshness at page build: ${forecast.freshness.label.toLowerCase()}.`,
        "A seven-day forecast is not a seasonal outlook and carries no official warning status.",
      ]
    : ["No forecast run returned by the live service."];

  const percentDeparture = numberOrNull(anomaly?.detail?.percent_departure);
  const anomalyCategory = typeof anomaly?.detail?.category === "string" ? anomaly.detail.category : null;
  const spiValue = spi?.value ?? null;
  const climateIsDry = (percentDeparture !== null && percentDeparture <= -20) || (spiValue !== null && spiValue <= -1);
  const climateIsVeryDry = (percentDeparture !== null && percentDeparture <= -40) || (spiValue !== null && spiValue <= -1.5);
  const climateIsWet = (percentDeparture !== null && percentDeparture >= 20) || (spiValue !== null && spiValue >= 1);

  items.push({
    id: "recent-rainfall",
    question: "How much rain has been recorded recently?",
    status: monthly ? "normal" : "unavailable",
    answer: monthly
      ? `${monthly.period_label} recorded ${formatNumber(monthly.value)} mm at the ${site} monitoring point.${
          percentDeparture !== null
            ? ` That was ${signed(percentDeparture, 1, "%")} against the 1991–2020 baseline${anomalyCategory ? ` (${anomalyCategory})` : ""}.`
            : ""
        }`
      : "No stored monthly rainfall value is available for this point.",
    action: monthly
      ? "Use the latest month as context. It is not a report of the last seven days, because no recent daily observation series is stored."
      : undefined,
    evidence: monthly
      ? [
          `Latest stored month: ${monthly.period_label}.`,
          anomaly?.value !== null && anomaly?.value !== undefined
            ? `Monthly anomaly: ${signed(anomaly.value, 1, " mm")}.`
            : "No separate monthly anomaly value is stored.",
          latestSeason
            ? `Latest stored season: ${latestSeason.season} ${latestSeason.year}, ${formatNumber(latestSeason.total_mm)} mm${
                latestSeason.departure_pct !== null ? ` (${signed(latestSeason.departure_pct, 1, "%")} vs baseline)` : " (no departure stored)"
              }.`
            : "No seasonal total is stored.",
        ]
      : ["The analytics service returned no monthly rainfall value."],
    validity: monthly ? `Stored monthly period ${monthly.period_label}; not a current-week observation.` : "Unavailable.",
    limitations: [
      "NASA POWER is reanalysis on a MERRA-2 grid cell, not a rain gauge at the farm.",
      "The latest complete month is not the same as recent daily rainfall; no near-real-time daily series is stored.",
    ],
    source: "NASA POWER reanalysis via NCI analytics",
  });

  if (forecast && daily.length > 0) {
    items.push({
      id: "expected-rainfall",
      question: "What rainfall is expected in the coming week?",
      status: rain7 >= 20 ? "act" : rain7 <= 2 ? "watch" : "normal",
      answer: `The forecast gives ${formatNumber(rain24, 1)} mm in the next 24 hours, ${formatNumber(rain72, 1)} mm in 72 hours and ${formatNumber(rain7, 1)} mm over seven days. ${wetDays7} of the next seven days have at least 1 mm.`,
      action:
        rain7 >= 20
          ? "Expect wet field conditions and plan harvest, spraying and transport around the rainy days."
          : rain7 <= 2
            ? "Little rain is forecast. Treat this as a short-range signal, not a drought declaration."
            : "Mixed conditions are forecast; check the daily table before fixing field work.",
      evidence: [
        `72-hour total: ${formatNumber(rain72, 1)} mm; peak hourly value: ${peakHourly === null ? "—" : `${formatNumber(peakHourly, 1)} mm`}.`,
        `Seven-day total: ${formatNumber(rain7, 1)} mm across ${daily.length} forecast days.`,
        `Forecast evapotranspiration over 72 hours: ${formatNumber(et0_72, 1)} mm.`,
      ],
      validity: runValidity,
      limitations: runLimitations,
      source: `${forecast.provider} · ${forecast.model}`,
    });

    items.push({
      id: "dry-spell",
      question: "Is an extended dry spell developing?",
      status: dryRun7 >= 5 ? "watch" : "normal",
      answer:
        dryRun7 >= 5
          ? `${dryRun7} consecutive forecast days have less than 1 mm, and ${dryDays7} of seven days are below that threshold. This is a short dry run in the forecast, not an established agricultural drought.`
          : `The longest forecast run below 1 mm is ${dryRun7} day(s); ${dryDays7} of seven days are below 1 mm. No extended rain-free run is indicated in this run.`,
      action:
        dryRun7 >= 5
          ? "Check soil moisture by hand and protect seedlings or recently planted fields; confirm conditions with an extension officer before changing planting plans."
          : undefined,
      evidence: [
        `Daily forecast rain: ${dailyRain.map((value) => `${formatNumber(value, 1)} mm`).join(", ")}.`,
        `Seven-day total: ${formatNumber(rain7, 1)} mm; wet days: ${wetDays7}.`,
      ],
      validity: runValidity,
      limitations: [
        "This counts forecast rain days only. No recent observed daily series is stored, so the run cannot be joined to measured dry days.",
        "Dry-spell duration in the stored indicators is a historical maximum, not a current declaration.",
        "Agricultural drought also requires soil moisture, crop stage and evaporative demand; those are not all available.",
      ],
      source: `${forecast.provider} seven-day forecast`,
    });

    items.push({
      id: "field-work",
      question: "Could forecast rain affect field activities?",
      status: rain24 >= 5 || rain72 >= 10 ? "act" : rain24 >= 1 || rain72 >= 3 ? "watch" : "normal",
      answer:
        rain72 >= 10
          ? `${formatNumber(rain72, 1)} mm is forecast in 72 hours, with a peak hourly value of ${peakHourly === null ? "—" : `${formatNumber(peakHourly, 1)} mm`}. Field operations may be interrupted.`
          : rain72 >= 3
            ? `Light rain is possible (${formatNumber(rain72, 1)} mm in 72 hours); keep a weather window open for field work.`
            : `Very little rain is forecast (${formatNumber(rain72, 1)} mm in 72 hours); no weather-related field interruption is indicated by this run.`,
      action:
        rain72 >= 10
          ? "Prioritise field work that needs dry conditions before the wetter hours, and avoid applying inputs immediately before heavy rain."
          : "Use the hourly table to choose a field-work window; the forecast can change.",
      evidence: [
        `24-hour rain: ${formatNumber(rain24, 1)} mm.`,
        `72-hour rain: ${formatNumber(rain72, 1)} mm.`,
        `Peak hourly rain: ${peakHourly === null ? "—" : `${formatNumber(peakHourly, 1)} mm/h`}.`,
      ],
      validity: runValidity,
      limitations: runLimitations,
      source: `${forecast.provider} hourly forecast`,
    });

    items.push({
      id: "soil-moisture",
      question: "Should I check soil moisture or irrigation?",
      status:
        soilStart !== null && soilEnd !== null && soilChange !== null && soilChange < -0.015 && rain7 < 10
          ? "watch"
          : soilStart !== null
            ? "normal"
            : "unavailable",
      answer:
        soilStart !== null && soilEnd !== null
          ? `The model's surface soil moisture (0–10 cm) is ${formatNumber(soilStart, 2)} m³/m³ now and ${formatNumber(soilEnd, 2)} m³/m³ at the end of the 72-hour forecast (${signed(soilChange, 2)}). ${rain7 < 10 ? "With little rain forecast, check the root zone by hand before irrigating." : "Forecast rain may replenish the surface layer."}`
          : "No modelled soil-moisture values are stored in this forecast run.",
      action:
        soilStart !== null
          ? "Use a hand-feel test or a soil auger at your own field; the model value is a grid-cell surface layer, not your root zone."
          : undefined,
      evidence: [
        soilStart !== null ? `First forecast value: ${formatNumber(soilStart, 2)} m³/m³.` : "No surface soil-moisture value.",
        soilEnd !== null ? `Last 72-hour value: ${formatNumber(soilEnd, 2)} m³/m³.` : "No end-of-run value.",
        `Seven-day forecast rain: ${formatNumber(rain7, 1)} mm; ET₀ ${formatNumber(et0_72, 1)} mm over 72 hours.`,
      ],
      validity: runValidity,
      limitations: [
        "This is a modelled 0–10 cm surface-layer value, not a measurement and not a full root-zone water balance.",
        "No local soil type, rooting depth or irrigation record is held, so no irrigation amount is prescribed.",
      ],
      source: `${forecast.provider} soil-moisture variable`,
    });
  }

  items.push({
    id: "climate-context",
    question: "Are conditions unusually dry or wet?",
    status: climateIsVeryDry || climateIsDry || climateIsWet ? "watch" : anomaly || spi ? "normal" : "unavailable",
    answer:
      anomaly || spi
        ? `${percentDeparture !== null ? `The latest monthly rainfall departure is ${signed(percentDeparture, 1, "%")}.` : "No monthly percentage departure is stored."} ${spiValue !== null ? `SPI-3 is ${formatNumber(spiValue, 2)}, a precipitation-only index.` : "No SPI-3 value is stored."} ${
            climateIsVeryDry
              ? "This is a strongly dry precipitation signal."
              : climateIsDry
                ? "This is a dry precipitation signal."
                : climateIsWet
                  ? "This is a wet precipitation signal."
                  : "The stored indicators are within their near-normal bands."
          }`
        : "No monthly anomaly or SPI value is stored for this point.",
    evidence: [
      anomaly?.value !== null && anomaly?.value !== undefined
        ? `Monthly rainfall anomaly: ${signed(anomaly.value, 1, " mm")}.`
        : "No monthly anomaly value.",
      anomalyCategory ? `Stored anomaly class: ${anomalyCategory}.` : "No anomaly class stored.",
      spiValue !== null ? `SPI-3 period ${spi?.period_label ?? "—"}: ${formatNumber(spiValue, 2)}.` : "No SPI-3 value.",
    ],
    validity: anomaly ? `Latest stored monthly period${spi?.period_label ? `; SPI-3 to ${spi.period_label}` : ""}.` : "Unavailable.",
    limitations: [
      "SPI is precipitation-only, experimental and not an agricultural or hydrological drought declaration.",
      "The monitoring point is a reanalysis grid cell, not every farm in the constituency or ward.",
      "A dry anomaly does not establish crop loss, water shortage or a failed season.",
    ],
    source: "NCI analytics: rainfall anomaly and SPI-3",
  });

  return items;
}

export const guidanceStatusLabel: Record<GuidanceStatus, string> = {
  act: "Act on this forecast",
  watch: "Watch",
  normal: "No strong signal",
  unavailable: "Not available",
};
