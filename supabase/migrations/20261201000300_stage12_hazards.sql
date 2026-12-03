-- ---------------------------------------------------------------------------
-- NCI 0022 — Stage 12 hazard definition: strong wind
--
-- The Stage 06 hazard registry has no wind hazard, and an alert row requires a
-- registered hazard. This adds the definition (not an observation, not an
-- alert) with an explicit method and a documented threshold basis.
-- ---------------------------------------------------------------------------

insert into public.climate_hazards
  (id, name, hazard_group, description, definition, required_data, detection_method,
   temporal_scale, spatial_resolution, threshold_method, thresholds,
   validation_requirements, limitations, indicator_ids, version, status)
values (
  'strong_wind',
  'Strong wind and gusts',
  'meteorological',
  'Wind strong enough to affect exposed structures, trees and outdoor activity.',
  'Daily maximum 10 m wind gust at a forecast point exceeding the Beaufort gale threshold.',
  array['10 m wind gust forecast', '10 m wind speed forecast'],
  'Maximum forecast gust over a 24-hour window at each constituency centroid, taken from each numerical model separately.',
  '24 hours, forecast',
  'Model grid cell sampled at a constituency centroid; no terrain downscaling.',
  'Fixed Beaufort thresholds applied to the forecast gust. Used as an NCI detection trigger, not as an official warning criterion.',
  '{"gale_ms": 17.2, "storm_ms": 24.5, "source": "WMO Beaufort scale: force 8 gale 17.2-20.7 m/s, force 10 storm 24.5-28.4 m/s"}'::jsonb,
  array['Verification against station anemometer records', 'County protocol agreement on warning levels'],
  array['Forecast gust at a grid cell, not a measured gust',
        'Exposed terrain and funnelling are not resolved',
        'No official KMD wind-warning threshold is held'],
  array['temperature_heat_events'],
  '2026-12-01',
  'experimental'
)
on conflict (id) do nothing;
