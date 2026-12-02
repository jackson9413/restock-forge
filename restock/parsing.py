"""Brief parsing for restock-forge.

Reads a plain-text inventory brief into a settings dict plus a list of item dicts.
Standard library only. No network calls, no API keys, no LLM.
"""

from __future__ import annotations

import csv
import io
import re
from typing import Any, Dict, List, Optional

SECTION_RE = re.compile(r"^\s*\[([A-Za-z0-9 _\-]{1,40})\]\s*$")
KV_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 _\-]{0,40}?)\s*[:=]\s*(.*)$")

COLUMN_ALIASES: Dict[str, tuple] = {
    "sku": ("sku", "item", "item_code", "sku_code", "code", "id"),
    "name": ("name", "description", "item_name", "product", "title"),
    "category": ("category", "dept", "department", "type", "group"),
    "supplier": ("supplier", "vendor", "source", "distributor"),
    "on_hand": ("on_hand", "onhand", "stock", "soh", "qty_on_hand",
                "quantity_on_hand", "units_on_hand", "inventory"),
    "on_order": ("on_order", "inbound", "onorder", "qty_on_order", "incoming",
                 "incoming_qty", "open_po", "on_po"),
    "unit_cost": ("unit_cost", "cost", "buy_price", "purchase_price",
                  "wholesale_cost", "landed_cost"),
    "sale_price": ("sale_price", "sell_price", "retail", "retail_price",
                   "selling_price", "price"),
    "lead_time_days": ("lead_time_days", "lead_time", "lead_days", "leadtime_days",
                       "leadtime"),
    "lead_time_weeks": ("lead_time_weeks", "lead_weeks", "leadtime_weeks"),
    "daily_demand": ("daily_demand", "demand", "velocity", "avg_daily",
                     "daily_sales", "usage_per_day"),
    "history": ("history", "sales_history", "demand_history", "daily_history",
                "last_14_days", "daily_sales_history"),
    "weekly_demand": ("weekly_demand", "weekly_sales", "weekly_avg",
                      "units_per_week"),
    "moq": ("moq", "min_order_qty", "min_order", "minimum_order", "min_qty"),
    "case_pack": ("case_pack", "pack_size", "inner_pack", "case_size", "pack_qty"),
    "shelf_life_days": ("shelf_life_days", "shelf_life", "expiry_days",
                        "perishable_days", "best_before_days"),
    "last_ordered_days_ago": ("last_ordered_days_ago", "days_since_order",
                              "last_order_days_ago"),
    "priority": ("priority", "criticality", "tier"),
}

NUMERIC_FIELDS = {
    "on_hand", "on_order", "unit_cost", "sale_price", "lead_time_days",
    "lead_time_weeks", "daily_demand", "weekly_demand", "moq", "case_pack",
    "shelf_life_days", "last_ordered_days_ago",
}

TEXT_FIELDS = {"sku", "name", "category", "supplier", "priority"}

DEFAULT_COLUMN_ORDER = [
    "sku", "name", "category", "supplier", "on_hand", "on_order",
    "unit_cost", "sale_price", "lead_time_days", "daily_demand", "moq",
    "case_pack", "shelf_life_days",
]

NULL_TOKENS = {"", "-", "n/a", "na", "none", "null", "?", "tbd", "unknown",
               "no data", "missing"}

PERISHABLE_HINTS = ("perishable", "food", "produce", "dairy", "bakery",
                    "bakery", "frozen", "chilled", "fresh", "meat", "seafood",
                    "prepared", "deli", "beverage", "dairy", "cafe", "cafe")


def _num(raw: Any) -> Optional[float]:
    """Parse a number out of messy free text. Returns None when unusable."""
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().lower()
    if s in NULL_TOKENS:
        return None
    s = s.replace("$", "").replace(",", "").replace(" ", "").replace("usd", "")
    mult = 1.0
    if s.endswith("%"):
        mult = 0.01
        s = s[:-1]
    try:
        return float(s) * mult
    except ValueError:
        pass
    m = re.match(r"^(-?\d+(?:\.\d+)?)(ea|pcs|units?|each|box|cases?|days?|day|wk|wks|weeks?)?$", s)
    if m:
        val = float(m.group(1))
        unit = m.group(2) or ""
        if unit.startswith("wk"):
            val *= 7.0
        return val
    return None


def _text(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    s = str(raw).strip()
    if s.lower() in NULL_TOKENS:
        return None
    return s


def _history(raw: Any) -> List[float]:
    """Parse a sales history cell into a list of daily floats."""
    if raw is None:
        return []
    s = str(raw).strip()
    if s.lower() in NULL_TOKENS:
        return []
    parts = re.split(r"[;|,\s]+", s)
    out: List[float] = []
    for p in parts:
        v = _num(p)
        if v is not None and v >= 0:
            out.append(float(v))
    return out


def _detect_delimiter(lines: List[str]) -> str:
    header = lines[0]
    counts = {d: header.count(d) for d in (",", "|", "\t", ";")}
    best = max(counts, key=lambda d: counts[d])
    if counts[best] == 0:
        return ","
    if best == ";" and counts[","] == 0:
        # semicolon is also the history separator; only treat as delimiter when
        # the header has several semicolons AND no other delimiter exists.
        return ";" if counts[";"] >= 2 else ","
    return best


def _map_header(cells: List[str]) -> Dict[int, str]:
    mapping: Dict[int, str] = {}
    for idx, cell in enumerate(cells):
        key = cell.strip().lower().replace(" ", "_").replace("-", "_")
        if not key:
            continue
        for field, aliases in COLUMN_ALIASES.items():
            if key in aliases:
                mapping[idx] = field
                break
    return mapping


def parse_items_block(block: List[str]) -> List[Dict[str, Any]]:
    """Parse a CSV-ish block of item rows."""
    rows = [ln for ln in block if ln.strip() and not ln.strip().startswith("#")]
    if not rows:
        return []
    delim = _detect_delimiter(rows)
    reader = csv.reader(io.StringIO("\n".join(rows)), delimiter=delim)
    try:
        table = [r for r in reader]
    except csv.Error:
        table = []
    if not table:
        return []
    header = table[0]
    mapping = _map_header(header)
    has_header = bool(mapping)
    if has_header:
        body = table[1:]
    else:
        mapping = {i: name for i, name in enumerate(DEFAULT_COLUMN_ORDER)}
        body = table
    items: List[Dict[str, Any]] = []
    for row in body:
        if not any(c.strip() for c in row):
            continue
        item: Dict[str, Any] = {f: None for f in COLUMN_ALIASES}
        for idx, field in mapping.items():
            if idx >= len(row):
                continue
            cell = row[idx]
            if field == "history":
                item["history"] = _history(cell)
            elif field in NUMERIC_FIELDS:
                item[field] = _num(cell)
            elif field in TEXT_FIELDS:
                item[field] = _text(cell)
        if not item.get("sku") and not item.get("name"):
            continue
        items.append(item)
    return items


def _parse_settings(lines: List[str]) -> Dict[str, Any]:
    settings: Dict[str, Any] = {}
    for ln in lines:
        if not ln.strip() or ln.strip().startswith("#"):
            continue
        m = KV_RE.match(ln)
        if not m:
            continue
        key = m.group(1).strip().lower().replace(" ", "_")
        val = m.group(2).strip()
        num = _num(val)
        if num is None and val.lower() not in NULL_TOKENS:
            settings[key] = val
        else:
            settings[key] = num
    return settings


def parse_brief(text: str) -> Dict[str, Any]:
    """Parse a full brief into {"settings": ..., "items": [...], "warnings": [...]}."""
    warnings: List[str] = []
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    sections: Dict[str, List[str]] = {}
    current = "_root_"
    sections[current] = []
    for ln in lines:
        m = SECTION_RE.match(ln)
        if m:
            current = m.group(1).strip().lower().replace(" ", "_")
            sections.setdefault(current, [])
            continue
        sections[current].append(ln)

    settings: Dict[str, Any] = {}
    items: List[Dict[str, Any]] = []
    for name, body in sections.items():
        if name in ("settings", "global", "config", "options", "parameters"):
            settings.update(_parse_settings(body))
        elif name in ("items", "inventory", "stock", "skus", "inventory_items",
                      "stock_items", "lines"):
            items.extend(parse_items_block(body))
        elif name == "_root_":
            stripped = [ln for ln in body if ln.strip()]
            if stripped and not any(
                SECTION_RE.match(ln) for ln in stripped
            ) and any("," in ln or "|" in ln or "\t" in ln for ln in stripped):
                items.extend(parse_items_block(body))
            else:
                settings.update(_parse_settings(body))
    if not items and settings:
        pass
    if not items:
        warnings.append("No item rows were found in the brief.")
    return {"settings": settings, "items": items, "warnings": warnings,
            "raw": text or ""}
