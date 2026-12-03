"""NCI geospatial processing package.

Separates three concerns that are easy to conflate:

* ``crs``        — explicit coordinate reference system handling;
* ``geometry``/``boundaries`` — validation, repair and hierarchy of
  administrative boundaries;
* ``raster``     — metadata inspection and area-weighted zonal statistics.

Nothing here writes to the database directly; ``store`` and ``service`` do.
"""

__all__ = ["crs", "geometry", "boundaries", "raster"]

__version__ = "0.3.0"
