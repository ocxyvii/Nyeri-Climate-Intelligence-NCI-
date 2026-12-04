/**
 * Single source of truth for what NCI actually is at this point in time.
 *
 * Everything shown on the public overview is derived from these records, so the
 * site cannot drift into claiming capabilities that are not implemented. When a
 * capability becomes operational, change it here in the same pull request that
 * ships the implementation.
 */

export const release = {
  stage: "Stage 18",
  label: "Localised climate services",
  version: "0.8.0",
  date: "2026-12-03",
} as const;

/**
 * Measured geography facts from the Stage 03 boundary validation of the
 * geoBoundaries gbOpen 2026-11-02 edition. `loadedIntoDatabase` stays false
 * until the migrations are applied and the loader has run: a validated file is
 * not a loaded boundary.
 */
export const geography = {
  source: "geoBoundaries gbOpen KEN ADM1/2/3",
  edition: "2026-11-02",
  countyCode: "019",
  counties: 1,
  constituencies: 6,
  wards: 30,
  validationStatus: "valid_with_warnings",
  countyAreaKm2: 3335.59,
  wardCoveragePct: 98.89,
  uncoveredKm2: 37.16,
  ambiguousWardParents: 7,
  geometryRepairs: 0,
  spatialPolicies: 67,
  migrations: 9,
  // The hosted Supabase project still has no schema. The geography is loaded in
  // the project-local verification cluster, which is a different database.
  loadedIntoDatabase: false,
  loadedInLocalVerification: true,
} as const;

/**
 * Measured Stage 04 processing output. Every figure comes from a run over the
 * acquired files and the rows written to climate_aggregates; none is projected.
 * POWER is a reanalysis point sample, not a ward measurement.
 */
export const processing = {
  canonicalVariables: 11,
  powerSites: 6,
  dailyRecordsPerVariable: 12_784,
  periodCoverage: "1991-01-01 to 2025-12-31",
  periodProducts: 19_950,
  variablesWithProducts: 7,
  meanCompletenessPct: 100,
  elevationWards: 30,
  demResolutionM: 30.92,
  failedRuns: 0,
  sourceType: "NASA POWER reanalysis (MERRA-2 grid), not a gauge observation",
} as const;

/**
 * Measured facts from the 27 November 2026 acquisition run. These come from the
 * registry (dataset_versions, dataset_assets), not from estimates. They describe
 * files held and validated, not products served.
 */
export const acquisition = {
  datasets: 7,
  files: 27,
  bytes: 127_361_581,
  checksummed: 27,
  checksPassed: 89,
  checkWarnings: 8,
  checksFailed: 0,
  failedSources: 4,
} as const;

/**
 * Measured Stage 05 analytics output. Every figure comes from `nci-analytics`
 * runs over the six Stage 4 products and the rows written to indicator_results.
 * These are computed indicators, not observations and not forecasts.
 */
export const analytics = {
  engineVersion: "0.5.0",
  indicatorsRegistered: 33,
  indicatorsWithResults: 26,
  plannedIndicators: 2,
  unavailableIndicators: 5,
  spaces: ["rainfall", "temperature", "variability", "drought", "vegetation", "agricultural", "environmental", "risk"],
  sites: 6,
  distinctSourceSeries: 2,
  storedResults: 48_554,
  baseline: "1991-2020 (WMO normal period)",
  record: "1991-01-01 to 2025-12-31",
  spiScales: [3, 6, 12],
  spiStatus: "experimental",
  trendMethods: ["OLS", "Mann-Kendall", "Sen's slope"],
  minimumTrendYears: 30,
  // Accepted analytical limitations, stated rather than hidden.
  limitations: [
    "Six requested points resolve to two MERRA-2 grid cells, so cross-site differences are not independent observations.",
    "NDVI/EVI, soil moisture and SPEI are registered as unavailable: no pixels or evapotranspiration inputs were acquired.",
    "SPI is computed but experimental: it is not validated against an operational SPI product.",
  ],
  storedInHostedDatabase: false,
} as const;

/**
 * Measured Stage 06 output. Every figure is read from risk_runs and the Stage 6
 * tables: 14 hazards, 42 stored hazard assessments (7 per point), 9,059 detected
 * historical events across six points that share two daily series, and three
 * evaluated model candidates. No hazard is operational and no model is approved.
 */
export const risk = {
  engineVersion: "0.6.0",
  hazardsRegistered: 14,
  hazardsMonitoring: 2,
  hazardsExperimental: 6,
  hazardsPlanned: 2,
  hazardsUnavailable: 4,
  hazardsOperational: 0,
  hazardAssessments: 42,
  detectedEvents: 9_059,
  distinctSeries: 2,
  exposureDatasetsRegistered: 9,
  exposureDatasetsAcquired: 1,
  vulnerabilityIndicatorsRegistered: 8,
  vulnerabilityIndicatorsAcquired: 0,
  riskClassificationAvailable: false,
  alertGateOpen: false,
  latestObservation: "2025-12-31",
  reviewedAlerts: 0,
  officialWarningsIntegrated: false,
  forecastHorizonAvailable: false,
  modelsEvaluated: 3,
  modelsApproved: 0,
  limitations: [
    "No population, settlement, road, facility, cropland or water-infrastructure dataset is held, so exposure is not quantified.",
    "No required socioeconomic vulnerability indicator is held, so no vulnerability score or composite risk class exists.",
    "The acquired climate series ends in 2025-12, 332 days before the risk run, so the alert gate is closed.",
    "No flood observation, streamflow record or hydraulic model exists; no flood map is published.",
  ],
} as const;

export type Readiness = "operational" | "in-design" | "planned";

export type Capability = {
  id: string;
  name: string;
  domain: string;
  dataBasis: string;
  readiness: Readiness;
  note: string;
};

export const capabilities: Capability[] = [
  {
    id: "station-observations",
    name: "Ground station observations",
    domain: "Meteorology",
    dataBasis: "Ground station network",
    readiness: "planned",
    note: "Requires an agreed station feed. No observation source is configured.",
  },
  {
    id: "rainfall-monitoring",
    name: "Rainfall monitoring",
    domain: "Meteorology",
    dataBasis: "NASA POWER (validated totals) / CHIRPS / GPM IMERG",
    readiness: "in-design",
    note: "Monthly, seasonal and annual rainfall totals are computed and validated for six POWER points (1991–2025, 100% complete). CHIRPS failed (host unreachable) and IMERG needs Earthdata credentials, so no satellite rainfall or cross-check exists.",
  },
  {
    id: "temperature-reanalysis",
    name: "Temperature and reanalysis",
    domain: "Climatology",
    dataBasis: "NASA POWER / ERA5-Land",
    readiness: "in-design",
    note: "Mean, minimum and maximum temperature products are computed for six POWER points across 35 years. ERA5-Land remains blocked on a CDS token, so there is one reanalysis source and no inter-comparison.",
  },
  {
    id: "climate-data-processing",
    name: "Climate data processing",
    domain: "Data engineering",
    dataBasis: "Acquired files → validated, harmonised products",
    readiness: "in-design",
    note: "Canonical variable dictionary, unit and temporal harmonisation, variable-specific quality control, provenance manifests and an idempotent run register are implemented and exercised on real data. Nothing is served publicly yet: the hosted database has no schema.",
  },
  {
    id: "vegetation-condition",
    name: "Vegetation condition",
    domain: "Earth observation",
    dataBasis: "Sentinel-2 / MODIS",
    readiness: "planned",
    note: "Sentinel-2 scene inventory acquired for 2025; no pixels, cloud masking or indices yet.",
  },
  {
    id: "drought-monitoring",
    name: "Drought indicators",
    domain: "Hazard",
    dataBasis: "SPI-3/6/12 from validated rainfall",
    readiness: "in-design",
    note: "SPI is computed, classified with McKee bands and persisted with persistence counts. It is experimental, meteorological only, and no drought declaration or impact assessment is produced.",
  },
  {
    id: "flood-exposure",
    name: "Flood exposure",
    domain: "Hazard",
    dataBasis: "DEM, soil, land cover, flood observations",
    readiness: "planned",
    note: "A terrain-susceptibility screening is designed but not computed: there is no conditioned hydrology, river network or flood inventory for calibration. No flood depth, extent or class is published.",
  },
  {
    id: "geographic-foundation",
    name: "Administrative geography",
    domain: "Geospatial",
    dataBasis: "geoBoundaries gbOpen 2026-11-02",
    readiness: "in-design",
    note: "37 features (1 county, 6 constituencies, 30 wards) validated and loaded into the project-local PostGIS cluster, with spatial functions and indexes measured there. The hosted project still has no schema, so the public map shows no boundary.",
  },
  {
    id: "seasonal-outlook",
    name: "Seasonal outlook",
    domain: "Forecasting",
    dataBasis: "NWP products and experimental models",
    readiness: "planned",
    note: "One GFS 0.25° cycle at forecast hour 0 is held with four fields and no precipitation: it is an analysis, not a forecast. No KMD feed is integrated, so no official forecast or warning is displayed.",
  },
  {
    id: "agricultural-insight",
    name: "Agricultural climate insight",
    domain: "Agriculture",
    dataBasis: "Seasonal rainfall, dry spells, temperature",
    readiness: "in-design",
    note: "MAM and OND totals, dry spells, farmer field guidance and modelled 0–10 cm forecast soil moisture are available per point. Sourced crop profiles exist, but no ward crop area, crop stage, soil test or local pest observation is held, so no crop-specific or planting advice is issued.",
  },
  {
    id: "dataset-centre",
    name: "Dataset intelligence centre",
    domain: "Data governance",
    dataBasis: "NCI dataset registry",
    readiness: "in-design",
    note: "Registry, ingestion and validation run against PostgreSQL; upload, review and approval UI not built.",
  },
  {
    id: "model-evaluation",
    name: "Model evaluation",
    domain: "Governance",
    dataBasis: "Chronological walk-forward backtests",
    readiness: "in-design",
    note: "Three one-month candidates are evaluated against climatology and persistence with walk-forward validation. Temperature improves on climatology by 7.5%; rainfall does not. None is approved or deployed.",
  },
];

export type SourceStatus = "acquired" | "access-requested" | "not-acquired" | "not-requested";

export type DataSource = {
  name: string;
  provider: string;
  kind: string;
  access: string;
  status: SourceStatus;
};

export const dataSources: DataSource[] = [
  {
    name: "geoBoundaries KEN ADM1/2/3",
    provider: "William & Mary geoLab",
    kind: "Administrative boundaries",
    access: "Public API and GeoJSON download",
    status: "acquired",
  },
  {
    name: "NASA POWER daily",
    provider: "NASA LaRC",
    kind: "Reanalysis (MERRA-2 grid)",
    access: "Public REST API",
    status: "acquired",
  },
  {
    name: "Copernicus DEM GLO-30",
    provider: "ESA / Copernicus",
    kind: "Digital elevation model",
    access: "Public AWS COG bucket",
    status: "acquired",
  },
  {
    name: "SoilGrids 2.0",
    provider: "ISRIC World Soil Information",
    kind: "Soil properties",
    access: "Public OGC WCS",
    status: "acquired",
  },
  {
    name: "Sentinel-2 L2A",
    provider: "Copernicus",
    kind: "Optical Earth observation (scene inventory)",
    access: "Public STAC, AWS mirror",
    status: "acquired",
  },
  {
    name: "Sentinel-1 GRD",
    provider: "Copernicus",
    kind: "Radar Earth observation (scene inventory)",
    access: "Public STAC, AWS mirror",
    status: "acquired",
  },
  {
    name: "NOAA GFS 0.25°",
    provider: "NOAA NCEP",
    kind: "Numerical weather prediction (one cycle)",
    access: "NOMADS filter service",
    status: "acquired",
  },
  {
    name: "CHIRPS v3.0",
    provider: "UCSB Climate Hazards Center",
    kind: "Satellite-gauge rainfall",
    access: "Public HTTPS archive; host unreachable at attempt",
    status: "not-acquired",
  },
  {
    name: "ERA5-Land",
    provider: "ECMWF / Copernicus C3S",
    kind: "Reanalysis",
    access: "CDS API, account and licence acceptance",
    status: "not-acquired",
  },
  {
    name: "GPM IMERG",
    provider: "NASA GES DISC",
    kind: "Satellite precipitation",
    access: "NASA Earthdata login",
    status: "not-acquired",
  },
  {
    name: "MODIS MOD13Q1",
    provider: "NASA LP DAAC",
    kind: "Vegetation indices",
    access: "NASA Earthdata login",
    status: "not-acquired",
  },
  {
    name: "ESA WorldCover",
    provider: "European Space Agency",
    kind: "Land cover",
    access: "Open COG bucket; deferred on tile size",
    status: "not-acquired",
  },
  {
    name: "KMD observations and ENACTS",
    provider: "Kenya Meteorological Department",
    kind: "Ground observations / gridded climate",
    access: "Formal institutional request required",
    status: "not-requested",
  },
];

export const statusLabel: Record<SourceStatus, string> = {
  acquired: "Acquired",
  "access-requested": "Access requested",
  "not-acquired": "Not acquired",
  "not-requested": "Not requested",
};

export const readinessLabel: Record<Readiness, string> = {
  operational: "Operational",
  "in-design": "In design",
  planned: "Planned",
};
