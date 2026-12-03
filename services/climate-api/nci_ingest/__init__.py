"""NCI ingestion: reproducible climate data acquisition for Nyeri County.

The package is deliberately independent of the FastAPI request handlers.
Connectors fetch data; the pipeline verifies, stores and registers it. Nothing
here publishes a dataset: approval remains a human, auditable action.
"""

__version__ = "0.1.0"
