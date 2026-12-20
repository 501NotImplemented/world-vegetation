"""Налаштування: типові значення + settings.local.json (шляхи цієї машини)."""
import json
from dataclasses import dataclass, fields
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Settings:
    xplane: str = ""
    dsftool: str = ""
    data: str = ""
    package: str = "Ukraine_Vegetation"
    workers: int = 4                # 0,46 с на клітинку на i9-13900K
    cpu_mask: int = 0               # ядра для черги (біт = логічне ядро), 0 = усі; 21845 = 8 P-ядер i9-13900K

    cell_px: int = 2048
    margin_px: int = 96

    tree_min_h: float = 3.0         # м, від цієї висоти крона вважається деревом
    tree_max_h: float = 28.0
    forest_min_area: float = 2000   # м2, суцільні крони від цієї площі стають полігоном лісу
    forest_min_width: float = 18    # м, вужчі смуги ставимо окремими деревами
    forest_min_h: float = 8.0       # м, нижчі зарості ставимо окремими деревами
    min_spacing: float = 3.0        # м, найменша відстань між деревами
    max_spacing: float = 6.5
    height_smoothing: float = 10.0  # м, висоти окремих дерев у карті ненадійні

    shrub_min_h: float = 1.5
    shrub_spacing: float = 5.0
    shrub_min_area: float = 12
    shrub_tree_gap: float = 3.0     # м, край крони не вважаємо кущем

    existing_buffer: float = 4.0    # м, запас навколо полігонів simHeaven
    existing_tree_gap: float = 5.0  # м, відстань до точкових дерев simHeaven
    building_buffer: float = 1.5
    water_buffer: float = 2.0       # м; менше губиться в округленні до пікселя

    @property
    def custom_scenery(self) -> Path:
        return Path(self.xplane) / "Custom Scenery"

    @property
    def data_dir(self) -> Path:
        return Path(self.data)


def load(path=None) -> Settings:
    path = Path(path) if path else ROOT / "settings.local.json"
    raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    unknown = set(raw) - {f.name for f in fields(Settings)}
    if unknown:
        raise ValueError(f"Невідомі налаштування: {', '.join(sorted(unknown))}")
    return Settings(**raw)
