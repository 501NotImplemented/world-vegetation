"""Settings: defaults + settings.local.json (paths on this machine)."""
import json
from dataclasses import dataclass, fields
from pathlib import Path

from . import countries

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    xplane: str = ""
    dsftool: str = ""
    data: str = ""
    country: str = ""               # ISO 3166-1 code, for example RO; vegetation is clipped to its border
    package: str = ""               # empty: made from the country's name, for example Romania_Vegetation
    workers: int = 4                # worker processes
    cpu_mask: int = 0               # cores for the queue (bit = logical core), 0 = all

    cell_px: int = 2048
    margin_px: int = 96

    tree_min_h: float = 3.0         # m, canopy from this height up counts as a tree
    tree_max_h: float = 28.0
    forest_min_area: float = 2000   # m2, continuous canopy from this area up becomes a forest polygon
    forest_min_width: float = 18    # m, narrower strips are placed as single trees
    forest_min_h: float = 8.0       # m, lower growth is placed as single trees
    min_spacing: float = 3.0        # m, smallest distance between trees
    max_spacing: float = 6.5
    height_smoothing: float = 10.0  # m, heights of single trees in the map are unreliable

    shrub_min_h: float = 1.5
    shrub_spacing: float = 5.0
    shrub_min_area: float = 12
    shrub_tree_gap: float = 3.0     # m, the edge of a canopy does not count as a shrub

    existing_buffer: float = 4.0    # m, margin around simHeaven polygons
    existing_tree_gap: float = 5.0  # m, distance to simHeaven's single trees
    building_buffer: float = 1.5
    water_buffer: float = 2.0       # m; anything less is lost in rounding to a pixel

    def __post_init__(self):
        self.country = self.country.upper()

    @property
    def extract(self) -> str:
        """Name of the country's OSM extract: <data>/<extract>-*.osm.pbf"""
        return countries.find(self.country)[1]

    @property
    def package_name(self) -> str:
        return self.package or f"{self.extract.replace('-', '_').title()}_Vegetation"

    @property
    def batch_log(self) -> Path:
        """Per country: tiles on a shared border have the same names."""
        return self.data_dir / f"batch_{self.country}.jsonl"

    @property
    def custom_scenery(self) -> Path:
        return Path(self.xplane) / "Custom Scenery"

    @property
    def data_dir(self) -> Path:
        return Path(self.data)


LOCAL = ROOT / "settings.local.json"


def load(path=None) -> Settings:
    path = Path(path) if path else LOCAL
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    unknown = set(raw) - {f.name for f in fields(Settings)}
    if unknown:
        raise ValueError(f"Unknown settings: {', '.join(sorted(unknown))}")
    return Settings(**raw)
