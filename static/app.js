"use strict";

var state = { result: null, filter: "all" };

function el(id) { return document.getElementById(id); }

function esc(value) {
  if (value === null || value === undefined) { return ""; }
  return String(value)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function num(value, digits) {
  if (value === null || value === undefined || value === "") { return "n/a"; }
  var d = digits === undefined ? 2 : digits;
  var out = Number(value).toFixed(d);
  var parts = out.split(".");
  parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return parts.join(".");
}

function money(value) {
  if (value === null || value === undefined) { return "n/a"; }
  return "$" + num(value, 2);
}

function status(text) { el("status").textContent = text; }

function postJson(url, payload) {
  return fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  }).then(function (res) {
    return res.json().then(function (data) {
      if (!res.ok) { throw new Error(data.error || "request failed"); }
      return data;
    });
  });
}

function loadSamples() {
  fetch("/api/samples").then(function (r) { return r.json(); }).then(function (list) {
    var box = el("samples");
    box.innerHTML = "";
    list.forEach(function (s) {
      var b = document.createElement("button");
      b.className = "ghost small";
      b.textContent = s.title;
      b.title = s.blurb;
      b.onclick = function () {
        fetch("/api/samples/" + s.id).then(function (r) { return r.json(); }).then(function (data) {
          el("brief").value = data.brief;
          status("Loaded " + s.id);
        });
      };
      box.appendChild(b);
    });
  });
}

function loadProfiles() {
  fetch("/api/profiles").then(function (r) { return r.json(); }).then(function (list) {
    var sel = el("profile");
    sel.innerHTML = "";
    list.forEach(function (p) {
      var opt = document.createElement("option");
      opt.value = p.id;
      opt.textContent = p.label;
      sel.appendChild(opt);
    });
  });
}

function currentPayload() {
  var payload = { brief: el("brief").value, profile: el("profile").value };
  var budget = el("budget").value;
  if (budget !== "") { payload.budget = parseFloat(budget); }
  return payload;
}

function analyze() {
  var payload = currentPayload();
  if (!payload.brief.trim()) { status("Add a brief first"); return; }
  status("Working...");
  postJson("/api/analyze", payload).then(function (result) {
    state.result = result;
    render(result);
    status("Plan built: " + result.order_line_count + " order lines");
    loadRuns();
  }).catch(function (err) { status("Error: " + err.message); });
}

function render(result) {
  el("empty").classList.add("hidden");
  el("output").classList.remove("hidden");

  var sc = result.scorecard;
  el("score").textContent = num(sc.overall, 1);
  el("verdict").textContent = sc.verdict_label;
  el("scoreline").textContent = sc.profile_label + " profile - " +
    sc.counts.critical + " critical, " + sc.counts.high + " high, " +
    sc.counts.medium + " medium, " + sc.counts.low + " low";

  var axesBox = el("axes");
  axesBox.innerHTML = "";
  Object.keys(sc.axes).forEach(function (key) {
    var ax = sc.axes[key];
    var row = document.createElement("div");
    row.className = "axisrow";
    row.innerHTML =
      '<div class="axislabel">' + esc(ax.label) + (ax.capped ? " (capped)" : "") + "</div>" +
      '<div class="bar"><span style="width:' + Math.max(0, Math.min(100, ax.score)) + '%"></span></div>' +
      '<div class="axisval">' + num(ax.score, 1) + "</div>";
    axesBox.appendChild(row);
  });

  var budget = result.budget;
  var cards = el("cards");
  cards.innerHTML = "";
  var cardData = [
    ["Lines analysed", result.item_count],
    ["Order lines", result.order_line_count],
    ["Spend", money(budget.allocated_cost)],
    ["Budget", budget.budget ? money(budget.budget) : "not set"],
    ["Unconstrained plan", money(budget.unconstrained_cost)],
    ["Deferred lines", (budget.deferred_items || []).length]
  ];
  cardData.forEach(function (pair) {
    var card = document.createElement("div");
    card.className = "card";
    card.innerHTML = '<div class="k">' + esc(pair[0]) + '</div><div class="v">' + esc(pair[1]) + "</div>";
    cards.appendChild(card);
  });

  renderPo(result);
  renderLines(result);
  renderFindings(result);
  renderFix(result);
}

function renderPo(result) {
  var table = el("po");
  var head = table.querySelector("thead");
  var body = table.querySelector("tbody");
  head.innerHTML = "<tr><th>SKU</th><th>Item</th><th>Supplier</th><th>Qty</th>" +
    "<th>Unit cost</th><th>Ext. cost</th><th>Need by</th><th>Cover now</th></tr>";
  body.innerHTML = "";
  var lines = result.items.filter(function (p) { return p.planned_qty > 0; });
  lines.sort(function (a, b) { return (b.planned_cost || 0) - (a.planned_cost || 0); });
  if (!lines.length) {
    body.innerHTML = '<tr><td colspan="8">No order lines - nothing needs buying right now.</td></tr>';
    return;
  }
  lines.forEach(function (p) {
    var tr = document.createElement("tr");
    tr.innerHTML = "<td>" + esc(p.sku) + "</td><td>" + esc(p.name) + "</td><td>" +
      esc(p.supplier || "-") + "</td><td class='num'>" + num(p.planned_qty, 0) +
      "</td><td class='num'>" + money(p.unit_cost) + "</td><td class='num'>" +
      money(p.planned_cost) + "</td><td>" + esc(p.need_by_date || "-") +
      "</td><td class='num'>" + num(p.days_cover, 1) + " d</td>";
    body.appendChild(tr);
  });
}

function renderLines(result) {
  var table = el("lines");
  var head = table.querySelector("thead");
  var body = table.querySelector("tbody");
  head.innerHTML = "<tr><th>SKU</th><th>On hand</th><th>On order</th><th>Forecast/day</th>" +
    "<th>Safety</th><th>ROP</th><th>Target</th><th>Cover</th><th>ABC</th><th>Status</th></tr>";
  body.innerHTML = "";
  result.items.forEach(function (p) {
    var statusText = p.planned_qty > 0 ? "order " + num(p.planned_qty, 0) :
      (p.deferred ? "deferred" : "no order");
    var tr = document.createElement("tr");
    tr.innerHTML = "<td title='" + esc(p.name) + "'>" + esc(p.sku) + "</td><td class='num'>" +
      num(p.on_hand, 0) + "</td><td class='num'>" + num(p.on_order, 0) +
      "</td><td class='num'>" + num(p.forecast_daily, 2) + "</td><td class='num'>" +
      num(p.safety_stock, 1) + "</td><td class='num'>" + num(p.reorder_point, 1) +
      "</td><td class='num'>" + num(p.order_up_to, 1) + "</td><td class='num'>" +
      num(p.days_cover, 1) + " d</td><td>" + esc(p.abc_class || "-") +
      "</td><td>" + esc(statusText) + "</td>";
    body.appendChild(tr);
  });
}

function renderFindings(result) {
  var filters = el("filters");
  filters.innerHTML = "";
  ["all", "critical", "high", "medium", "low"].forEach(function (key) {
    var b = document.createElement("button");
    b.className = "chip" + (state.filter === key ? " active" : "");
    b.textContent = key;
    b.onclick = function () { state.filter = key; renderFindings(result); };
    filters.appendChild(b);
  });

  var list = result.findings.filter(function (f) {
    return state.filter === "all" || f.severity === state.filter;
  });
  el("findcount").textContent = "(" + list.length + " shown)";
  var box = el("findings");
  box.innerHTML = "";
  if (!list.length) {
    box.innerHTML = '<p class="hint">Nothing to report at this level.</p>';
    return;
  }
  list.forEach(function (f) {
    var div = document.createElement("div");
    div.className = "finding " + f.severity;
    var skus = (f.skus || []).slice(0, 8).join(", ");
    div.innerHTML = "<h4><span class='sev'>" + esc(f.severity) + "</span>" + esc(f.title) + "</h4>" +
      "<p class='ev'>" + esc(f.evidence) + "</p>" +
      "<p>" + esc(f.why) + "</p>" +
      "<p class='fix'>Fix: " + esc(f.fix) + "</p>" +
      (skus ? "<p class='ev'>Lines: " + esc(skus) + "</p>" : "");
    box.appendChild(div);
  });
}

function renderFix(result) {
  var table = el("fix");
  var head = table.querySelector("thead");
  var body = table.querySelector("tbody");
  head.innerHTML = "<tr><th>#</th><th>Fix</th><th>Axis</th><th>Severity</th><th>Points back</th><th>Cumulative</th></tr>";
  body.innerHTML = "";
  var plan = result.scorecard.fix_plan || [];
  if (!plan.length) {
    body.innerHTML = '<tr><td colspan="6">No fixes needed.</td></tr>';
    return;
  }
  plan.forEach(function (fx, idx) {
    var tr = document.createElement("tr");
    tr.innerHTML = "<td class='num'>" + (idx + 1) + "</td><td>" + esc(fx.fix) +
      "</td><td>" + esc(fx.axis_label) + "</td><td>" + esc(fx.severity) +
      "</td><td class='num'>+" + num(fx.gain_points, 2) +
      "</td><td class='num'>+" + num(fx.cumulative_gain, 2) + "</td>";
    body.appendChild(tr);
  });
}

function loadRuns() {
  fetch("/api/runs").then(function (r) { return r.json(); }).then(function (rows) {
    var box = el("runs");
    box.innerHTML = "";
    if (!rows.length) {
      box.innerHTML = '<p class="hint">No saved runs yet.</p>';
      return;
    }
    rows.forEach(function (row) {
      var div = document.createElement("div");
      div.className = "runrow";
      var stars = '<span class="stars">';
      for (var i = 1; i <= 5; i++) {
        stars += '<span class="star' + (row.rating && row.rating >= i ? " on" : "") +
          '" data-run="' + row.id + '" data-star="' + i + '">*</span>';
      }
      stars += "</span>";
      div.innerHTML = "<span>" + esc(row.created_at) + " - " + esc(row.business) +
        " - " + num(row.score, 1) + " (" + esc(row.verdict) + ")</span>" + stars;
      box.appendChild(div);
    });
    Array.prototype.forEach.call(box.querySelectorAll(".star"), function (star) {
      star.onclick = function () {
        var runId = star.getAttribute("data-run");
        var value = star.getAttribute("data-star");
        postJson("/api/runs/" + runId + "/rate", { rating: parseInt(value, 10) })
          .then(loadRuns);
      };
    });
  });
}

function download(fmt) {
  var payload = currentPayload();
  if (!payload.brief.trim()) { status("Add a brief first"); return; }
  status("Exporting...");
  fetch("/api/export/" + fmt, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload)
  }).then(function (res) {
    if (!res.ok) { throw new Error("export failed"); }
    var names = {
      markdown: "restock-plan.md", json: "restock-plan.json",
      po: "purchase-order.csv", forecast: "forecast.csv", ics: "reorder-dates.ics"
    };
    return res.blob().then(function (blob) {
      var url = URL.createObjectURL(blob);
      var a = document.createElement("a");
      a.href = url;
      a.download = names[fmt] || "export";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
      status("Exported " + (names[fmt] || fmt));
    });
  }).catch(function (err) { status("Error: " + err.message); });
}

document.addEventListener("DOMContentLoaded", function () {
  loadProfiles();
  loadSamples();
  loadRuns();
  el("analyze").onclick = analyze;
  el("save").onclick = function () {
    var payload = currentPayload();
    if (!payload.brief.trim()) { status("Add a brief first"); return; }
    postJson("/api/runs", payload).then(function (data) {
      status("Saved run " + data.run_id);
      loadRuns();
    }).catch(function (err) { status("Error: " + err.message); });
  };
  Array.prototype.forEach.call(document.querySelectorAll("[data-export]"), function (btn) {
    btn.onclick = function () { download(btn.getAttribute("data-export")); };
  });
});
