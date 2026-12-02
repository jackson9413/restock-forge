"""Built-in sample briefs for restock-forge."""

from __future__ import annotations

from typing import Dict, List

HARDWARE = """[Settings]
business_name: Kettle & Nail Hardware
review_date: 2026-12-01
service_level: 0.95
budget: 4000
max_days_cover: 90
holding_rate: 0.25
order_cost: 25
review_period_days: 7

[Items]
sku,name,category,supplier,on_hand,on_order,unit_cost,sale_price,lead_time_days,daily_demand,history,moq,case_pack,shelf_life_days
HSE-001,Claw hammer,Hand tools,Summit Supply,24,0,12.50,29.99,7,,1;2;1;0;2;1;1;3;2;1;1;2;1;2,1,1,
HSE-002,Screwdriver set,Hand tools,Summit Supply,18,0,9.75,22.50,7,,0;1;1;0;1;2;1;0;1;1;0;1;1;1,1,1,
ELC-010,20m extension lead,Electrical,VoltEdge,23,0,18.00,44.00,10,,2;3;1;2;2;4;2;3;1;2;2;3;2;2,2,2,
ELC-015,Outdoor socket,Electrical,VoltEdge,12,0,22.50,54.00,10,,1;0;1;0;1;1;0;1;0;0;1;1;0;1,1,1,
FST-100,Wood screws box,Fixings,Fastenal Co,33,0,6.20,11.99,5,,7;6;8;5;7;6;6;7;5;6;7;6;8;6,5,10,
FST-110,Wall plugs box,Fixings,Fastenal Co,25,0,4.10,8.50,5,,9;10;8;9;9;11;8;9;10;9;8;9;9;10,10,20,
PNT-200,Interior emulsion 5L,Paint,ColourWorks,12,0,24.00,49.00,14,,2;1;1;2;1;1;2;1;1;2;1;1;2;1,1,1,
PNT-205,Brush 100mm,Paint,ColourWorks,65,0,3.40,9.99,14,,2;2;3;2;2;1;2;2;3;2;2;2;1;2,6,6,
"""

CAFE = """[Settings]
business_name: Corner Slice Bakery
review_date: 2026-12-01
service_level: 0.90
budget: 1200
max_days_cover: 21
holding_rate: 0.35
order_cost: 15
review_period_days: 7

[Items]
sku,name,category,supplier,on_hand,on_order,unit_cost,sale_price,lead_time_days,daily_demand,history,moq,case_pack,shelf_life_days
BAK-010,Sourdough loaf,Bakery,Mill Street Bakery,5,0,3.20,7.50,1,,4;5;3;4;6;4;5;3;4;5;4;3;4;5,12,12,3
BAK-020,Rye loaf,Bakery,Mill Street Bakery,2,0,3.80,8.50,1,,2;3;2;1;2;3;2;3;2;2;1;2;3;2,6,6,4
BAK-030,Brioche buns tray,Bakery,Mill Street Bakery,6,0,8.50,19.00,1,,6;7;5;6;8;6;7;5;6;7;6;5;6;7,6,6,2
FLR-100,Strong white flour,Ingredients,Bulk Foods Co,22,0,1.10,2.40,5,,5;4;6;5;5;4;5;6;4;5;5;6;5;4,25,25,
FLR-110,Butter 250g,Ingredients,Dairy Direct,11,0,2.60,5.50,4,,3;3;2;3;4;3;2;3;3;2;3;3;2;3,12,12,30
FLR-120,Dark chocolate 1kg,Ingredients,Bulk Foods Co,6,0,7.80,16.00,7,,1;1;2;1;1;1;2;1;1;1;1;2;1;1,4,4,180
PKG-200,Paper bag medium,Packaging,PackRight,120,0,0.12,0.35,3,,30;28;32;30;29;31;30;28;30;30;32;29;30;30,100,100,
PKG-210,Food-safe glove box,Packaging,PackRight,4,0,6.80,13.50,5,,1;1;0;1;1;1;1;0;1;1;1;0;1;1,4,4,
"""

CLINIC = """[Settings]
business_name: Northgate Family Clinic
review_date: 2026-12-01
service_level: 0.97
budget: 2600
max_days_cover: 60
holding_rate: 0.22
order_cost: 40
review_period_days: 7

[Items]
sku,name,category,supplier,on_hand,on_order,unit_cost,sale_price,lead_time_days,daily_demand,history,moq,case_pack,shelf_life_days
CON-100,Nitrile gloves box,Consumables,MedSupply Direct,55,0,9.40,0,14,,2;2;3;2;2;1;2;3;2;2;2;3;2;2;2,10,10,
CON-110,Surgical mask box,Consumables,MedSupply Direct,22,0,7.20,0,14,,1;1;1;2;1;1;1;1;2;1;1;1;1;1,5,5,
CON-120,Alcohol prep pads box,Consumables,MedSupply Direct,38,0,3.10,0,21,,1;2;1;2;1;1;2;1;1;2;1;1;2;1,10,10,
INJ-200,Saline flush 10ml,Injectables,MedSupply Direct,40,0,0.85,0,10,,4;3;5;4;4;3;4;5;4;3;4;4;5;4,50,50,
INJ-210,Adhesive bandage pack,Injectables,MedSupply Direct,8,0,6.40,0,10,,1;1;1;0;1;1;1;1;1;1;1;1;1;1,5,5,
PPR-300,A4 paper ream,Admin,Office Depot,22,0,4.10,0,5,,1;1;1;1;1;1;1;1;1;1;1;1;1;1,10,10,
PPR-310,Toner cartridge,Admin,Office Depot,2,0,58.00,0,14,,0;1;0;1;0;1;1;0;1;0;1;0;1;0,1,1,
"""

BUDGET_CRUNCH = """[Settings]
business_name: Pilgrim Trading Post
review_date: 2026-12-01
service_level: 0.95
budget: 350
max_days_cover: 60
holding_rate: 0.30
order_cost: 30
review_period_days: 7

[Items]
sku,name,category,supplier,on_hand,on_order,unit_cost,sale_price,lead_time_days,daily_demand,history,moq,case_pack,shelf_life_days
OUT-100,Cotton t-shirt,Apparel,Northern Mills,3,0,6.50,18.00,21,,2;3;1;2;4;2;3;2;1;3;2;2;3;2,12,12,
OUT-110,Wool scarf,Apparel,Northern Mills,1,0,11.00,32.00,28,,1;0;1;2;1;1;0;1;2;1;0;1;1;1,6,6,
OUT-200,Leather belt,Accessories,Northern Mills,0,0,14.00,39.00,28,,1;1;0;2;1;1;1;0;1;2;1;1;0;1,6,6,
OUT-210,Candle set,Home,Homefolk Supply,9,0,7.20,22.00,14,,2;1;2;1;3;2;1;2;2;1;2;1;3;2,4,4,
OUT-220,Wool blanket,Home,Homefolk Supply,4,0,22.00,58.00,18,,1;1;1;0;1;2;1;1;0;1;1;1;2;1,4,4,
"""

SINGLE_SUPPLIER = """[Settings]
business_name: Bridgeport Repair Depot
review_date: 2026-12-01
service_level: 0.90
budget: 5000

[Items]
sku,name,supplier,on_hand,on_order,unit_cost,sale_price,lead_time_days,daily_demand,moq,case_pack
RP-100,Brake pad set,Parts Direct,4,0,22.00,0,35,1.5,10,10
RP-110,Oil filter,Parts Direct,12,0,6.50,0,35,2.0,20,20
RP-120,Spark plug,Parts Direct,30,0,3.80,0,35,3.0,50,50
RP-130,Alternator belt,Parts Direct,2,0,18.00,0,35,0.4,5,5
RP-140,Coolant hose,Parts Direct,0,0,27.50,0,35,0.2,2,2
"""

MESSY = """[Settings]
review_date: 2026-12-01
service_level: 0.95
budget: 900

[Items]
sku|name|category|supplier|on_hand|on_order|unit_cost|sale_price|lead_time_days|daily_demand|history|moq|case_pack
ITM-001|Pocket notebook|Stationery|Paperworks Co|40|-|1.80|4.50|7|2.0|2;2;3;1;2;2|10|10
ITM-002|Pocket notebook|Stationery|Paperworks Co|n/a|-|1.80|4.50|7|1.0|1;0;2;1;1;1|-| -
ITM-003|Desk lamp|Lighting|LightHouse Ltd|-|0|24.00|59.00|14|0.5|0;1;0;0;1;0|-| -
ITM-004|Whiteboard marker pack|Stationery|Paperworks Co|8|20|3.20|7.99|5|1.5|1;2;1;1;2;1|6|6
ITM-005|Desk lamp|Lighting|LightHouse Ltd|15|0|24.00|59.00|14|0.5|0;1;0;0;1;0|1|1
ITM-006|Cable tie bag|Fixings|FastFix Ltd|22|0||2.50||2.0|2;2;1;2;2;2|10|10
ITM-007|Sticky notes|Stationery|Paperworks Co|30|0|1.10|2.75|5||||5|5
ITM-008|USB-C cable|Electrical||5|0|3.40|9.99|14|0.5|0;1;0;0;1;0|1|1
ITM-001|Pocket notebook large|Stationery|Paperworks Co|12|0|2.40|6.00|7|1.5|1;2;1;1;2;1|10|10
ITM-009|Desk organiser|Storage||0|0|-4.00|18.00|10|0.3|0;1;0;0;1;0|1|1
"""

SAMPLE_BRIEFS: Dict[str, str] = {
    "hardware_store": HARDWARE,
    "cafe_perishable": CAFE,
    "clinic_supplies": CLINIC,
    "budget_crunch": BUDGET_CRUNCH,
    "single_supplier": SINGLE_SUPPLIER,
    "messy_export": MESSY,
}

SAMPLE_META: List[Dict[str, str]] = [
    {"id": "hardware_store", "title": "Hardware store (control case)",
     "blurb": "A well-run shop: lead times, costs and 14 days of history on every line."},
    {"id": "cafe_perishable", "title": "Bakery with perishables",
     "blurb": "Short shelf lives, thin margins and a tight cash budget."},
    {"id": "clinic_supplies", "title": "Family clinic supplies",
     "blurb": "Consumables with long lead times and a high service level target."},
    {"id": "budget_crunch", "title": "Budget far below need",
     "blurb": "The plan needs eight times the cash available. Watch the allocation."},
    {"id": "single_supplier", "title": "One supplier, no history",
     "blurb": "Stated demand only, one source for everything, 35 day lead times."},
    {"id": "messy_export", "title": "Messy pipe-delimited export",
     "blurb": "Duplicate SKUs, dashes instead of zeros and a missing header column."},
]


def sample_ids() -> List[str]:
    return list(SAMPLE_BRIEFS.keys())


def get_sample(name: str) -> str:
    return SAMPLE_BRIEFS.get(name, "")
