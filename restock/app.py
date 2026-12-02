"""Flask REST API and static UI for restock-forge."""

from __future__ import annotations

import os
from typing import Any, Dict, Optional

from flask import Flask, Response, jsonify, request, send_from_directory

from . import exporters, samples, store
from .engine import analyze
from .scoring import PROFILES

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "static")

EXPORT_TYPES = {
    "markdown": ("text/markdown; charset=utf-8", "restock-plan.md"),
    "json": ("application/json; charset=utf-8", "restock-plan.json"),
    "po": ("text/csv; charset=utf-8", "purchase-order.csv"),
    "forecast": ("text/csv; charset=utf-8", "forecast.csv"),
    "ics": ("text/calendar; charset=utf-8", "reorder-dates.ics"),
}


def _overrides(payload: Dict[str, Any]) -> Dict[str, Any]:
    overrides: Dict[str, Any] = {}
    budget = payload.get("budget")
    if budget not in (None, "", "null"):
        try:
            overrides["budget"] = float(budget)
        except (TypeError, ValueError):
            pass
    return overrides


def create_app(db_path: Optional[str] = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    db = db_path or store.DEFAULT_DB

    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.get("/static/<path:filename>")
    def static_files(filename):
        return send_from_directory(STATIC_DIR, filename)

    @app.get("/api/health")
    def health():
        return jsonify({"status": "ok", "app": "restock-forge", "version": "1.0.0"})

    @app.get("/api/profiles")
    def profiles():
        return jsonify([
            {"id": key, "label": key.replace("_", " "),
             "weights": weights}
            for key, weights in PROFILES.items()
        ])

    @app.get("/api/samples")
    def sample_list():
        return jsonify(samples.SAMPLE_META)

    @app.get("/api/samples/<name>")
    def sample_brief(name):
        brief = samples.get_sample(name)
        if not brief:
            return jsonify({"error": "unknown sample %s" % name}), 404
        return jsonify({"id": name, "brief": brief})

    @app.post("/api/analyze")
    def api_analyze():
        payload = request.get_json(silent=True) or {}
        brief = payload.get("brief") or ""
        if not str(brief).strip():
            return jsonify({"error": "brief is required"}), 400
        profile = payload.get("profile") or "general"
        result = analyze(str(brief), profile, _overrides(payload))
        if payload.get("save"):
            result["run_id"] = store.save_run(result, db)
        return jsonify(result)

    @app.post("/api/export/<fmt>")
    def api_export(fmt):
        if fmt not in EXPORT_TYPES:
            return jsonify({"error": "unknown export format"}), 404
        payload = request.get_json(silent=True) or {}
        brief = payload.get("brief") or ""
        if not str(brief).strip():
            return jsonify({"error": "brief is required"}), 400
        profile = payload.get("profile") or "general"
        result = analyze(str(brief), profile, _overrides(payload))
        if fmt == "markdown":
            body = exporters.to_markdown(result)
        elif fmt == "json":
            body = exporters.to_json(result)
        elif fmt == "po":
            body = exporters.to_po_csv(result)
        elif fmt == "forecast":
            body = exporters.to_forecast_csv(result)
        else:
            body = exporters.to_ics(result)
        mimetype, filename = EXPORT_TYPES[fmt]
        return Response(body, mimetype=mimetype, headers={
            "Content-Disposition": "attachment; filename=%s" % filename})

    @app.get("/api/runs")
    def api_runs():
        return jsonify(store.list_runs(50, db))

    @app.get("/api/runs/<int:run_id>")
    def api_run(run_id):
        row = store.get_run(run_id, db)
        if row is None:
            return jsonify({"error": "run not found"}), 404
        return jsonify(row)

    @app.post("/api/runs")
    def api_save_run():
        payload = request.get_json(silent=True) or {}
        brief = payload.get("brief") or ""
        if not str(brief).strip():
            return jsonify({"error": "brief is required"}), 400
        profile = payload.get("profile") or "general"
        result = analyze(str(brief), profile, _overrides(payload))
        run_id = store.save_run(result, db)
        return jsonify({"run_id": run_id, "score": result["scorecard"]["overall"],
                        "verdict": result["scorecard"]["verdict"]}), 201

    @app.post("/api/runs/<int:run_id>/rate")
    def api_rate(run_id):
        payload = request.get_json(silent=True) or {}
        rating = payload.get("rating")
        notes = payload.get("notes")
        if rating is not None:
            try:
                rating = int(rating)
            except (TypeError, ValueError):
                rating = None
        store.rate_run(run_id, rating, notes, db)
        return jsonify({"ok": True, "run_id": run_id})

    return app


app = create_app()


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5057, debug=False)
