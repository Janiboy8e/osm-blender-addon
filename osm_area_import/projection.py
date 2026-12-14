"""Local metric projection for an OSM extent."""

from __future__ import annotations

import math

from .geo import M_PER_DEG_LAT, M_PER_DEG_LON


class Projection:
    """Equirectangular projection around a reference point.

    Accurate to centimetres for smaller areas (up to a few kilometres).
    x points east, y north, z up (1 Blender unit = 1 m).
    """

    def __init__(self, lon0, lat0):
        self.lon0 = float(lon0)
        self.lat0 = float(lat0)
        self.kx = M_PER_DEG_LON * math.cos(math.radians(self.lat0))
        self.ky = M_PER_DEG_LAT

    def xy(self, lat, lon):
        return ((float(lon) - self.lon0) * self.kx, (float(lat) - self.lat0) * self.ky)

    def latlon(self, x, y):
        return (self.lat0 + y / self.ky, self.lon0 + x / self.kx)
