"""NCI processing package (Stage 4).

Transforms acquired climate data into validated, harmonised, analysis-ready
products with explicit units, temporal rules, quality reports and provenance.

Entry points:
    nci-process variables            canonical variable dictionary
    nci-process power                NASA POWER daily -> analysis-ready products
    nci-process elevation            DEM -> ward elevation statistics
    nci-process inspect              metadata of an acquired file
"""

from __future__ import annotations

__version__ = "0.4.0"
