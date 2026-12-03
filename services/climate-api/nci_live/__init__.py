"""NCI live data layer.

Providers fetch real point data from documented public APIs and write it to the
tables created by migration 0020. Nothing here is computed, interpolated or
invented: a value exists only if a provider returned it.

Layout:
  config   — settings and provider identities
  http     — bounded, retried JSON fetch with a payload checksum
  store    — PostgreSQL writes (jobs, observations, forecast runs, health)
  providers— one module per provider with build_url/parse
  sync     — orchestration and schedule handling
  api      — read-only FastAPI routes mounted at /live
"""

from .config import Settings, load_settings

__all__ = ["Settings", "load_settings"]
