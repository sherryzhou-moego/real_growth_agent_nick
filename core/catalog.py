"""The shop's service catalog (shops/<shop>/services.yaml): booking facts (piece 4) and prices (piece 7a).

Shop content, not code: a service's length, its price, who may perform it and which add-ons a customer
may be offered are read from the file, never written here.

  get_service_prices   plan 1.5: the service for a family and a weight, its listed price, duration, what
                       it includes and the add-ons allowed with it. With no weight: the family's range
  quotable_prices      every price the agent may say: the price half of "catalog only" (core/guardrails.py)
  agent_text           the whole catalog as text, for the reply call (plan section 2)
  menu_text            what a customer could read on the shop's menu, for the customer simulator
"""
from dataclasses import dataclass, field

import yaml

from core.shop import Shop

DEFAULT_EDGE_LBS = 3     # used only when services.yaml does not say (quoting.borderline_lbs)


@dataclass(frozen=True)
class Service:
    key: str
    name: str
    family: str          # groom, bath, nails
    duration: int        # minutes
    price: float = 0
    tier: str = ""       # a size tier of the shop, '' for a flat-priced service
    includes: tuple = ()


@dataclass(frozen=True)
class Catalog:
    services: dict       # key -> Service
    roles: dict          # family -> the staff role names that perform it (from `staff_rules`)
    tiers: tuple = ()    # ({"tier", "label", "min_lbs", "max_lbs"}, ...) lightest first
    families: dict = field(default_factory=dict)     # family -> {"name", "includes", ...}
    addons: tuple = ()   # ({"key", "name", "price", "offer", "with", ...}, ...)
    raw: dict = field(default_factory=dict)          # the file as written, for the parts only a prompt reads
    edge_lbs: int = DEFAULT_EDGE_LBS

    def service(self, key):
        return self.services.get(key)

    def roles_for(self, family) -> tuple:
        return self.roles.get(family, ())


def parse(raw: dict) -> Catalog:
    services = {}
    for s in raw.get("services") or []:
        if not isinstance(s.get("duration"), int) or s["duration"] <= 0:
            raise ValueError(f"service {s.get('key')}: duration must be a positive number of minutes")
        services[s["key"]] = Service(key=s["key"], name=s["name"], family=s["family"], duration=s["duration"],
                                     price=s.get("price") or 0, tier=s.get("tier") or "",
                                     includes=tuple(s.get("includes") or ()))
    if not services:
        raise ValueError("services.yaml has no services")
    roles = {}
    for rule in raw.get("staff_rules") or []:
        for family in rule.get("does") or []:
            roles.setdefault(family, []).append(rule["role"])
    edge = (raw.get("quoting") or {}).get("borderline_lbs")
    return Catalog(services=services, roles={f: tuple(r) for f, r in roles.items()},
                   tiers=tuple(raw.get("size_tiers") or ()), families=dict(raw.get("families") or {}),
                   addons=tuple(raw.get("addons") or ()), raw=raw,
                   edge_lbs=edge if isinstance(edge, int) and edge >= 0 else DEFAULT_EDGE_LBS)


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


# ── prices (piece 7a) ──
def tier_for(catalog: Catalog, weight_lbs) -> str:
    for t in catalog.tiers:
        if weight_lbs >= t["min_lbs"] and (t.get("max_lbs") is None or weight_lbs <= t["max_lbs"]):
            return t["tier"]
    return ""


def near_edge(catalog: Catalog, weight_lbs) -> str:
    """The neighbouring tier when the weight is within `edge_lbs` of a band edge, else ''."""
    tiers = list(catalog.tiers)
    for i, t in enumerate(tiers):
        if tier_for(catalog, weight_lbs) != t["tier"]:
            continue
        if i > 0 and weight_lbs - t["min_lbs"] < catalog.edge_lbs:
            return tiers[i - 1]["tier"]
        if t.get("max_lbs") is not None and i + 1 < len(tiers) and t["max_lbs"] - weight_lbs < catalog.edge_lbs:
            return tiers[i + 1]["tier"]
    return ""


def addons_for(catalog: Catalog, family, tier="") -> list:
    """The add-ons a customer may be offered with this family: never one marked staff or fee (plan 1.5)."""
    out = []
    for a in catalog.addons:
        if a.get("offer") != "customer" or family not in (a.get("with") or ()):
            continue
        if tier and a.get("tiers") and tier not in a["tiers"]:
            continue
        out.append({"key": a["key"], "name": a["name"], "price": a["price"], "includes": list(a.get("includes") or ()),
                    "note": a.get("note") or ""})
    return out


def _service_view(catalog: Catalog, s: Service) -> dict:
    includes = list(s.includes) or list((catalog.families.get(s.family) or {}).get("includes") or ())
    return {"key": s.key, "name": s.name, "tier": s.tier, "price": s.price, "duration": s.duration, "includes": includes}


def get_service_prices(catalog: Catalog, family, weight_lbs=None) -> dict:
    """Plan 1.5. {"family", "known": bool, "tier_known": bool, "services": [...], "price_range", "near_edge", "addons"}.
    services = the one service for the weight; two when the weight is near a band edge; every service of
    the family when the weight is unknown (then `price_range` is what may be said, and no tier is booked)."""
    mine = [s for s in catalog.services.values() if s.family == family]
    if not mine:
        return {"family": family, "known": False, "tier_known": False, "services": [], "price_range": None,
                "near_edge": False, "addons": []}
    flat = all(not s.tier for s in mine)
    prices = [s.price for s in mine]
    out = {"family": family, "known": True, "tier_known": flat, "services": [_service_view(catalog, s) for s in mine],
           "price_range": [min(prices), max(prices)], "near_edge": False, "addons": addons_for(catalog, family)}
    if flat or weight_lbs is None:
        return out
    tier = tier_for(catalog, weight_lbs)
    other = near_edge(catalog, weight_lbs)
    chosen = [s for s in mine if s.tier == tier] + [s for s in mine if other and s.tier == other]
    if not chosen:
        return out
    return {**out, "tier_known": True, "near_edge": bool(other), "services": [_service_view(catalog, s) for s in chosen],
            "price_range": [min(s.price for s in chosen), max(s.price for s in chosen)],
            "addons": addons_for(catalog, family, tier)}


def quotable_prices(catalog: Catalog) -> set:
    """Every price the agent may say: a service's listed price, or an add-on a customer may be offered."""
    return ({float(s.price) for s in catalog.services.values()}
            | {float(a["price"]) for a in catalog.addons if a.get("offer") == "customer"})


def _money(value) -> str:
    return f"${value:g}"


def _tier_lines(catalog: Catalog) -> list:
    return ["- " + t["label"] + " (" + t["tier"] + "): " + (f"{t['min_lbs']} to {t['max_lbs']} lbs" if t.get("max_lbs") is not None
                                                           else f"{t['min_lbs']} lbs and over") for t in catalog.tiers]


def agent_text(catalog: Catalog) -> str:
    """The whole catalog for the reply call. Shop data, not customer data (plan section 2). No ids and no
    sales counts: they say nothing the agent may use, and long digit runs would read as phone numbers."""
    raw = catalog.raw
    lines = ["Size tiers, by the dog's weight:"] + _tier_lines(catalog)
    lines.append("\nServices (key: name, listed price, minutes, what it includes):")
    for s in catalog.services.values():
        v = _service_view(catalog, s)
        lines.append(f"- {s.key}: {s.name}, family {s.family}, {_money(s.price)}, {s.duration} minutes; includes "
                     + ", ".join(v["includes"]))
    lines.append("\nAdd-ons (offer: customer = may be mentioned and quoted when asked; staff or fee = never offered, "
                 "never quoted):")
    for a in catalog.addons:
        line = f"- {a['name']}: {_money(a['price'])}, offer {a.get('offer')}, with {', '.join(a.get('with') or []) or 'nothing'}"
        if a.get("tiers"):
            line += ", tiers " + ", ".join(a["tiers"])
        if a.get("includes"):
            line += "; includes " + ", ".join(a["includes"])
        if a.get("note"):
            line += ". " + a["note"]
        lines.append(line)
    for name, note in (raw.get("families") or {}).items():
        if note.get("note"):
            lines.append(f"\nNote on {name}: {note['note']}")
    q = raw.get("quoting") or {}
    lines.append("\nQuoting:")
    lines += [f"- {q[k]}" for k in ("say_when_quoting", "borderline_weight", "unknown_weight", "website_pricing_notice") if q.get(k)]
    lines.append("\nWhat to learn from the customer, in order (stop once weight and family are known):")
    lines += [f"- {i['key']}{' (required)' if i.get('required') else ''}: \"{i['ask']}\" Needed for: {i['needed_for']}"
              for i in raw.get("intake_questions") or []]
    if raw.get("coat_groups"):
        lines.append("\nCoat groups (a hint only when the customer is unsure; never a rule):")
        lines += [f"- {g['label']}: {', '.join(g.get('examples') or []) or 'no examples'}" for g in raw["coat_groups"].values()]
    if raw.get("booking_rule"):
        lines.append("\nWho performs what: " + raw["booking_rule"])
    if raw.get("unknown"):
        lines.append("\nNot answerable from the catalog (the shop confirms; hand off):")
        lines += [f"- {u}" for u in raw["unknown"]]
    return "\n".join(lines)


def menu_text(catalog: Catalog) -> str:
    """The public part: services, prices, what they include, and the add-ons the website lists."""
    lines = ["Sizes, by weight:"] + _tier_lines(catalog) + ["", "Services:"]
    for s in catalog.services.values():
        lines.append(f"- {s.name}: {_money(s.price)}; includes " + ", ".join(_service_view(catalog, s)["includes"]))
    listed = [a for a in catalog.addons if a.get("on_website") and a.get("offer") == "customer"]
    if listed:
        lines += ["", "Add-ons:"] + [f"- {a['name']}: {_money(a['price'])}" for a in listed]
    notice = (catalog.raw.get("quoting") or {}).get("website_pricing_notice")
    return "\n".join(lines + (["", notice] if notice else []))
