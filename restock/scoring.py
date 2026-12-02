"""Scorecard, profiles and fix plan for restock-forge."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

AXIS_LABELS = {
    "coverage": "Stockout coverage",
    "capital": "Capital efficiency",
    "data_quality": "Data quality",
    "supplier": "Supplier resilience",
    "plan_quality": "Plan quality",
}

PROFILES: Dict[str, Dict[str, float]] = {
    "general": {"coverage": 0.30, "capital": 0.20, "data_quality": 0.20,
                "supplier": 0.15, "plan_quality": 0.15},
    "stockout_audit": {"coverage": 0.50, "capital": 0.10, "data_quality": 0.15,
                       "supplier": 0.10, "plan_quality": 0.15},
    "cash_efficiency": {"coverage": 0.15, "capital": 0.50, "data_quality": 0.10,
                        "supplier": 0.10, "plan_quality": 0.15},
    "perishables": {"coverage": 0.30, "capital": 0.35, "data_quality": 0.15,
                    "supplier": 0.05, "plan_quality": 0.15},
    "supplier_review": {"coverage": 0.20, "capital": 0.15, "data_quality": 0.15,
                        "supplier": 0.35, "plan_quality": 0.15},
    "new_store_opening": {"coverage": 0.30, "capital": 0.15, "data_quality": 0.30,
                           "supplier": 0.10, "plan_quality": 0.15},
}

VERDICTS = [
    (85.0, "ready_to_order", "Ready to order"),
    (70.0, "mostly_ready", "Mostly ready"),
    (55.0, "needs_attention", "Needs attention"),
    (0.0, "needs_work", "Needs work"),
]


def _pct(count: int, total: int) -> float:
    """Share of items as a fraction between 0 and 1."""
    if total <= 0:
        return 0.0
    return count / float(total)


def _base_scores(plan: List[Dict[str, Any]], s: Dict[str, Any],
                 budget_info: Dict[str, Any]) -> Dict[str, float]:
    """Penalty scores per axis before findings are applied."""
    total = len(plan)
    if total == 0:
        return {a: 100.0 for a in AXIS_LABELS}

    stockout = [p for p in plan if p["flags"]["stockout_imminent"]]
    below = [p for p in plan if p["flags"]["below_rop"]]
    oos = [p for p in plan if p["available"] <= 0 and p["forecast_daily"] > 0]
    no_demand = [p for p in plan if p["flags"]["missing_demand"]]
    over = [p for p in plan if p["flags"]["overstock"]]
    perish_over = [p for p in plan if p["flags"]["perish_overstock"]]
    no_cost = [p for p in plan if p["flags"]["missing_cost"]]
    dead = [p for p in plan if p["forecast_daily"] <= 0 and p["on_hand"] > 0]
    missing_core = [p for p in plan if (
        p["flags"]["missing_demand"] or p["flags"]["missing_lead_time"]
        or p["flags"]["missing_cost"] or p["flags"]["missing_supplier"])]
    no_history = [p for p in plan if p["flags"]["no_history"]]
    missing_supplier = [p for p in plan if p["flags"]["missing_supplier"]]
    long_lead = [p for p in plan if (p["lead_time_days"] or 0) > 21]
    lead_vs_review = [p for p in plan if (
        p["lead_time_days"] is not None and s["review_period_days"]
        and p["lead_time_days"] > 2 * s["review_period_days"])]
    no_need_by = [p for p in plan if p["need_by_date"] is None]

    budget = budget_info.get("budget")
    unconstrained = budget_info.get("unconstrained_cost") or 0.0
    overrun_ratio = 0.0
    if budget and budget > 0:
        overrun_ratio = max(0.0, (unconstrained - budget) / budget)
    deferred = len(budget_info.get("deferred_items") or [])

    spend_by_supplier: Dict[str, float] = {}
    items_by_supplier: Dict[str, int] = {}
    for p in plan:
        sup = p.get("supplier")
        if sup:
            spend_by_supplier[sup] = spend_by_supplier.get(sup, 0.0) + (p.get("planned_cost") or 0.0)
            items_by_supplier[sup] = items_by_supplier.get(sup, 0) + 1
    total_spend = sum(spend_by_supplier.values())
    concentration = 0.0
    if total_spend > 0 and len(spend_by_supplier) > 1:
        concentration = max(spend_by_supplier.values()) / total_spend * 100.0
    catalogue_concentration = 0.0
    if items_by_supplier and len(items_by_supplier) > 1:
        catalogue_concentration = max(items_by_supplier.values()) / float(total) * 100.0

    still_short = [p for p in plan if p["flags"]["stockout_imminent"]
                   and (p.get("planned_qty") or 0) < p["short_units"] - 0.001]
    uncovered = [p for p in plan if p["flags"]["stockout_imminent"]
                 and (p.get("planned_qty") or 0) <= 0]
    coverage = 100.0
    coverage -= _pct(len(still_short), total) * 35.0
    coverage -= _pct(len(no_demand), total) * 20.0

    capital = 100.0
    capital -= _pct(len(over), total) * 35.0
    capital -= _pct(len(perish_over), total) * 25.0
    capital -= _pct(len(no_cost), total) * 20.0
    capital -= _pct(len(dead), total) * 15.0
    capital -= min(40.0, overrun_ratio * 100.0 * 0.6)

    data_quality = 100.0
    data_quality -= _pct(len(missing_core), total) * 45.0
    data_quality -= _pct(len(no_history), total) * 15.0

    supplier = 100.0
    supplier -= max(0.0, catalogue_concentration - 50.0) * 0.9
    supplier -= max(0.0, concentration - 60.0) * 0.5
    supplier -= _pct(len(long_lead), total) * 30.0
    supplier -= _pct(len(lead_vs_review), total) * 10.0

    plan_quality = 100.0
    plan_quality -= _pct(len(missing_supplier), total) * 35.0
    plan_quality -= min(45.0, overrun_ratio * 100.0 * 0.9)
    plan_quality -= _pct(deferred, total) * 25.0
    plan_quality -= _pct(len(no_need_by), total) * 10.0

    return {
        "coverage": max(0.0, coverage),
        "capital": max(0.0, capital),
        "data_quality": max(0.0, data_quality),
        "supplier": max(0.0, supplier),
        "plan_quality": max(0.0, plan_quality),
    }


def _structural_caps(plan: List[Dict[str, Any]], findings: List[Dict[str, Any]],
                     s: Dict[str, Any],
                     budget_info: Dict[str, Any]) -> List[Dict[str, Any]]:
    caps: List[Dict[str, Any]] = []
    if not plan:
        caps.append({"scope": "overall", "cap": 10,
                     "reason": "The brief has no item rows, so nothing can be planned."})
        return caps

    if all(p["flags"]["missing_lead_time"] for p in plan):
        caps.append({"scope": "coverage", "cap": 25,
                     "reason": "No line carries a lead time, so coverage cannot be computed."})
        caps.append({"scope": "overall", "cap": 45,
                     "reason": "No lead times anywhere in the brief."})
    if all(p["flags"]["missing_demand"] for p in plan):
        caps.append({"scope": "coverage", "cap": 30,
                     "reason": "No demand data anywhere, so a stockout plan cannot be trusted."})
        caps.append({"scope": "overall", "cap": 50,
                     "reason": "No demand data anywhere in the brief."})
    if all(p["flags"]["missing_cost"] for p in plan):
        caps.append({"scope": "capital", "cap": 35,
                     "reason": "No costs anywhere, so cash impact cannot be measured."})
        caps.append({"scope": "overall", "cap": 65,
                     "reason": "No costs anywhere in the brief."})
    if all(p["flags"]["missing_supplier"] for p in plan):
        caps.append({"scope": "plan_quality", "cap": 40,
                     "reason": "No suppliers anywhere, so no purchase order can be raised."})
        caps.append({"scope": "overall", "cap": 62,
                     "reason": "No suppliers anywhere in the brief."})

    budget = budget_info.get("budget")
    unconstrained = budget_info.get("unconstrained_cost") or 0.0
    if budget and budget > 0 and unconstrained > budget * 1.25:
        caps.append({"scope": "plan_quality", "cap": 35,
                     "reason": "The plan runs more than a quarter over budget."})
        caps.append({"scope": "overall", "cap": 58,
                     "reason": "The plan runs more than a quarter over budget."})

    no_history_share = _pct(len([p for p in plan if p["flags"]["no_history"]]), len(plan)) * 100.0
    if no_history_share > 50:
        caps.append({"scope": "data_quality", "cap": 40,
                     "reason": "More than half the lines have no sales history."})

    criticals = [f for f in findings if f["severity"] == "critical"]
    if len(criticals) >= 3:
        caps.append({"scope": "overall", "cap": 60,
                     "reason": "%d critical findings are open." % len(criticals)})
    crit_coverage = [f for f in criticals if f["axis"] == "coverage"]
    if len(crit_coverage) >= 2:
        caps.append({"scope": "coverage", "cap": 50,
                     "reason": "%d lines are critically short on cover." % len(crit_coverage)})

    still_short = [p for p in plan if p["flags"]["stockout_imminent"]
                   and (p.get("planned_qty") or 0) < p["short_units"] - 0.001]
    if still_short:
        caps.append({"scope": "coverage", "cap": 55,
                     "reason": "%d line(s) stay short even after this plan." % len(still_short)})

    suppliers = sorted({p.get("supplier") for p in plan if p.get("supplier")})
    if len(suppliers) == 1 and len(plan) > 1:
        caps.append({"scope": "supplier", "cap": 35,
                     "reason": "Every line comes from one supplier (%s)." % suppliers[0]})
        caps.append({"scope": "overall", "cap": 62,
                     "reason": "Every line comes from one supplier."})
    return caps


def score(plan: List[Dict[str, Any]], findings: List[Dict[str, Any]],
          s: Dict[str, Any], budget_info: Dict[str, Any],
          profile: str = "general") -> Dict[str, Any]:
    weights = dict(PROFILES.get(profile) or PROFILES["general"])
    base = _base_scores(plan, s, budget_info)

    penalty = {a: 0.0 for a in AXIS_LABELS}
    for f in findings:
        penalty[f["axis"]] = penalty.get(f["axis"], 0.0) + f["severity_points"]

    axes: Dict[str, Any] = {}
    for axis, label in AXIS_LABELS.items():
        raw = max(0.0, min(100.0, base[axis] - penalty.get(axis, 0.0)))
        axes[axis] = {
            "axis": axis,
            "label": label,
            "weight": weights.get(axis, 0.0),
            "base_score": round(base[axis], 1),
            "finding_penalty": round(penalty.get(axis, 0.0), 1),
            "score": round(raw, 1),
            "cap": None,
            "capped": False,
        }

    caps = _structural_caps(plan, findings, s, budget_info)
    overall_cap = None
    for cap in caps:
        scope = cap["scope"]
        if scope == "overall":
            overall_cap = cap["cap"] if overall_cap is None else min(overall_cap, cap["cap"])
            continue
        ax = axes.get(scope)
        if ax is not None:
            if ax["cap"] is None or cap["cap"] < ax["cap"]:
                ax["cap"] = cap["cap"]
    for axis, ax in axes.items():
        if ax["cap"] is not None and ax["score"] > ax["cap"]:
            ax["score"] = float(ax["cap"])
            ax["capped"] = True

    weak_axes = [a for a in axes if axes[a]["score"] < 25]
    if weak_axes:
        caps.append({"scope": "overall", "cap": 60,
                     "reason": "%s scored below 35, so the overall plan cannot be trusted."
                               % ", ".join(AXIS_LABELS.get(a, a) for a in weak_axes)})
        overall_cap = 60 if overall_cap is None else min(overall_cap, 60)

    overall = sum(axes[a]["score"] * axes[a]["weight"] for a in axes)
    overall = round(overall, 1)
    if overall_cap is not None and overall > overall_cap:
        overall = float(overall_cap)

    verdict = VERDICTS[-1][1]
    verdict_label = VERDICTS[-1][2]
    for threshold, key, label in VERDICTS:
        if overall >= threshold:
            verdict, verdict_label = key, label
            break

    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1

    fix_plan = _fix_plan(findings, axes, weights)

    return {
        "profile": profile,
        "profile_label": profile.replace("_", " "),
        "weights": weights,
        "axes": axes,
        "overall": overall,
        "verdict": verdict,
        "verdict_label": verdict_label,
        "caps": caps,
        "counts": counts,
        "fix_plan": fix_plan,
        "max_fix_gain": round(sum(f["gain_points"] for f in fix_plan), 1),
    }


def _fix_plan(findings: List[Dict[str, Any]], axes: Dict[str, Any],
              weights: Dict[str, float]) -> List[Dict[str, Any]]:
    """Order the findings by the score each fix buys back."""
    simulated = {a: axes[a]["score"] for a in axes}
    rows: List[Dict[str, Any]] = []
    ordered = sorted(
        findings,
        key=lambda f: (f["severity_points"] * weights.get(f["axis"], 0.0),
                       f["axis"], f["id"]),
        reverse=True)
    cumulative = 0.0
    for f in ordered:
        axis = f["axis"]
        if axis not in simulated:
            continue
        before = simulated[axis]
        after = min(100.0, before + f["severity_points"])
        simulated[axis] = after
        gain = round((after - before) * weights.get(axis, 0.0), 2)
        cumulative = round(cumulative + gain, 2)
        rows.append({
            "id": f["id"],
            "title": f["title"],
            "severity": f["severity"],
            "axis": axis,
            "axis_label": AXIS_LABELS.get(axis, axis),
            "evidence": f["evidence"],
            "why": f["why"],
            "fix": f["fix"],
            "skus": f["skus"],
            "gain_points": gain,
            "cumulative_gain": cumulative,
        })
    return rows
