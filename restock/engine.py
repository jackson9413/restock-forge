"""Forecast, reorder maths and budget allocation for restock-forge.

Standard library only. Deterministic: the same brief always yields the same plan.
"""

from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from statistics import NormalDist, mean, pstdev
from typing import Any, Dict, List, Optional, Tuple

from . import rules as rules_mod
from . import scoring as scoring_mod
from .parsing import PERISHABLE_HINTS, parse_brief

AXES = ("coverage", "capital", "data_quality", "supplier", "plan_quality")

AXIS_LABELS = {
    "coverage": "Stockout coverage",
    "capital": "Capital efficiency",
    "data_quality": "Data quality",
    "supplier": "Supplier resilience",
    "plan_quality": "Plan quality",
}

DEFAULT_SETTINGS: Dict[str, Any] = {
    "business_name": "Unnamed business",
    "review_date": None,
    "service_level": 0.95,
    "budget": None,
    "min_days_cover": 14,
    "max_days_cover": 90,
    "holding_rate": 0.25,
    "order_cost": 25.0,
    "review_period_days": 7,
    "default_lead_time_days": None,
    "default_supplier": None,
    "currency": "$",
}


def _f(val: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        if val is None:
            return default
        return float(val)
    except (TypeError, ValueError):
        return default


def _parse_date(val: Any) -> date:
    if isinstance(val, date) and not isinstance(val, datetime):
        return val
    if isinstance(val, datetime):
        return val.date()
    if val:
        txt = str(val).strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%b-%Y"):
            try:
                return datetime.strptime(txt, fmt).date()
            except ValueError:
                continue
    return date.today()


def norm_settings(raw: Dict[str, Any], overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    s = dict(DEFAULT_SETTINGS)
    for k, v in (raw or {}).items():
        s[k] = v
    if overrides:
        for k, v in overrides.items():
            if v is not None:
                s[k] = v
    s["review_date"] = _parse_date(s.get("review_date"))
    s["service_level"] = _f(s.get("service_level"), 0.95) or 0.95
    s["budget"] = _f(s.get("budget"))
    s["min_days_cover"] = _f(s.get("min_days_cover"), 14.0)
    s["max_days_cover"] = _f(s.get("max_days_cover"), 90.0)
    s["holding_rate"] = _f(s.get("holding_rate"), 0.25)
    s["order_cost"] = _f(s.get("order_cost"), 25.0)
    s["review_period_days"] = _f(s.get("review_period_days"), 7.0)
    s["default_lead_time_days"] = _f(s.get("default_lead_time_days"))
    s["currency"] = str(s.get("currency") or "$")
    return s


def _slope(values: List[float]) -> float:
    """Least squares slope per period."""
    n = len(values)
    if n < 2:
        return 0.0
    xs = list(range(n))
    mx = mean(xs)
    my = mean(values)
    denom = sum((x - mx) ** 2 for x in xs)
    if denom == 0:
        return 0.0
    num = sum((x - mx) * (y - my) for x, y in zip(xs, values))
    return num / denom


def forecast(hist: List[float], daily_demand: Optional[float],
             weekly_demand: Optional[float]) -> Dict[str, Any]:
    """Forecast daily demand and weekly volatility from a sales history."""
    hist = [float(v) for v in (hist or []) if v is not None]
    out: Dict[str, Any] = {
        "forecast_daily": 0.0,
        "mean14": 0.0,
        "recent_mean": 0.0,
        "trend": 0.0,
        "weekly_std": 0.0,
        "points": len(hist),
        "source": "none",
        "volatility_pct": 0.0,
    }
    if hist:
        window = hist[-14:]
        mean14 = mean(window)
        recent = hist[-3:] if len(hist) >= 3 else hist
        recent_mean = mean(recent)
        trend = _slope(window)
        base = 0.6 * mean14 + 0.4 * recent_mean
        value = base + trend * 3.0
        out["forecast_daily"] = max(0.0, round(value, 4))
        out["mean14"] = round(mean14, 4)
        out["recent_mean"] = round(recent_mean, 4)
        out["trend"] = round(trend, 4)
        out["source"] = "history"
        blocks = []
        for i in range(0, len(hist) - 6, 7):
            blocks.append(sum(hist[i:i + 7]))
        if len(blocks) >= 2:
            out["weekly_std"] = round(pstdev(blocks), 4)
        elif len(hist) >= 5:
            out["weekly_std"] = round(pstdev(hist) * math.sqrt(7.0), 4)
        if out["mean14"] > 0:
            out["volatility_pct"] = round(out["weekly_std"] / (out["mean14"] * math.sqrt(7.0)) * 100.0, 2)
    elif daily_demand is not None:
        out["forecast_daily"] = round(max(0.0, float(daily_demand)), 4)
        out["mean14"] = out["forecast_daily"]
        out["recent_mean"] = out["forecast_daily"]
        out["source"] = "stated_daily"
    elif weekly_demand is not None:
        out["forecast_daily"] = round(max(0.0, float(weekly_demand)) / 7.0, 4)
        out["mean14"] = out["forecast_daily"]
        out["recent_mean"] = out["forecast_daily"]
        out["source"] = "stated_weekly"
    return out


def _is_perishable(item: Dict[str, Any]) -> bool:
    cat = (item.get("category") or "").lower()
    name = (item.get("name") or "").lower()
    for hint in PERISHABLE_HINTS:
        if hint in cat:
            return True
    if item.get("shelf_life_days") is not None:
        return True
    return any(hint in name for hint in ("bread", "milk", "cream", "yogurt",
                                         "lettuce", "salad", "sandwich", "soup"))


def compute_item(item: Dict[str, Any], s: Dict[str, Any], z: float) -> Dict[str, Any]:
    """Turn one raw item row into a full planning record."""
    hist = item.get("history") or []
    fc = forecast(hist, item.get("daily_demand"), item.get("weekly_demand"))
    forecast_daily = fc["forecast_daily"]

    lead = item.get("lead_time_days")
    if lead is None and item.get("lead_time_weeks") is not None:
        lead = float(item["lead_time_weeks"]) * 7.0
    if lead is None:
        lead = s["default_lead_time_days"]
    lead = _f(lead)

    on_hand = _f(item.get("on_hand"), 0.0) or 0.0
    on_order = _f(item.get("on_order"), 0.0) or 0.0
    available = on_hand + on_order
    unit_cost = _f(item.get("unit_cost"))
    sale_price = _f(item.get("sale_price"))
    moq = _f(item.get("moq"), 0.0) or 0.0
    case_pack = _f(item.get("case_pack"), 0.0) or 0.0
    shelf_life = _f(item.get("shelf_life_days"))

    weekly_std = fc["weekly_std"]
    if lead is not None and lead > 0:
        safety = z * weekly_std * math.sqrt(lead / 7.0)
        lead_demand = forecast_daily * lead
    else:
        safety = 0.0
        lead_demand = 0.0
    reorder_point = lead_demand + safety
    horizon = (lead or 0.0) + s["review_period_days"]
    shelf_cap = None
    if shelf_life is not None and forecast_daily > 0 and shelf_life > 0:
        shelf_cap = forecast_daily * shelf_life + safety
        horizon = min(horizon, float(shelf_life))
    order_up_to = forecast_daily * horizon + safety

    net_required = max(0.0, reorder_point - available)
    target_qty = max(0.0, order_up_to - available)

    annual_demand = forecast_daily * 365.0
    eoq = 0.0
    if unit_cost and unit_cost > 0 and annual_demand > 0 and s["holding_rate"] > 0 and s["order_cost"] > 0:
        eoq = math.sqrt(2.0 * annual_demand * s["order_cost"] / (s["holding_rate"] * unit_cost))

    if net_required <= 0:
        # Inventory is at or above the reorder point: the policy says do not order.
        qty = 0.0
    elif eoq > 0:
        qty = max(net_required, min(target_qty, eoq))
    else:
        qty = target_qty
    if shelf_cap is not None and available < shelf_cap:
        qty = min(qty, max(0.0, shelf_cap - available))
    qty = round(qty, 4)
    unrounded_qty = qty
    if case_pack > 0 and qty > 0:
        qty = math.ceil(qty / case_pack) * case_pack
    if moq > 0 and qty > 0:
        qty = max(qty, moq)
    qty = round(qty, 4)

    days_cover = (available / forecast_daily) if forecast_daily > 0 else None
    days_cover_on_hand = (on_hand / forecast_daily) if forecast_daily > 0 else None
    review = s["review_date"]
    if days_cover is None:
        stockout_date = None
    else:
        stockout_date = review + timedelta(days=float(days_cover))
    need_by = review + timedelta(days=int(lead)) if lead is not None else None

    if sale_price is not None and sale_price <= 0:
        sale_price = None
    margin = None
    margin_pct = None
    if unit_cost is not None and sale_price is not None:
        margin = round(sale_price - unit_cost, 4)
        if sale_price > 0:
            margin_pct = round((sale_price - unit_cost) / sale_price * 100.0, 2)

    annual_value = round(annual_demand * unit_cost, 2) if unit_cost else None
    order_cost_total = round(qty * unit_cost, 2) if (unit_cost and qty) else 0.0

    short_units = max(0.0, lead_demand - available)
    stockout_imminent = bool(forecast_daily > 0 and lead is not None and lead > 0
                             and available < lead_demand)
    below_rop = bool(forecast_daily > 0 and available < reorder_point)
    overstock = bool(days_cover is not None and days_cover > s["max_days_cover"])
    perish_overstock = bool(shelf_life and days_cover is not None and days_cover > shelf_life)
    declining = bool(fc["mean14"] > 0 and fc["trend"] < -0.12 * fc["mean14"])

    return {
        "sku": item.get("sku") or item.get("name") or "(unnamed)",
        "name": item.get("name") or item.get("sku") or "(unnamed)",
        "category": item.get("category"),
        "supplier": item.get("supplier") or s["default_supplier"],
        "priority": item.get("priority"),
        "on_hand": round(on_hand, 4),
        "on_order": round(on_order, 4),
        "available": round(available, 4),
        "unit_cost": unit_cost,
        "sale_price": sale_price,
        "margin": margin,
        "margin_pct": margin_pct,
        "moq": moq,
        "case_pack": case_pack,
        "shelf_life_days": shelf_life,
        "last_ordered_days_ago": _f(item.get("last_ordered_days_ago")),
        "perishable": _is_perishable(item),
        "lead_time_days": lead,
        "forecast_daily": forecast_daily,
        "forecast_source": fc["source"],
        "mean14": fc["mean14"],
        "recent_mean": fc["recent_mean"],
        "history_points": fc["points"],
        "weekly_std": weekly_std,
        "volatility_pct": fc["volatility_pct"],
        "trend": fc["trend"],
        "safety_stock": round(safety, 4),
        "shelf_cap": None if shelf_cap is None else round(shelf_cap, 4),
        "reorder_point": round(reorder_point, 4),
        "order_up_to": round(order_up_to, 4),
        "net_required": round(net_required, 4),
        "eoq": round(eoq, 4),
        "days_cover": round(days_cover, 2) if days_cover is not None else None,
        "days_cover_on_hand": round(days_cover_on_hand, 2) if days_cover_on_hand is not None else None,
        "stockout_date": stockout_date.isoformat() if stockout_date else None,
        "need_by_date": need_by.isoformat() if need_by else None,
        "short_units": round(short_units, 4),
        "annual_demand": round(annual_demand, 2),
        "annual_value": annual_value,
        "order_qty": qty,
        "order_qty_unrounded": unrounded_qty,
        "order_cost_total": order_cost_total,
        "planned_qty": 0.0,
        "planned_cost": 0.0,
        "deferred": False,
        "defer_reason": None,
        "flags": {
            "stockout_imminent": stockout_imminent,
            "below_rop": below_rop,
            "overstock": overstock,
            "perish_overstock": perish_overstock,
            "declining": declining,
            "missing_lead_time": lead is None,
            "missing_demand": forecast_daily <= 0,
            "missing_cost": unit_cost is None,
            "missing_supplier": not (item.get("supplier") or s["default_supplier"]),
            "no_history": fc["points"] == 0,
            "missing_on_hand": item.get("on_hand") is None,
        },
    }


def classify_abc(plan: List[Dict[str, Any]]) -> None:
    """Assign ABC classes by annual usage value (80 / 95 percent cut-offs)."""
    valued = [p for p in plan if p.get("annual_value")]
    if not valued:
        for p in plan:
            p["abc_class"] = None
        return
    total = sum(p["annual_value"] for p in valued)
    valued.sort(key=lambda p: p["annual_value"], reverse=True)
    cum = 0.0
    for p in valued:
        cum += p["annual_value"]
        share = cum / total if total else 0.0
        if share <= 0.80 or len(valued) == 1:
            cls = "A"
        elif share <= 0.95:
            cls = "B"
        else:
            cls = "C"
        p["abc_class"] = cls


def allocate_budget(plan: List[Dict[str, Any]], budget: Optional[float],
                    s: Dict[str, Any]) -> Dict[str, Any]:
    """Greedily fit the plan inside a cash budget, prioritising margin at risk."""
    lines = [p for p in plan if p["order_qty"] > 0]
    for p in plan:
        p["planned_qty"] = 0.0
        p["planned_cost"] = 0.0
        p["deferred"] = False
        p["defer_reason"] = None
    total = sum(p["order_cost_total"] for p in lines)
    result: Dict[str, Any] = {
        "budget": budget,
        "unconstrained_cost": round(total, 2),
        "allocated_cost": round(total, 2),
        "deferred_items": [],
        "notes": [],
    }
    if not budget or budget <= 0 or total <= budget:
        for p in lines:
            p["planned_qty"] = p["order_qty"]
            p["planned_cost"] = p["order_cost_total"]
        return result

    for p in lines:
        margin = p["margin"] if p["margin"] is not None else 0.0
        p["_value_per_dollar"] = (p["short_units"] * margin) / max(p["order_cost_total"], 0.01)

    remaining = budget
    ordered = sorted(lines, key=lambda p: (p["_value_per_dollar"], p["short_units"]),
                     reverse=True)
    for p in ordered:
        unit_cost = p["unit_cost"] or 0.0
        qty = p["order_qty"]
        cost = p["order_cost_total"]
        if unit_cost <= 0:
            p["planned_qty"] = qty
            p["planned_cost"] = cost
            remaining -= cost
            continue
        if cost <= remaining:
            p["planned_qty"] = qty
            p["planned_cost"] = cost
            remaining -= cost
            continue
        max_units = int(remaining // unit_cost) if unit_cost else 0
        if p["case_pack"] > 0:
            max_units = int(max_units // p["case_pack"]) * p["case_pack"]
        if p["moq"] > 0 and max_units < p["moq"]:
            p["deferred"] = True
            p["defer_reason"] = "budget exhausted and the partial order is below the supplier MOQ"
            result["deferred_items"].append(p["sku"])
            continue
        if max_units <= 0:
            p["deferred"] = True
            p["defer_reason"] = "budget exhausted"
            result["deferred_items"].append(p["sku"])
            continue
        p["planned_qty"] = float(max_units)
        p["planned_cost"] = round(max_units * unit_cost, 2)
        remaining -= p["planned_cost"]
    result["allocated_cost"] = round(sum(p["planned_cost"] for p in plan), 2)
    if result["deferred_items"]:
        result["notes"].append(
            "%d line(s) deferred because the budget cannot fund them." % len(result["deferred_items"]))
    return result


def build_plan(brief: Dict[str, Any], s: Dict[str, Any]) -> List[Dict[str, Any]]:
    sl = s["service_level"]
    if sl and 0.5 < sl < 1.0:
        z = NormalDist().inv_cdf(sl)
    else:
        z = 0.0
    plan = [compute_item(it, s, z) for it in brief["items"]]
    classify_abc(plan)
    return plan


def analyze(brief_text: str, profile: str = "general",
            overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Full analysis: parse -> forecast -> plan -> budget -> findings -> scorecard."""
    parsed = parse_brief(brief_text)
    s = norm_settings(parsed["settings"], overrides)
    plan = build_plan(parsed, s)
    budget_info = allocate_budget(plan, s["budget"], s)
    findings = rules_mod.run_rules(plan, s, budget_info)
    scorecard = scoring_mod.score(plan, findings, s, budget_info, profile)
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "settings": {k: (v.isoformat() if isinstance(v, date) else v)
                     for k, v in s.items()},
        "profile": profile,
        "items": plan,
        "budget": budget_info,
        "findings": findings,
        "scorecard": scorecard,
        "warnings": parsed["warnings"],
        "item_count": len(plan),
        "order_line_count": len([p for p in plan if p["planned_qty"] > 0]),
    }
