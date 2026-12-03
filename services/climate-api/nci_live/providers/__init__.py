"""Provider parsers. Each module exposes build_url() and parse()."""

from . import nasa_power, open_meteo

PARSERS = {
    "open-meteo": open_meteo,
    "nasa-power": nasa_power,
}

__all__ = ["PARSERS", "nasa_power", "open_meteo"]
