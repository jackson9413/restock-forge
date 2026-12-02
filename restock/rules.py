"""Findings rules for restock-forge.

Every finding carries the evidence that triggered it, why it matters and a
concrete fix. Standard library only.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

SEVERITY_POINTS = {"critical": 12, "high": 6, "medium": 3, "low": 1.5}
SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def finding(rule_id: str, severity: str, axis: str, title: str, evidence: str,
            why: str, fix: str, skus: Optional[List[str]] = None,
            detail: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {
        "id": rule_id,
        "severity": severity,
        "severity_points": SEVERITY_POINTS.get(severity, 5),
        "axis": axis,
        "title": title,
        "evidence": evidence,
        "why": why,
        "fix": fix,
        "skus": skus or [],
        "detail": detail or {},
    }


def _money(value: Optional[float], currency: str = "$") -> str:
    if value is None:
        return "n/a"
    return "%s%s" % (currency, format(value, ",.2f"))


def _num(value: Optional[float], digits: int = 2) -> str:
    if value is None:
        return "n/a"
    return format(value, ",.%df" % digits)


def run_rules(plan: List[Dict[str, Any]], s: Dict[str, Any],
              budget_info: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    cur = s.get("currency", "$")
    seen_skus = Counter()
    seen_names = Counter()
    for p in plan:
        seen_skus[p["sku"]] += 1
        if p["name"]:
            seen_names[p["name"].strip().lower()] += 1

    for p in plan:
        sku = p["sku"]
        f = p["flags"]
        lead = p["lead_time_days"]
        fc = p["forecast_daily"]
        cover = p["days_cover"]

        if not sku or sku.startswith("("):
            out.append(finding(
                "missing_sku", "high", "data_quality",
                "Item has no SKU",
                "%s has no sku value, so the order line cannot be raised." % p["name"],
                "Every purchase order line needs a stable code. Names change, codes do not.",
                "Add a sku column and give each item a permanent code before ordering.",
                [sku]))

        if seen_skus[sku] > 1 and sku:
            out.append(finding(
                "duplicate_sku", "high", "data_quality",
                "Duplicate SKU in the brief",
                "%s appears %d times." % (sku, seen_skus[sku]),
                "Duplicate rows double-count demand and order the same item twice.",
                "Merge the rows into one line with the combined on-hand quantity.",
                [sku]))

        if p["name"] and seen_names[p["name"].strip().lower()] > 1:
            out.append(finding(
                "duplicate_name", "medium", "data_quality",
                "Same item name on two lines",
                "%s appears on more than one SKU." % p["name"],
                "Duplicate names usually mean a line was split or copied by mistake.",
                "Confirm whether these are the same product, then merge or rename them.",
                [sku]))

        if f["missing_lead_time"]:
            out.append(finding(
                "missing_lead_time", "high", "data_quality",
                "No lead time on file",
                "%s has no lead time, so the reorder point cannot be computed." % sku,
                "Lead time is the whole basis of a reorder point. Without it you are guessing.",
                "Add lead_time_days from the supplier, then re-run.",
                [sku]))

        if lead == 0 and fc > 0:
            out.append(finding(
                "zero_lead_time", "medium", "data_quality",
                "Lead time of zero with live demand",
                "%s shows a zero lead time and %s units/day of demand." % (sku, _num(fc)),
                "A zero lead time means same-day supply. Most suppliers are not that fast.",
                "Confirm the real lead time in days, including production and transit.",
                [sku]))

        if f["missing_demand"]:
            out.append(finding(
                "missing_demand", "high", "coverage",
                "No demand signal at all",
                "%s has no sales history and no stated demand." % sku,
                "With no demand estimate the planner cannot tell stockout from overstock.",
                "Add a 14 day sales history or a stated daily demand figure.",
                [sku]))

        if f["no_history"] and fc > 0:
            out.append(finding(
                "no_history", "medium", "data_quality",
                "Stated demand with no history to check it against",
                "%s uses a stated daily demand of %s with no sales history." % (sku, _num(fc)),
                "A single stated number carries no volatility, so safety stock comes out zero.",
                "Load at least 14 days of actual sales so the planner can size safety stock.",
                [sku]))

        if p["history_points"] and p["history_points"] < 7:
            out.append(finding(
                "thin_history", "low", "data_quality",
                "Sales history is too short",
                "%s has only %d days of history." % (sku, p["history_points"]),
                "Fewer than a week of sales cannot show a weekly pattern or a spike.",
                "Extend the history window to 14 days or more.",
                [sku]))

        if f["stockout_imminent"]:
            mitigated = (p.get("planned_qty") or 0) >= p["short_units"] - 0.001
            out.append(finding(
                "stockout_before_replenishment",
                "high" if mitigated else "critical", "coverage",
                "Runs out before a resupply can land",
                "%s has %s units available against %s units of lead-time demand." % (
                    sku, _num(p["available"]), _num(fc * (lead or 0))),
                "Stock hits zero before the next delivery arrives, so sales stop.",
                "Order now, raise the safety stock, or find a faster supplier.",
                [sku],
                {"short_units": p["short_units"], "stockout_date": p["stockout_date"]}))

        if f["below_rop"] and not f["stockout_imminent"]:
            covered = (p.get("planned_qty") or 0) > 0
            out.append(finding(
                "below_reorder_point",
                "medium" if covered else "high", "coverage",
                "Below the reorder point",
                "%s has %s units available against a reorder point of %s." % (
                    sku, _num(p["available"]), _num(p["reorder_point"])),
                "Stock is already inside the reorder band, so ordering waits another cycle.",
                "Order the net requirement (%s units) in this cycle." % _num(p["net_required"]),
                [sku]))

        if p["available"] <= 0 and fc > 0:
            covered = (p.get("planned_qty") or 0) > 0
            out.append(finding(
                "out_of_stock",
                "medium" if covered else "high", "coverage",
                "Nothing on hand and nothing inbound",
                "%s has zero available stock against %s units/day of demand." % (sku, _num(fc)),
                "Every day out of stock is a day of lost sales for this line.",
                "Raise the order now; this is the first line on the purchase order.",
                [sku]))

        if p["weekly_std"] > 0 and p["safety_stock"] <= 0:
            out.append(finding(
                "no_safety_stock", "medium", "coverage",
                "No safety stock despite variable demand",
                "%s shows weekly volatility of %s units but zero safety stock." % (
                    sku, _num(p["weekly_std"])),
                "Service level is not being honoured, so every cycle risks a stockout.",
                "Set service_level to 0.95 and make sure lead time is present.",
                [sku]))

        if f["overstock"]:
            out.append(finding(
                "overstock", "high", "capital",
                "Far more cover than needed",
                "%s holds %s days of cover against a %s day ceiling." % (
                    sku, _num(cover), _num(s["max_days_cover"], 0)),
                "Cash is sitting on the shelf earning nothing and blocking the space.",
                "Skip the order and clear the excess, or push the sale.",
                [sku],
                {"days_cover": cover}))

        planned = p.get("planned_qty") or 0.0
        cover_after = None
        if fc > 0:
            cover_after = (p["available"] + planned) / fc
        if f["perish_overstock"] or (cover_after is not None and p["shelf_life_days"]
                                    and cover_after > p["shelf_life_days"]):
            out.append(finding(
                "perish_overstock", "high", "capital",
                "Stock will expire before it sells",
                "%s has %s days of cover%s against a %s day shelf life." % (
                    sku, _num(cover),
                    (" and %s days after this order" % _num(cover_after, 1))
                    if (cover_after is not None and planned > 0) else "",
                    _num(p["shelf_life_days"], 0)),
                "Perishables bought beyond their shelf life are written off, not sold.",
                "Order only the short horizon, or cut the shelf life expectation.",
                [sku]))

        if p["perishable"] and p["shelf_life_days"] is None:
            out.append(finding(
                "perish_without_shelf_life", "medium", "data_quality",
                "Perishable line with no shelf life",
                "%s sits in category '%s' but has no shelf_life_days." % (sku, p["category"]),
                "Without a shelf life the planner cannot tell waste from healthy cover.",
                "Add shelf_life_days for perishable lines.",
                [sku]))

        if fc <= 0 and p["on_hand"] > 0:
            out.append(finding(
                "dead_stock", "medium", "capital",
                "Stock with no recorded demand",
                "%s holds %s units but shows no demand at all." % (sku, _num(p["on_hand"], 0)),
                "Money on a shelf nobody is buying from is the most expensive stock you can hold.",
                "Check whether the line really sold nothing, then clear it or re-record the demand.",
                [sku]))

        if f["declining"]:
            out.append(finding(
                "declining_demand", "medium", "capital",
                "Demand is trending down",
                "%s demand trend is %s units/day while mean cover is %s units/day." % (
                    sku, _num(p["trend"]), _num(p["forecast_daily"])),
                "Ordering to the old run rate ties up cash in a slow-moving line.",
                "Order down to the new run rate and re-baseline the reorder point.",
                [sku]))

        if p["forecast_daily"] > 0 and p["mean14"] > 0 and p["recent_mean"] > 2 * p["mean14"]:
            out.append(finding(
                "demand_spike", "medium", "coverage",
                "Recent spike is above the forecast",
                "%s last three days averaged %s units/day against a %s unit/day mean." % (
                    sku, _num(p["recent_mean"]), _num(p["mean14"])),
                "A spike the forecast does not capture shows up as a stockout next week.",
                "Raise the forecast for this line or add a little extra cover now.",
                [sku]))

        if p["moq"] > 0 and p["order_qty"] > 0 and p["order_up_to"] > 0:
            if p["order_qty"] > p["order_up_to"] * 1.4:
                out.append(finding(
                    "moq_forces_overorder", "medium", "capital",
                    "Supplier MOQ forces an over-order",
                    "%s has a MOQ of %s units but only needs %s units to reach the target level." % (
                        sku, _num(p["moq"]), _num(p["order_up_to"])),
                    "The over-ordered units are cash that will sit as excess cover.",
                    "Order the MOQ with a supplier that accepts smaller quantities, or drop the line.",
                    [sku]))

        if p["case_pack"] > 1 and p["order_qty_unrounded"] > 0:
            waste = (p["order_qty"] - p["order_qty_unrounded"]) / max(p["order_qty"], 1.0)
            if waste > 0.2:
                out.append(finding(
                    "case_pack_waste", "low", "capital",
                    "Case pack rounding adds waste",
                    "%s rounds from %s to %s units (case pack %s)." % (
                        sku, _num(p["order_qty_unrounded"]), _num(p["order_qty"]),
                        _num(p["case_pack"], 0)),
                    "Rounding to a full case is normal, but a fifth of the line is dead stock.",
                    "Use the leftover for a bundle, an internal transfer or a future order.",
                    [sku]))

        if p["on_hand"] < 0:
            out.append(finding(
                "negative_on_hand", "medium", "data_quality",
                "Negative stock on hand",
                "%s shows %s units on hand." % (sku, _num(p["on_hand"], 0)),
                "Negative stock means a counting error or an unrecorded return.",
                "Recount the shelf and correct the on-hand figure.",
                [sku]))

        if f.get("missing_on_hand"):
            out.append(finding(
                "missing_on_hand", "medium", "data_quality",
                "On-hand quantity is missing",
                "%s has no on_hand value, so it is treated as zero." % sku,
                "A blank on-hand field usually means the count was never taken, not that the shelf is empty.",
                "Count the shelf and fill in on_hand before ordering.",
                [sku]))

        if p["unit_cost"] is not None and p["unit_cost"] <= 0:
            out.append(finding(
                "zero_unit_cost", "medium", "capital",
                "Unit cost of zero",
                "%s has a unit cost of %s." % (sku, _num(p["unit_cost"])),
                "A zero cost hides the real cash in the order and breaks the budget.",
                "Fill in the true purchase cost from the last invoice.",
                [sku]))

        if f["missing_cost"]:
            out.append(finding(
                "missing_cost", "medium", "capital",
                "No unit cost",
                "%s has no unit_cost, so the order line cannot be priced." % sku,
                "Without cost you cannot total the order, budget it, or spot a bad margin.",
                "Add unit_cost from the last invoice or the supplier price list.",
                [sku]))

        if p["margin"] is not None and p["margin"] < 0:
            out.append(finding(
                "negative_margin", "high", "capital",
                "Sells below cost",
                "%s sells at %s against a cost of %s." % (
                    sku, _num(p["sale_price"]), _num(p["unit_cost"])),
                "Every unit sold loses money, and a reorder makes the loss bigger.",
                "Fix the price or stop buying the line.",
                [sku]))
        elif p["margin_pct"] is not None and p["margin_pct"] < 15:
            out.append(finding(
                "thin_margin", "medium", "capital",
                "Thin margin",
                "%s margin is %s%% (%s on %s cost)." % (
                    sku, _num(p["margin_pct"]), _num(p["margin"]), _num(p["unit_cost"])),
                "Thin margins are eaten alive by shrinkage, spoilage and price rises.",
                "Renegotiate the cost, lift the price, or keep cover tight on this line.",
                [sku]))

        if p["sale_price"] is None:
            out.append(finding(
                "missing_sale_price", "low", "capital",
                "No sale price",
                "%s has no sale_price, so the margin is unknown." % sku,
                "Without a price the planner cannot rank lines by the margin at risk.",
                "Add sale_price so the budget prioritises the lines worth protecting.",
                [sku]))

        if f["missing_supplier"]:
            out.append(finding(
                "missing_supplier", "high", "plan_quality",
                "No supplier on the line",
                "%s has no supplier, so no purchase order can be raised." % sku,
                "A reorder plan without a supplier is a list, not an action.",
                "Add the supplier or set default_supplier in the settings block.",
                [sku]))

        if p["on_order"] > p["order_up_to"] > 0:
            out.append(finding(
                "on_order_exceeds_need", "medium", "capital",
                "Inbound stock is more than needed",
                "%s has %s units inbound against a target level of %s." % (
                    sku, _num(p["on_order"]), _num(p["order_up_to"])),
                "Buying more would pile inventory on top of stock you already own.",
                "Cancel or defer the inbound quantity before ordering again.",
                [sku]))

        if lead is not None and lead > 21:
            out.append(finding(
                "long_lead_time", "medium", "supplier",
                "Long lead time",
                "%s has a %s day lead time." % (sku, _num(lead, 0)),
                "Long lead times need bigger safety stock and earlier ordering.",
                "Raise the service level for this line or find a closer supplier.",
                [sku]))

        if lead is not None and s["review_period_days"] > 0 and lead > 2 * s["review_period_days"]:
            out.append(finding(
                "lead_exceeds_review_cycle", "medium", "supplier",
                "Lead time is more than two review cycles",
                "%s lead time is %s days against a %s day review cycle." % (
                    sku, _num(lead, 0), _num(s["review_period_days"], 0)),
                "A weekly review cannot manage a lead time this long without data.",
                "Review this line daily, or move it to a forward-buy plan.",
                [sku]))

        if p["last_ordered_days_ago"] is not None and p["last_ordered_days_ago"] > 180 and fc > 0:
            out.append(finding(
                "stale_last_order", "low", "supplier",
                "Nothing ordered in a long time",
                "%s was last ordered %s days ago and still shows %s units/day of demand." % (
                    sku, _num(p["last_ordered_days_ago"], 0), _num(fc)),
                "A long gap often means the demand figure is stale too.",
                "Re-check the demand history before trusting this line.",
                [sku]))

    # ---- aggregate rules -------------------------------------------------
    budget = budget_info.get("budget")
    unconstrained = budget_info.get("unconstrained_cost") or 0.0
    if budget and unconstrained > budget:
        over = unconstrained - budget
        pct = over / budget * 100.0 if budget else 0.0
        out.append(finding(
            "budget_overrun", "high", "plan_quality",
            "Full plan is over budget",
            "The full plan costs %s against a %s budget (%s over)." % (
                _money(unconstrained, cur), _money(budget, cur), _num(pct, 1) + "%"),
            "Ordering the full plan breaks the cash plan for the period.",
            "Use the trimmed purchase order the planner produced, or raise the budget.",
            [],
            {"overage": round(over, 2)}))

    deferred = budget_info.get("deferred_items") or []
    if deferred:
        out.append(finding(
            "deferred_lines", "high", "plan_quality",
            "Lines deferred for budget",
            "%d line(s) could not be funded: %s." % (len(deferred), ", ".join(deferred[:8])),
            "Deferred lines are the ones most likely to stock out first.",
            "Cover them by moving budget from slow C-class lines, or by expediting.",
            deferred[:20]))

    if budget and unconstrained > budget * 2:
        out.append(finding(
            "budget_much_too_small", "critical", "plan_quality",
            "Budget cannot fund the plan at all",
            "The plan needs %s but only %s is available." % (
                _money(unconstrained, cur), _money(budget, cur)),
            "Most of the catalogue goes uncovered, and the stockout risk is across the board.",
            "Raise the budget, split the buy across two cycles, or cut the tail of slow movers.",
            []))

    spend_by_supplier: Dict[str, float] = defaultdict(float)
    item_count_by_supplier: Counter = Counter()
    for p in plan:
        sup = p.get("supplier")
        if sup:
            spend_by_supplier[sup] += p.get("planned_cost") or 0.0
            item_count_by_supplier[sup] += 1
    total_spend = sum(spend_by_supplier.values())
    catalogue_total = max(1, len(plan))
    if total_spend > 0:
        for sup, spend in sorted(spend_by_supplier.items(), key=lambda kv: -kv[1]):
            share = spend / total_spend * 100.0
            catalogue_share = item_count_by_supplier[sup] / float(catalogue_total) * 100.0
            if share > 40 and catalogue_share > 40 and len(spend_by_supplier) > 1:
                out.append(finding(
                    "supplier_concentration", "medium", "supplier",
                    "Spend is concentrated on one supplier",
                    "%s takes %s of planned spend (%s%%) and supplies %s%% of the lines." % (
                        sup, _money(spend, cur), _num(share, 1), _num(catalogue_share, 1)),
                    "One supplier holding most of the spend means one late delivery hits everything.",
                    "Qualify a second source for the biggest lines.",
                    []))

    if plan:
        c_items = [p for p in plan if p.get("abc_class") == "C"]
        c_spend = sum(p.get("planned_cost") or 0.0 for p in c_items)
        if total_spend > 0 and c_spend / total_spend > 0.10 and c_spend > 0:
            out.append(finding(
                "c_class_dominates", "low", "capital",
                "Slow movers are taking the budget",
                "C class lines take %s of planned spend (%s%%)." % (
                    _money(c_spend, cur), _num(c_spend / total_spend * 100.0, 1)),
                "The cheapest lines to hold are usually the slowest to sell.",
                "Cut cover on C class lines and put the budget behind A class demand.",
                [p["sku"] for p in c_items][:20]))

    if plan and all(p["flags"]["missing_demand"] for p in plan):
        out.append(finding(
            "no_demand_anywhere", "critical", "coverage",
            "No demand data anywhere in the brief",
            "None of the %d lines carries a sales history or a stated demand." % len(plan),
            "Without demand the planner cannot tell what to order, so it will order everything.",
                "Export 14 days of sales per line and paste them back in.",
            []))

    if not plan:
        out.append(finding(
            "empty_brief", "critical", "data_quality",
            "No item rows found",
            "The brief contained no item rows.",
            "There is nothing to plan without stock lines.",
            "Add an [Items] section with a header row and one row per SKU.",
            []))

    sl = s.get("service_level")
    if sl is None or not (0.5 < sl < 1.0):
        out.append(finding(
            "service_level_invalid", "medium", "data_quality",
            "Service level is not usable",
            "service_level is %s, which cannot be turned into a safety factor." % sl,
            "Safety stock is sized from the service level, so a bad value silently removes it.",
            "Set service_level to 0.95 for a normal small business.",
            []))

    out.sort(key=lambda f: (SEVERITY_ORDER.get(f["severity"], 9), f["id"]))
    return out
