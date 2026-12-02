"""Export helpers for restock-forge: Markdown, JSON, CSV and iCalendar."""

from __future__ import annotations

import csv
import io
import json
from datetime import datetime, time, timedelta, timezone
from typing import Any, Dict, List

from .scoring import AXIS_LABELS

FENCE = chr(96) * 3


def _money(value: Any, currency: str = "$") -> str:
    if value is None:
        return "n/a"
    return "%s%s" % (currency, format(float(value), ",.2f"))


def _num(value: Any, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    return format(float(value), ",.%df" % digits)


def to_json(result: Dict[str, Any]) -> str:
    return json.dumps(result, indent=2, default=str)


def _order_lines(result: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [p for p in result["items"] if p.get("planned_qty", 0) > 0]


def to_markdown(result: Dict[str, Any]) -> str:
    s = result["settings"]
    cur = s.get("currency", "$")
    sc = result["scorecard"]
    lines: List[str] = []
    add = lines.append
    add("# Restock plan - %s" % s.get("business_name", "Unnamed business"))
    add("")
    add("- Review date: **%s**" % s.get("review_date"))
    add("- Profile: **%s**" % sc.get("profile_label"))
    add("- Readiness score: **%s/100** (%s)" % (sc["overall"], sc["verdict_label"]))
    add("- Lines analysed: **%d**, order lines produced: **%d**" % (
        result["item_count"], result["order_line_count"]))
    budget = result["budget"]
    if budget.get("budget"):
        add("- Spend: **%s** of a **%s** budget (unconstrained plan %s)" % (
            _money(budget.get("allocated_cost"), cur), _money(budget.get("budget"), cur),
            _money(budget.get("unconstrained_cost"), cur)))
    else:
        add("- Spend: **%s** (no budget set)" % _money(budget.get("allocated_cost"), cur))
    add("")

    add("## Readiness by axis")
    add("")
    add("| Axis | Score | Weight | What it measures |")
    add("| --- | --- | --- | --- |")
    for axis, ax in sc["axes"].items():
        cap = " (capped at %s)" % ax["cap"] if ax["capped"] else ""
        add("| %s | %s%s | %d%% | %s |" % (
            ax["label"], _num(ax["score"], 1), cap, round(ax["weight"] * 100),
            AXIS_LABELS.get(axis, axis)))
    add("")
    if sc["caps"]:
        add("### Structural caps applied")
        add("")
        for cap in sc["caps"]:
            add("- **%s** capped at %s - %s" % (cap["scope"], cap["cap"], cap["reason"]))
        add("")

    add("## Purchase order")
    add("")
    order = _order_lines(result)
    if order:
        add("| SKU | Item | Supplier | Qty | Unit cost | Ext. cost | Need by | Cover now |")
        add("| --- | --- | --- | --- | --- | --- | --- | --- |")
        for p in sorted(order, key=lambda x: -(x.get("planned_cost") or 0)):
            add("| %s | %s | %s | %s | %s | %s | %s | %s days |" % (
                p["sku"], p["name"], p.get("supplier") or "-",
                _num(p["planned_qty"], 0), _money(p["unit_cost"], cur),
                _money(p.get("planned_cost"), cur), p.get("need_by_date") or "-",
                _num(p.get("days_cover"), 1)))
    else:
        add("_No order lines were produced._")
    add("")
    deferred = budget.get("deferred_items") or []
    if deferred:
        add("Deferred for budget: %s" % ", ".join(deferred))
        add("")

    add("## Line detail")
    add("")
    add("| SKU | On hand | On order | Forecast/day | Safety | ROP | Target | Cover | Status |")
    add("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for p in result["items"]:
        status = "order" if p.get("planned_qty", 0) > 0 else (
            "deferred" if p.get("deferred") else "no order")
        add("| %s | %s | %s | %s | %s | %s | %s | %s days | %s |" % (
            p["sku"], _num(p["on_hand"], 0), _num(p["on_order"], 0),
            _num(p["forecast_daily"]), _num(p["safety_stock"]), _num(p["reorder_point"]),
            _num(p["order_up_to"]), _num(p.get("days_cover"), 1), status))
    add("")

    add("## Findings (%d)" % len(result["findings"]))
    add("")
    counts = sc["counts"]
    add("Critical %d / High %d / Medium %d / Low %d" % (
        counts["critical"], counts["high"], counts["medium"], counts["low"]))
    add("")
    for f in result["findings"]:
        add("### [%s] %s" % (f["severity"].upper(), f["title"]))
        add("")
        add("- **Evidence:** %s" % f["evidence"])
        add("- **Why it matters:** %s" % f["why"])
        add("- **Fix:** %s" % f["fix"])
        if f.get("skus"):
            add("- **Lines:** %s" % ", ".join(f["skus"][:12]))
        add("")

    add("## Fix plan (biggest score recovery first)")
    add("")
    add("| # | Fix | Axis | Score points |")
    add("| --- | --- | --- | --- |")
    for i, fx in enumerate(sc["fix_plan"], 1):
        add("| %d | %s | %s | +%s |" % (
            i, fx["title"], fx["axis_label"], _num(fx["gain_points"], 2)))
    add("")
    add("Total available recovery: **+%s points**" % _num(sc["max_fix_gain"], 1))
    add("")
    if result.get("warnings"):
        add("## Warnings")
        add("")
        for wmsg in result["warnings"]:
            add("- %s" % wmsg)
        add("")
    add("---")
    add("")
    add("Generated locally by restock-forge. No data left this machine.")
    return "\n".join(lines)


def to_po_csv(result: Dict[str, Any]) -> str:
    cur = result["settings"].get("currency", "$")
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["sku", "item", "supplier", "order_qty", "unit_cost",
                     "extended_cost", "need_by", "forecast_daily", "days_cover",
                     "margin_pct", "priority"])
    for p in sorted(_order_lines(result), key=lambda x: -(x.get("planned_cost") or 0)):
        writer.writerow([
            p["sku"], p["name"], p.get("supplier") or "",
            int(round(p["planned_qty"])),
            "" if p["unit_cost"] is None else round(p["unit_cost"], 2),
            round(p.get("planned_cost") or 0.0, 2),
            p.get("need_by_date") or "",
            round(p["forecast_daily"], 3),
            "" if p.get("days_cover") is None else round(p["days_cover"], 1),
            "" if p.get("margin_pct") is None else round(p["margin_pct"], 1),
            p.get("priority") or "",
        ])
    return buf.getvalue()


def to_forecast_csv(result: Dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["sku", "item", "category", "supplier", "abc_class", "on_hand",
                     "on_order", "forecast_daily", "weekly_std", "safety_stock",
                     "reorder_point", "order_up_to", "days_cover", "stockout_date",
                     "order_qty", "planned_qty", "planned_cost", "deferred"])
    for p in result["items"]:
        writer.writerow([
            p["sku"], p["name"], p.get("category") or "", p.get("supplier") or "",
            p.get("abc_class") or "", round(p["on_hand"], 2), round(p["on_order"], 2),
            round(p["forecast_daily"], 3), round(p["weekly_std"], 3),
            round(p["safety_stock"], 2), round(p["reorder_point"], 2),
            round(p["order_up_to"], 2),
            "" if p.get("days_cover") is None else round(p["days_cover"], 1),
            p.get("stockout_date") or "", round(p["order_qty"], 2),
            round(p.get("planned_qty") or 0.0, 2),
            round(p.get("planned_cost") or 0.0, 2),
            "yes" if p.get("deferred") else "no",
        ])
    return buf.getvalue()


def _ics_stamp(d: str) -> str:
    return d.replace("-", "") + "T090000Z"


def to_ics(result: Dict[str, Any]) -> str:
    s = result["settings"]
    cur = s.get("currency", "$")
    out: List[str] = []
    out.append("BEGIN:VCALENDAR")
    out.append("VERSION:2.0")
    out.append("PRODID:-//restock-forge//reorder plan//EN")
    out.append("CALSCALE:GREGORIAN")
    review = s.get("review_date") or datetime.now().date().isoformat()
    out.append("BEGIN:VEVENT")
    out.append("UID:review-%s@restock-forge" % review)
    out.append("DTSTAMP:%s" % _ics_stamp(review))
    out.append("DTSTART:%s" % _ics_stamp(review))
    out.append("SUMMARY:Restock review - %s" % s.get("business_name", "inventory"))
    out.append("DESCRIPTION:Review the reorder plan and raise the purchase order.")
    out.append("END:VEVENT")
    for p in _order_lines(result):
        need = p.get("need_by_date")
        if not need:
            continue
        summary = "Order %s %s x%s" % (p["sku"], p["name"], int(round(p["planned_qty"])))
        desc = "Supplier: %s\nCost: %s\nNeed by: %s" % (
            p.get("supplier") or "-", _money(p.get("planned_cost"), cur), need)
        out.append("BEGIN:VEVENT")
        out.append("UID:po-%s-%s@restock-forge" % (p["sku"], need))
        out.append("DTSTAMP:%s" % _ics_stamp(need))
        out.append("DTSTART:%s" % _ics_stamp(need))
        out.append("SUMMARY:%s" % summary)
        out.append("DESCRIPTION:%s" % desc)
        out.append("END:VEVENT")
    out.append("END:VCALENDAR")
    return "\n".join(out) + "\n"
