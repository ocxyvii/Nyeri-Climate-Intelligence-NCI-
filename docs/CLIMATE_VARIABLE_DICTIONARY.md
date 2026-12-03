# Climate variable dictionary

The canonical variables are defined in
`services/climate-api/nci_process/variables.py`. That module is the source of
truth; `public.climate_variables` is written from it by
`nci-process load`, so a database row and a code definition cannot drift.

Two variables share a canonical name only when a climate scientist would treat
them as the same quantity with the same unit and meaning.

## 1. Canonical variables

| Name | Unit | Kind | Period aggregation | Definition |
| --- | --- | --- | --- | --- |
| `rainfall_depth` | mm | depth | sum | Liquid precipitation depth over a stated interval. |
| `precipitation_rate` | mm h-1 | rate | mean | Precipitation intensity; integration over the interval is required before it is a depth. |
| `air_temperature_mean` | degC | temperature | mean | 2 m air temperature, interval mean. |
| `air_temperature_min` | degC | temperature | min | 2 m air temperature, interval minimum of valid observations. |
| `air_temperature_max` | degC | temperature | max | 2 m air temperature, interval maximum of valid observations. |
| `relative_humidity` | % | fraction | mean | 2 m relative humidity. |
| `wind_speed` | m s-1 | speed | mean | 2 m wind speed; the reference height is part of the definition. |
| `solar_radiation` | MJ m-2 day-1 | flux | sum | Daily shortwave downward energy total. |
| `elevation` | m | terrain | mean | Land-surface height above mean sea level. |
| `ndvi` | 1 | index | mean | (NIR − Red)/(NIR + Red), masked for cloud and shadow. |
| `land_cover_class` | class | categorical | count | Categorical class from a named scheme. |

The aggregation is enforced, not advisory: `temporal.validate_aggregation`
raises when asked to sum a temperature or to take a dominant class of a
continuous field.

## 2. Physical bounds

Bounds are variable-specific and live with the definition. `valid` bounds
exclude a value from aggregation; `suspect` bounds flag it and keep it.

| Variable | Valid | Suspect above / below |
| --- | --- | --- |
| `rainfall_depth` | 0 – 500 mm/day | > 150 mm/day |
| `precipitation_rate` | 0 – 300 mm/h | > 100 mm/h |
| `air_temperature_*` | −30 – 50 °C | < −5 °C, > 40 °C |
| `relative_humidity` | 0 – 100 % | < 5 % |
| `wind_speed` | 0 – 75 m s-1 | > 25 m s-1 |
| `solar_radiation` | 0 – 45 MJ m-2 day-1 | > 35 |
| `elevation` | −500 – 9000 m | > 6000 |
| `ndvi` | −1 – 1 | < −0.2, > 0.95 |

These are screening bounds, not quality assurance. A 180 mm day is flagged and
retained; a −3 mm day is rejected, because negative depth is not a measurement.

## 3. Source mappings

`SOURCE_MAPPINGS` maps `(dataset_slug, source_parameter)` to a canonical
variable. Every unit below was read from the acquired file's own metadata
(`parameters.<name>.units` in the POWER response), not assumed from the name.

### NASA POWER daily (`nasa-power-daily`)

| Source parameter | Unit as delivered | Canonical variable | Conversion |
| --- | --- | --- | --- |
| `PRECTOTCORR` | mm/day | `rainfall_depth` | reported as a daily depth total; no rate integration |
| `T2M` | C | `air_temperature_mean` | unit spelling normalised to degC |
| `T2M_MIN` | C | `air_temperature_min` | unit spelling normalised to degC |
| `T2M_MAX` | C | `air_temperature_max` | unit spelling normalised to degC |
| `RH2M` | % | `relative_humidity` | none |
| `WS2M` | m/s | `wind_speed` | m/s → m s-1 spelling |
| `ALLSKY_SFC_SW_DWN` | MJ/m^2/day | `solar_radiation` | MJ/m^2/day → MJ m-2 day-1 spelling |

An unmapped parameter raises. It is never assigned a plausible variable by
name similarity; adding one requires a documented mapping row.

## 4. Conversion rules

`nci_process.units` returns a `ConversionRecord` for each conversion: source
variable, source unit, target variable, target unit, formula, factor, offset and
documentation.

Implemented rules:

| From | To | Formula | Why it exists |
| --- | --- | --- | --- |
| K | degC | `T_degC = T_K − 273.15` | ERA5 and many station feeds deliver kelvin |
| degC | K | `T_K = T_degC + 273.15` | round trip and model input |
| m | mm | `mm = m × 1000` | ERA5 precipitation is metres of water equivalent |
| mm h-1 | mm | **refused** | a rate needs an interval; use `rate_to_depth(value, hours)` |
| mm/day | mm | **refused** | a daily depth is not a depth without an interval |
| W m-2 | MJ m-2 day-1 | `E = F × 86400 / 1e6` | mean flux to daily energy total |

`rate_to_depth` records the interval it used (`depth_mm = rate × 24 h`), because
a rate without a duration is not a depth.

Health, soil and radiation traps are documented rather than implemented as
conversions:

- relative humidity, specific humidity and dewpoint are separate variables;
- soil moisture keeps its layer and its basis (volumetric vs mass);
- NDVI keeps its scale factor and its valid range.

## 5. Adding a variable

1. Add a `Variable` with a definition, unit, kind, aggregation, bounds and
   documentation.
2. Add `SourceMapping` rows for each provider parameter, quoting the provider's
   documented unit.
3. Add a conversion only if one is documented; otherwise leave the value in its
   source unit and report it.
4. Run `nci-process variables` and `pytest tests/test_process_variables.py`.
