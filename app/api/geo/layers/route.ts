import { NextResponse } from "next/server";
import { createSupabaseServerClient } from "@/lib/supabase/server";

/**
 * Published map layers.
 *
 * Only rows with `is_published` are visible, and the publish contract requires
 * a source, unit, period, resolution note and attribution. An empty list is the
 * correct answer while no analytical layer has been approved.
 */
export const revalidate = 300;

export async function GET() {
  let supabase;
  try {
    supabase = await createSupabaseServerClient();
  } catch {
    return NextResponse.json(
      { error: "supabase_not_configured", detail: "Supabase is not configured." },
      { status: 503 },
    );
  }

  const { data, error } = await supabase
    .from("map_layers")
    .select(
      "slug, title, unit, attribution, resolution_note, period_start, period_end, ramp_type, legend, limitations, display_order",
    )
    .order("display_order", { ascending: true })
    .limit(100);

  if (error) {
    const notMigrated =
      error.code === "PGRST205" ||
      error.code === "42P01" ||
      /schema cache|does not exist/i.test(error.message);
    return NextResponse.json(
      {
        error: notMigrated ? "geography_not_loaded" : "layer_query_failed",
        detail: notMigrated
          ? "The geospatial migrations have not been applied, so no layer register exists."
          : "The layer register could not be queried.",
      },
      { status: 503 },
    );
  }

  return NextResponse.json(data ?? [], {
    headers: {
      "cache-control": "public, max-age=60, s-maxage=300, stale-while-revalidate=120",
    },
  });
}
