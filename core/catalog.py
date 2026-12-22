"""The shop's service catalog (shops/<shop>/services.yaml), as far as booking needs it (piece 4).

Shop content, not code: a service's length and who may perform it are read from the file, never
written here. Piece 7a adds the price lookup (`get_service_prices`) to this module.
"""
from dataclasses import dataclass

import yaml

from core.shop import Shop


@dataclass(frozen=True)
class Service:
    key: str
    name: str
    family: str          # groom, bath, nails
    duration: int        # minutes


@dataclass(frozen=True)
class Catalog:
    services: dict       # key -> Service
    roles: dict          # family -> the staff role names that perform it (from `staff_rules`)

    def service(self, key):
        return self.services.get(key)

    def roles_for(self, family) -> tuple:
        return self.roles.get(family, ())


def parse(raw: dict) -> Catalog:
    services = {}
    for s in raw.get("services") or []:
        if not isinstance(s.get("duration"), int) or s["duration"] <= 0:
            raise ValueError(f"service {s.get('key')}: duration must be a positive number of minutes")
        services[s["key"]] = Service(key=s["key"], name=s["name"], family=s["family"], duration=s["duration"])
    if not services:
        raise ValueError("services.yaml has no services")
    roles = {}
    for rule in raw.get("staff_rules") or []:
        for family in rule.get("does") or []:
            roles.setdefault(family, []).append(rule["role"])
    return Catalog(services=services, roles={f: tuple(r) for f, r in roles.items()})


def read(shop: Shop) -> Catalog:
    """Raises ValueError when the file is missing or not usable."""
    path = shop.folder / "services.yaml"
    if not path.is_file():
        raise ValueError(f"Missing shop content: {path}")
    try:
        return parse(yaml.safe_load(path.read_text()) or {})
    except KeyError as err:
        raise ValueError(f"{path} is not usable: missing {err}")


def load(shop: Shop) -> Catalog:
    try:
        return read(shop)
    except ValueError as err:
        raise SystemExit(str(err))
