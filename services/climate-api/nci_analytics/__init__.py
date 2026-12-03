"""NCI climate analytics engine (Stage 5).

Modules
-------
`registry`    indicator definitions and lifecycle status
`baselines`   named, versioned reference periods and climatology
`anomaly`     absolute, percentage and standardised departures
`extremes`    daily precipitation and temperature extreme indices
`spi`         Standardised Precipitation Index (gamma MLE)
`trends`      OLS, Mann-Kendall, Sen's slope
`confidence`  explicit data-coverage and confidence classification
`engine`      per-product indicator computation
`store`       PostgreSQL persistence with run-level provenance
`cli`         `nci-analytics` command line
`api`         `/analytics/*` read API

Analytical work runs from the command line. The API only reads stored results.
"""

__version__ = "0.5.0"
