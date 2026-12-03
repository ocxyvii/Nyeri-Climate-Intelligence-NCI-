"""NCI climate risk engine (Stage 6).

Modules
-------
hazards          hazard registry with definitions, thresholds and status
exposure         exposure dataset registry and aggregation
vulnerability    vulnerability indicator registry and refusal logic
risk             IPCC-style hazard/exposure/vulnerability combination
drought          SPI classification, persistence and monitoring status
extremes         extreme-event detection from daily series
agriculture      seasonal rainfall and dry-spell monitoring
forecast         NWP source registry and GFS cycle reader
projections      long-term projection source registry (no data held)
models           predictive model registry and governance
training         chronological validation, baselines and metrics
alerts           alert rules, de-duplication and lifecycle
monitor          orchestration for one validated product
store            PostgreSQL persistence
api              read-only API plus the gated approval route
"""

__version__ = "0.6.0"
