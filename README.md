# restock-forge

A local-first **inventory reorder and purchase order planner** for small shops, clinics, cafes, workshops and
repair depots. Paste an inventory brief, get back a demand forecast, a reorder point for every line, a
budget-fitted purchase order with need-by dates, and a readiness score that tells you what to fix first.

No API keys. No network calls. No LLM. Everything runs on your machine.

## Why it exists

Every small business buys stock with the same two mistakes:

- **You run out.** A line with 12 days of cover and a 21 day lead time will stock out before the delivery
  lands, and you will not notice until the shelf is empty.
- **You buy too much.** A supplier MOQ, a case pack or a shelf life turns "order what you need" into cash
  sitting on a shelf going stale.

Spreadsheets do not do any of the hard parts: safety stock from a service level, EOQ, MOQ and case pack
rounding, shelf life caps, ABC classification, or fitting a buy inside a cash budget while protecting the
lines that lose the most margin when they are short.

restock-forge does the whole buy in one pass. It is not a tracker and not a dashboard - it produces the
purchase order you would send.

## What it does

1. **Parses a messy brief.** CSV, pipe or tab delimited, forgiving column names (stock, qty_on_hand,
   lead_time, velocity, daily_sales_history...), dashes for blanks, dollar amounts, semicolon separated
   daily sales history.
2. **Forecasts demand.** A weighted blend of the 14 day mean and the 3 day mean, plus a least squares trend,
   with weekly volatility measured from 7 day blocks of the history.
3. **Sizes safety stock.** z from the service level (normal inverse CDF, standard library), scaled by
   weekly volatility and the square root of the lead time.
4. **Computes the reorder maths.** Lead time demand, reorder point, order-up-to level, EOQ blended between
   them, then MOQ and case pack rounding applied on top.
5. **Caps perishables.** For a line with a shelf life the order is limited to what can actually be sold
   inside that shelf life, and an order that would outlast the shelf life is called out.
6. **Fits the budget.** If the full plan costs more than your cash budget, the planner allocates it by
   margin-at-risk per dollar, takes partial orders where the MOQ allows, and names exactly which lines it
   deferred and why.
7. **Explains itself.** Around 35 findings, each carrying the evidence that triggered it, why it matters and
   a concrete fix.
8. **Scores the plan.** A 0-100 readiness score across five axes with named structural caps, and six
   profiles that re-weight those axes for the job you are doing.
9. **Orders the fixes.** A fix plan that promises the exact number of points each fix buys back.
10. **Exports.** Markdown report, JSON bundle, purchase order CSV, forecast CSV and an iCalendar of
    need-by dates.
11. **Remembers.** A SQLite run log with a 1-5 star self rating, a REST API, a CLI and a dark web UI.

## The maths, briefly

| Quantity | Formula |
| --- | --- |
| Daily forecast | 0.6 x mean(last 14 days) + 0.4 x mean(last 3 days) + 3 x trend, floored at zero |
| Weekly volatility | population standard deviation of 7 day blocks of sales |
| Safety stock | z(service_level) x weekly_volatility x sqrt(lead_time_days / 7) |
| Reorder point | forecast x lead_time + safety_stock |
| Order-up-to level | forecast x (lead_time + review_period) + safety_stock, capped by shelf life |
| EOQ | sqrt(2 x annual_demand x order_cost / (holding_rate x unit_cost)) |
| Order quantity | max(net_requirement, min(order_up_to_gap, EOQ)), then case pack, then MOQ |
| Need-by date | review_date + lead_time_days |
| ABC class | cumulative annual usage value at the 80 and 95 percent cut-offs |

Nothing here is a black box: every number in the report traces back to a field in your brief.

## Quick start

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    python3 run.py

Then open http://127.0.0.1:5057

Command line:

    python3 -m restock.cli samples
    python3 -m restock.cli analyze --sample hardware_store --markdown plan.md --po po.csv
    python3 -m restock.cli analyze --file my_brief.txt --profile cash_efficiency --ics dates.ics
    python3 -m restock.cli runs
    python3 -m restock.cli serve --port 5057

## Brief format

    [Settings]
    business_name: Kettle and Nail Hardware
    review_date: 2026-12-01
    service_level: 0.95
    budget: 4000
    max_days_cover: 90
    holding_rate: 0.25
    order_cost: 25
    review_period_days: 7

    [Items]
    sku,name,category,supplier,on_hand,on_order,unit_cost,sale_price,lead_time_days,history,moq,case_pack,shelf_life_days
    HSE-001,Claw hammer,Hand tools,Summit Supply,24,0,12.50,29.99,7,1;2;1;0;2;1,1,1,
    BAK-010,Sourdough loaf,Bakery,Mill Street Bakery,5,0,3.20,7.50,1,4;5;3;4;6;4,12,12,3

Settings are optional; sensible defaults are used for anything you leave out. The history column is a
semicolon separated list of daily sales, oldest first. A shelf life marks a line as perishable. A whole-file
CSV with no section headers works too.

## Readiness score

| Axis | What it measures |
| --- | --- |
| Stockout coverage | how much of the demand the plan actually protects, after ordering |
| Capital efficiency | overstock, perish waste, dead stock, thin margin, cash in the wrong lines |
| Data quality | missing demand, lead time, cost, supplier, history, duplicate and impossible values |
| Supplier resilience | concentration, long lead times, lead time longer than the review cycle |
| Plan quality | can a purchase order actually be raised, and does it fit the budget |

Structural caps stop a brief from scoring well by skipping the hard part: no lead times anywhere caps
coverage at 25, no demand data caps it at 30, one supplier for the whole catalogue caps supplier resilience
at 35, a plan a quarter over budget caps plan quality at 35, and any axis below 25 caps the overall score
at 60. Every cap is explained in the report.

Verdicts: ready_to_order (85 and up), mostly_ready (70 and up), needs_attention (55 and up), needs_work below
that.

## Review profiles

| Profile | Weights: coverage / capital / data / supplier / plan | Use it for |
| --- | --- | --- |
| general | 30 / 20 / 20 / 15 / 15 | the default weekly buy |
| stockout_audit | 50 / 10 / 15 / 10 / 15 | a stockout post mortem |
| cash_efficiency | 15 / 50 / 10 / 10 / 15 | freeing up working capital |
| perishables | 30 / 35 / 15 / 5 / 15 | food and fresh stock |
| supplier_review | 20 / 15 / 15 / 35 / 15 | renegotiating and qualifying suppliers |
| new_store_opening | 30 / 15 / 30 / 10 / 15 | a first buy with weak data |

## REST API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | /api/health | liveness |
| GET | /api/profiles | profiles and their weights |
| GET | /api/samples | built-in sample briefs |
| GET | /api/samples/<id> | one sample brief |
| POST | /api/analyze | body: brief, profile, budget, save - returns the full result |
| POST | /api/export/<format> | markdown, json, po, forecast or ics as a download |
| GET | /api/runs | saved runs |
| POST | /api/runs | analyze and save a run |
| GET | /api/runs/<id> | one saved run with its full result |
| POST | /api/runs/<id>/rate | body: rating, notes |

## Project layout

    restock-forge/
    |-- restock/
    |   |-- parsing.py    brief parsing, column aliases, number cleanup
    |   |-- engine.py     forecast, reorder maths, budget allocation
    |   |-- rules.py      findings with evidence, why and fix
    |   |-- scoring.py    five axes, profiles, structural caps, fix plan
    |   |-- exporters.py  Markdown, JSON, CSV, iCalendar
    |   |-- store.py      SQLite run log
    |   |-- samples.py    six built-in sample briefs
    |   |-- app.py        Flask REST API
    |   '-- cli.py        command line interface
    |-- static/           dark vanilla JS UI
    |-- tests/            42 tests
    |-- samples/          the same six briefs as files
    |-- run.py
    '-- requirements.txt

## Privacy

The brief is parsed in-process and never leaves the machine. There is no telemetry, no analytics and no
outbound request of any kind. The only files written are the SQLite run log under data/ and whatever
exports you ask for.

## Tests

    python3 -m unittest discover -s tests

42 tests cover the parser (aliases, delimiters, dirty values), the forecast and reorder maths, the
perishable cap, budget allocation, every finding carrying evidence, the scorecard bounds and caps, the
export formats, the REST API and the run log.

## Limitations, honestly

- The forecast is a weighted mean plus a trend. It does not know about seasonality, promotions, holidays or
  a launch next month.
- Safety stock uses a normal approximation, so a very lumpy demand series will get a rough answer.
- The planner trusts your lead times. It cannot see a supplier slipping.
- There is no multi-location split, no purchase order workflow, no approval routing and no accounting
  integration. It produces a plan and a CSV.
- The sale price column is optional and is only used for margin and for the budget priority order.

## Licence

MIT.
