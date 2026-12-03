# Vegetation monitoring methods

**Nothing in this document is implemented.** It records the product
specification NCI will follow when vegetation data exists, and the reason no
vegetation indicator is currently published.

## 1. Current state of the data

| Input | Status | Detail |
| --- | --- | --- |
| Sentinel-2 L2A | scene inventory only | A 2025 scene list was acquired during Stage 02. No imagery bands, no pixels, no cloud mask, no index. |
| MODIS MOD13 (NDVI/EVI) | not acquired | No product files, no Earthdata-authenticated download of the vegetation index product. |
| Land cover | not acquired | No land-cover or crop-mask layer exists in the platform. |
| Soil moisture | not acquired | ERA5-Land needs a CDS token that is not configured. |

Consequently `ndvi_anomaly` and `soil_moisture_anomaly` are registered as
`unavailable`, and the analytics page lists them as such. No numbers are shown for
them anywhere.

## 2. Required processing before any NDVI indicator

1. **Atmospheric correction state**: use L2A surface reflectance, and record the
   processing baseline.
2. **Cloud and shadow masking**: the L2A scene classification layer, dilated by
   the product's recommended distance, plus cirrus and shadow classes. A pixel
   that is masked is invalid, not zero.
3. **Compositing**: maximum-NDVI or median composite over a stated window
   (16-day or monthly), with the number of valid observations per pixel retained.
4. **Quality gate**: a composite is only usable when a stated minimum fraction of
   the window is cloud-free at that pixel.
5. **Resolution statement**: NDVI at 10 m resampled to the analysis grid must say
   which grid the delivered product uses.

## 3. Indicators, once data exists

| Indicator | Definition | Guard |
| --- | --- | --- |
| NDVI composite | Median NDVI over a stated window | Valid-pixel count and mask fraction recorded |
| NDVI anomaly | `NDVI_obs − NDVI_base` for the same calendar window | Baseline must cover ≥ 5 comparable years |
| Seasonal comparison | Same-window comparison across years | Windows must match in length and phenological phase |
| Vegetation condition index | Percentile rank of the current composite within the historical distribution | Requires a long, gap-free baseline |

## 4. Interpretation limits that will apply

- **Greenness is not productivity.** NDVI measures canopy greenness; it does not
  measure yield, crop health, food security or farm income.
- **A single image is not a trend.** Change statements require a consistent,
  multi-year baseline over the same window.
- **A vegetation decline is not automatically drought.** Temperature, land
  management, fire, pests and harvest timing all change NDVI. Attributing decline
  to drought requires additional evidence, and NCI will not do it from NDVI alone.
- **Mixed pixels.** A 10-20 m pixel inside a smallholder ward contains several
  land covers; the value describes the mixture, not a field.
- Where indicators are combined, the contribution and weight of each must be
  documented before any composite is published.

## 5. Why no placeholder is published

An empty chart with plausible-looking NDVI values would be indistinguishable, to a
reader, from a real product. The platform therefore shows the indicator as
`unavailable` with the reason, and the analytics page renders an explicit
unavailable entry rather than a zero or an illustrative series.
