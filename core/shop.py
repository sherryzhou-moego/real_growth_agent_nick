"""Shop config: the only source of the company scope."""
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
SHOPS_DIR = ROOT / "shops"
DATA_DIR = ROOT / "data"
DEFAULT_SHOP = "liberty-dog-spa"


@dataclass(frozen=True)
class Shop:
    slug: str
    name: str
    company_id: int
    business_id: int
    timezone: str

    @property
    def folder(self) -> Path:
        return SHOPS_DIR / self.slug

    @property
    def snapshot_path(self) -> Path:
        return DATA_DIR / self.slug / "snapshot.sqlite"


def load_shop(slug: str = DEFAULT_SHOP) -> Shop:
    path = SHOPS_DIR / slug / "shop.yaml"
    if not path.is_file():
        raise SystemExit(f"No shop config at {path}")
    cfg = yaml.safe_load(path.read_text())
    for key in ("company_id", "business_id"):
        if type(cfg.get(key)) is not int or cfg[key] <= 0:
            raise SystemExit(f"{path}: {key} must be a positive integer")
    return Shop(slug=slug, name=cfg["name"], company_id=cfg["company_id"],
                business_id=cfg["business_id"], timezone=cfg["timezone"])
