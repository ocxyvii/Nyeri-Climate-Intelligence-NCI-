"use client";

import { AdminBoundaryMap } from "@/components/map/admin-boundary-map";

/**
 * Nyeri composition of the reusable boundary map.
 *
 * The county code is the only Nyeri-specific value here; the map itself knows
 * nothing about Nyeri, so another county is another configuration.
 */
export function NyeriMap({
  heightClass,
  initialLevels,
}: {
  heightClass?: string;
  initialLevels?: { constituency?: boolean; ward?: boolean };
}) {
  return (
    <AdminBoundaryMap
      countyCode="019"
      levels={["county", "constituency", "ward"]}
      center={[36.95, -0.4167]}
      zoom={8.4}
      heightClass={heightClass}
      initialLevels={initialLevels}
      ariaLabel="Interactive map of Nyeri County with county, constituency and ward boundaries loaded from the NCI geographic database."
    />
  );
}
