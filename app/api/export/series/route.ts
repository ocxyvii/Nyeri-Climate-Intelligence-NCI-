import { NextResponse } from "next/server";

import { fetchAnalytics } from "@/lib/analytics";
import type { Series } from "@/lib/analytics";

/**
 * CSV export of a stored indicator series.
 *
 * Metadata is written into the file so a downloaded value is never detached
 * from its source, unit, status or completeness. No computation happens here.
 */

function escape(value: unknown): string {
  const text = value === null || value === undefined ? "" : String(value);
  return /[",\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

export async function GET(request: Request) {
  const url = new URL(request.url);
  const indicator = url.searchParams.get("indicator") ?? "";
  const site = url.searchParams.get("site") ?? "";
  const limit = Math.min(Math.max(Number(url.searchParams.get("limit") ?? 120), 1), 600);

  if (!/^[a-z0-9_]{2,64}$/.test(indicator)) {
    return NextResponse.json({ error: "invalid_indicator" }, { status: 422 });
  }
  if (!/^[A-Za-z ]{1,64}$/.test(site)) {
    return NextResponse.json({ error: "invalid_site" }, { status: 422 });
  }

  const result = await fetchAnalytics<Series>("/analytics/series", { indicator, site, limit }, 60);
  if (!result.ok) {
    if (result.status === 404) {
      return NextResponse.json(
        { error: "indicator_not_found", detail: "No indicator with this identifier is registered." },
        { status: 404 },
      );
    }
    return NextResponse.json(
      { error: "series_unavailable", detail: "The stored series could not be read. No file was generated." },
      { status: 503 },
    );
  }

  const series = result.data;
  const generated = new Date().toISOString();
  const lines: string[] = [
    `# NCI series export`,
    `# indicator,${series.indicator.id}`,
    `# indicator_name,${series.indicator.name}`,
    `# site,${site}`,
    `# unit,${series.indicator.unit}`,
    `# status,${series.indicator.status}`,
    `# spatial_resolution,"${series.indicator.spatial_resolution}"`,
    `# temporal_resolution,${series.indicator.temporal_resolution}`,
    `# baseline_key,${series.items[0]?.baseline_key ?? ""}`,
    `# baseline_version,${series.items[0]?.baseline_version ?? ""}`,
    `# engine_version,${series.items[0]?.engine_version ?? ""}`,
    `# reference,"${series.indicator.reference}"`,
    `# limitations,"${series.indicator.limitations.join(" | ")}"`,
    `# generated_at,${generated}`,
    `# order,newest first`,
    `site,period_label,period_start,period_end,value,unit,quality_status,completeness_pct,baseline_key,run_id,computed_at`,
  ];

  for (const item of series.items) {
    lines.push(
      [
        item.site,
        item.period_label,
        item.period_start,
        item.period_end,
        item.value,
        item.unit,
        item.quality_status,
        item.completeness_pct,
        item.baseline_key,
        item.run_id ?? "",
        item.computed_at,
      ]
        .map(escape)
        .join(","),
    );
  }

  return new NextResponse(`${lines.join("\n")}\n`, {
    headers: {
      "content-type": "text/csv; charset=utf-8",
      "content-disposition": `attachment; filename="nci-${indicator}-${site.replaceAll(" ", "-")}.csv"`,
      "cache-control": "private, max-age=60",
    },
  });
}
