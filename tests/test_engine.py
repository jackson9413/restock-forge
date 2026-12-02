"""Tests for restock-forge. Run with: python3 -m unittest discover -s tests"""

import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from restock import exporters, samples, store  # noqa: E402
from restock.engine import analyze, build_plan, norm_settings  # noqa: E402
from restock.parsing import parse_brief  # noqa: E402

MINI = """[Settings]
business_name: Test Shop
review_date: 2026-12-01
budget: 500
service_level: 0.95

[Items]
sku,name,supplier,on_hand,on_order,unit_cost,sale_price,lead_time_days,history,moq,case_pack
A-1,Widget,Solo Supply,10,0,5.00,12.00,7,1;2;1;3;1;2;1;4;2;1;3;1;2;1,1,1
"""


class ParsingTests(unittest.TestCase):
    def test_parses_settings_and_items(self):
        parsed = parse_brief(MINI)
        self.assertEqual(parsed["settings"]["business_name"], "Test Shop")
        self.assertEqual(parsed["settings"]["budget"], 500)
        self.assertEqual(len(parsed["items"]), 1)
        self.assertEqual(parsed["items"][0]["sku"], "A-1")
        self.assertEqual(parsed["items"][0]["unit_cost"], 5.0)

    def test_history_parsing(self):
        parsed = parse_brief(MINI)
        hist = parsed["items"][0]["history"]
        self.assertEqual(len(hist), 14)
        self.assertAlmostEqual(sum(hist), 25.0)

    def test_column_aliases(self):
        brief = ("sku,stock,qty_on_hand,cost,lead_time,velocity\n"
                 "X-9,7,7,3.50,4,1.5\n")
        parsed = parse_brief(brief)
        item = parsed["items"][0]
        self.assertEqual(item["on_hand"], 7.0)
        self.assertEqual(item["unit_cost"], 3.5)
        self.assertEqual(item["lead_time_days"], 4.0)
        self.assertEqual(item["daily_demand"], 1.5)

    def test_pipe_delimiter_and_dashes(self):
        parsed = parse_brief(samples.get_sample("messy_export"))
        self.assertEqual(len(parsed["items"]), 10)
        skus = [i["sku"] for i in parsed["items"]]
        self.assertIn("ITM-001", skus)

    def test_empty_brief_warns(self):
        parsed = parse_brief("no rows here at all")
        self.assertEqual(parsed["items"], [])
        self.assertTrue(parsed["warnings"])

    def test_number_parsing_ignores_text(self):
        parsed = parse_brief('sku,on_hand\nA,n/a\nB,12 ea\nC,"$1,250"\n')
        values = [i["on_hand"] for i in parsed["items"]]
        self.assertIsNone(values[0])
        self.assertEqual(values[1], 12.0)
        self.assertEqual(values[2], 1250.0)


class ForecastTests(unittest.TestCase):
    def test_history_forecast(self):
        result = analyze(MINI)
        item = result["items"][0]
        self.assertGreater(item["forecast_daily"], 0)
        self.assertEqual(item["forecast_source"], "history")
        self.assertGreater(item["safety_stock"], 0)

    def test_stated_daily_demand(self):
        brief = ("sku,name,on_hand,unit_cost,daily_demand,lead_time_days\n"
                 "B-1,Thing,5,2.00,3,7\n")
        result = analyze(brief)
        item = result["items"][0]
        self.assertAlmostEqual(item["forecast_daily"], 3.0)
        self.assertEqual(item["safety_stock"], 0.0)

    def test_zero_sale_price_is_treated_as_missing(self):
        brief = ("sku,name,on_hand,unit_cost,sale_price,daily_demand,lead_time_days\n"
                 "C-1,Thing,5,2.00,0,3,7\n")
        result = analyze(brief)
        self.assertIsNone(result["items"][0]["sale_price"])
        self.assertIsNone(result["items"][0]["margin"])


class PlanningTests(unittest.TestCase):
    def test_reorder_point_and_order_quantity(self):
        result = analyze(MINI)
        item = result["items"][0]
        self.assertAlmostEqual(item["reorder_point"],
                               item["forecast_daily"] * 7 + item["safety_stock"], places=3)
        self.assertGreater(item["order_qty"], 0)
        self.assertAlmostEqual(item["order_qty"], round(item["order_qty"]))

    def test_case_pack_rounding(self):
        brief = ("sku,name,on_hand,unit_cost,daily_demand,lead_time_days,case_pack\n"
                 "D-1,Thing,0,2.00,3,7,10\n")
        result = analyze(brief)
        item = result["items"][0]
        self.assertEqual(item["order_qty"] % 10, 0)

    def test_moq_is_respected(self):
        brief = ("sku,name,on_hand,unit_cost,daily_demand,lead_time_days,moq\n"
                 "E-1,Thing,0,2.00,3,7,25\n")
        result = analyze(brief)
        self.assertGreaterEqual(result["items"][0]["order_qty"], 25)

    def test_perishable_quantity_capped_by_shelf_life(self):
        brief = ("sku,name,on_hand,unit_cost,daily_demand,lead_time_days,shelf_life_days\n"
                 "F-1,Bread,0,2.00,5,1,3\n")
        result = analyze(brief)
        item = result["items"][0]
        cover_after = (item["available"] + item["order_qty"]) / item["forecast_daily"]
        self.assertLessEqual(cover_after, 3.0 + 1.0)

    def test_budget_defers_lines(self):
        brief = ("[Settings]\nbudget: 10\n[Items]\n"
                 "sku,name,on_hand,unit_cost,daily_demand,lead_time_days\n"
                 "G-1,Big,0,100.00,5,7\n"
                 "H-1,Small,0,1.00,5,7\n")
        result = analyze(brief)
        self.assertTrue(result["budget"]["deferred_items"])
        self.assertLessEqual(result["budget"]["allocated_cost"], 10.0)

    def test_abc_classification(self):
        result = analyze(samples.get_sample("hardware_store"))
        classes = set(p.get("abc_class") for p in result["items"])
        self.assertIn("A", classes)


class RulesTests(unittest.TestCase):
    def ids(self, result):
        return set(f["id"] for f in result["findings"])

    def test_missing_lead_time_fires(self):
        brief = ("sku,name,on_hand,unit_cost,daily_demand\n"
                 "I-1,Thing,5,2.00,3\n")
        result = analyze(brief)
        self.assertIn("missing_lead_time", self.ids(result))

    def test_negative_margin_fires(self):
        brief = ("sku,name,on_hand,unit_cost,sale_price,daily_demand,lead_time_days\n"
                 "J-1,Thing,5,9.00,4.00,3,7\n")
        result = analyze(brief)
        self.assertIn("negative_margin", self.ids(result))

    def test_duplicate_sku_fires(self):
        brief = ("sku,name,on_hand,unit_cost,daily_demand,lead_time_days\n"
                 "K-1,Thing,5,2.00,3,7\n"
                 "K-1,Thing copy,2,2.00,1,7\n")
        result = analyze(brief)
        self.assertIn("duplicate_sku", self.ids(result))

    def test_budget_overrun_fires(self):
        result = analyze(samples.get_sample("budget_crunch"))
        self.assertIn("budget_overrun", self.ids(result))

    def test_no_history_fires(self):
        result = analyze(samples.get_sample("single_supplier"))
        self.assertIn("no_history", self.ids(result))

    def test_every_finding_has_evidence_why_and_fix(self):
        for sid in samples.sample_ids():
            result = analyze(samples.get_sample(sid))
            for f in result["findings"]:
                self.assertTrue(f["evidence"], f["id"])
                self.assertTrue(f["why"], f["id"])
                self.assertTrue(f["fix"], f["id"])
                self.assertIn(f["axis"], ("coverage", "capital", "data_quality",
                                          "supplier", "plan_quality"))


class ScoringTests(unittest.TestCase):
    def test_score_bounds_and_verdict(self):
        for sid in samples.sample_ids():
            sc = analyze(samples.get_sample(sid))["scorecard"]
            self.assertGreaterEqual(sc["overall"], 0)
            self.assertLessEqual(sc["overall"], 100)
            self.assertIn(sc["verdict"], ("ready_to_order", "mostly_ready",
                                          "needs_attention", "needs_work"))

    def test_control_sample_scores_well(self):
        sc = analyze(samples.get_sample("hardware_store"))["scorecard"]
        self.assertGreaterEqual(sc["overall"], 85)
        self.assertEqual(sc["counts"]["critical"], 0)

    def test_budget_crunch_scores_badly(self):
        sc = analyze(samples.get_sample("budget_crunch"))["scorecard"]
        self.assertLess(sc["overall"], 60)

    def test_profiles_change_weights(self):
        general = analyze(samples.get_sample("clinic_supplies"), "general")["scorecard"]
        cash = analyze(samples.get_sample("clinic_supplies"), "cash_efficiency")["scorecard"]
        self.assertNotEqual(general["weights"], cash["weights"])

    def test_fix_plan_is_ordered_by_gain(self):
        sc = analyze(samples.get_sample("messy_export"))["scorecard"]
        gains = [f["gain_points"] for f in sc["fix_plan"]]
        self.assertEqual(gains, sorted(gains, reverse=True))

    def test_structural_caps_are_explained(self):
        sc = analyze(samples.get_sample("single_supplier"))["scorecard"]
        self.assertTrue(sc["caps"])
        for cap in sc["caps"]:
            self.assertTrue(cap["reason"])


class ExportTests(unittest.TestCase):
    def test_markdown_contains_key_sections(self):
        result = analyze(samples.get_sample("hardware_store"))
        md = exporters.to_markdown(result)
        self.assertIn("# Restock plan", md)
        self.assertIn("## Readiness by axis", md)
        self.assertIn("## Purchase order", md)
        self.assertIn("## Fix plan", md)

    def test_po_csv_rows(self):
        result = analyze(samples.get_sample("hardware_store"))
        csv_text = exporters.to_po_csv(result)
        lines = [l for l in csv_text.strip().split("\n") if l]
        self.assertEqual(len(lines) - 1, result["order_line_count"])

    def test_forecast_csv_has_all_items(self):
        result = analyze(samples.get_sample("cafe_perishable"))
        csv_text = exporters.to_forecast_csv(result)
        lines = [l for l in csv_text.strip().split("\n") if l]
        self.assertEqual(len(lines) - 1, result["item_count"])

    def test_ics_is_well_formed(self):
        result = analyze(samples.get_sample("hardware_store"))
        ics = exporters.to_ics(result)
        self.assertTrue(ics.startswith("BEGIN:VCALENDAR"))
        self.assertTrue(ics.rstrip().endswith("END:VCALENDAR"))
        self.assertEqual(ics.count("BEGIN:VEVENT"), ics.count("END:VEVENT"))

    def test_json_round_trip(self):
        import json
        result = analyze(samples.get_sample("hardware_store"))
        data = json.loads(exporters.to_json(result))
        self.assertEqual(data["item_count"], result["item_count"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        from restock.app import create_app
        self.tmpdir = tempfile.mkdtemp(prefix="restock-test-")
        self.db = os.path.join(self.tmpdir, "runs.db")
        self.app = create_app(db_path=self.db)
        self.client = self.app.test_client()

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_health(self):
        res = self.client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.get_json()["status"], "ok")

    def test_index_page(self):
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"restock-forge", res.data)

    def test_samples_endpoint(self):
        res = self.client.get("/api/samples")
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(len(res.get_json()), 5)

    def test_analyze_requires_brief(self):
        res = self.client.post("/api/analyze", json={"brief": ""})
        self.assertEqual(res.status_code, 400)

    def test_analyze_returns_score(self):
        res = self.client.post("/api/analyze", json={"brief": MINI, "profile": "general"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("scorecard", data)
        self.assertEqual(data["item_count"], 1)

    def test_export_markdown(self):
        res = self.client.post("/api/export/markdown", json={"brief": MINI})
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Restock plan", res.data)

    def test_export_unknown_format(self):
        res = self.client.post("/api/export/pdf", json={"brief": MINI})
        self.assertEqual(res.status_code, 404)

    def test_run_lifecycle(self):
        res = self.client.post("/api/runs", json={"brief": MINI})
        self.assertEqual(res.status_code, 201)
        run_id = res.get_json()["run_id"]
        listing = self.client.get("/api/runs").get_json()
        self.assertEqual(len(listing), 1)
        rated = self.client.post("/api/runs/%d/rate" % run_id, json={"rating": 4, "notes": "ok"})
        self.assertEqual(rated.status_code, 200)
        detail = self.client.get("/api/runs/%d" % run_id).get_json()
        self.assertEqual(detail["rating"], 4)


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.mkdtemp(prefix="restock-store-")
        self.db = os.path.join(self.tmpdir, "runs.db")

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_save_and_list(self):
        db = self.db
        result = analyze(MINI)
        run_id = store.save_run(result, db)
        rows = store.list_runs(10, db)
        self.assertEqual(rows[0]["id"], run_id)
        self.assertEqual(rows[0]["score"], result["scorecard"]["overall"])

    def test_rate_run(self):
        db = self.db
        run_id = store.save_run(analyze(MINI), db)
        store.rate_run(run_id, 5, "great", db)
        row = store.get_run(run_id, db)
        self.assertEqual(row["rating"], 5)
        self.assertEqual(row["notes"], "great")


if __name__ == "__main__":
    unittest.main()
