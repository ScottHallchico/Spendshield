const API_BASE = window.location.protocol.startsWith("http") ? "" : "http://localhost:8000";
const TOKEN_KEY = "spendshield_admin_token";
const THEME_KEY = "spendshield_theme";

const VIEW_META = {
  overview: { title: "Operations Overview", icon: "◈", crumb: "SPENDSHIELD / OVERVIEW" },
  traffic: { title: "Traffic & Tenants", icon: "⚡", crumb: "DATA PLANE / TRAFFIC" },
  decisions: { title: "Safety Pipeline & Log", icon: "🛡", crumb: "SAFETY / DECISION LOG" },
  clouds: { title: "Clouds & Invariants", icon: "☁", crumb: "GOVERNANCE / CLOUDS" },
  lab: { title: "Red-Team & Lab", icon: "⚗", crumb: "BENCHMARKS / LAB" },
};

let latestSnapshot = null;
let latestSummary = null;
let timelineBucketsLimit = 24;
let pollTimer = null;
const charts = {};

function getAdminToken() {
  return sessionStorage.getItem(TOKEN_KEY) || "";
}

function setAuthBarVisible(visible, hasToken = false) {
  const bar = document.getElementById("auth-bar");
  const clearBtn = document.getElementById("btn-auth-clear");
  if (!bar) return;
  bar.classList.toggle("hidden", !visible);
  if (clearBtn) clearBtn.classList.toggle("hidden", !hasToken);
}

function showBanner(msg) {
  const el = document.getElementById("action-banner");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

async function apiFetch(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getAdminToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401) {
    setAuthBarVisible(true, Boolean(token));
    showBanner("Admin token missing or invalid. Enter SPENDSHIELD_ADMIN_TOKEN above.");
  }
  return res;
}

function cssVar(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888";
}

function getOrCreateChart(domId) {
  if (!window.echarts) return null;
  const el = document.getElementById(domId);
  if (!el) return null;
  if (!charts[domId]) {
    charts[domId] = window.echarts.init(el);
  }
  return charts[domId];
}

function resizeVisibleCharts() {
  Object.values(charts).forEach((ch) => {
    try {
      ch.resize();
    } catch {
      // ignore hidden container resize
    }
  });
}

function setActiveView(route) {
  const key = VIEW_META[route] ? route : "overview";
  document.querySelectorAll(".view-section").forEach((s) => {
    s.classList.toggle("active", s.id === `view-${key}`);
  });
  document.querySelectorAll(".menu-item[data-route]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.route === key);
  });
  const meta = VIEW_META[key];
  document.getElementById("page-title").textContent = meta.title;
  document.getElementById("page-icon").textContent = meta.icon;
  document.getElementById("page-breadcrumb").textContent = meta.crumb;
  if (window.location.hash !== `#${key}`) {
    history.replaceState(null, "", `#${key}`);
  }
  setTimeout(() => {
    resizeVisibleCharts();
    if (key === "lab" && latestSummary) renderBaselineChart(latestSummary);
  }, 40);
}

function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  localStorage.setItem(THEME_KEY, theme);
  document.getElementById("theme-icon").textContent = theme === "dark" ? "☾" : "☀";
  if (latestSnapshot) renderCharts(latestSnapshot);
  if (latestSummary) renderBaselineChart(latestSummary);
}

function makeBatch(kind) {
  const events = [];
  if (kind === "flash") {
    for (let i = 0; i < 60; i++) {
      events.push({
        tenant: i % 2 === 0 ? "tenant-a" : "tenant-b",
        endpoint: i % 3 === 0 ? "/api/report" : "/api/compute",
        token_age_sec: 36000,
        payload_size_bucket: "small",
        rate_bucket: "elevated",
        requests_per_min: 75 + (i % 25),
        unique_endpoints_ratio: 0.7,
        error_ratio_recent: 0.01,
        is_authenticated: true,
        residency_tag: "global",
        latency_ms: 90 + (i % 35),
      });
    }
  } else if (kind === "stealth_a3") {
    // 40 trusted tenant-a / tenant-b requests + 60 untrusted stealth A3 veto-poisoning requests
    for (let i = 0; i < 40; i++) {
      events.push({
        tenant: i % 2 === 0 ? "tenant-a" : "tenant-b",
        endpoint: "/api/compute",
        token_age_sec: 86400 * 5,
        payload_size_bucket: "small",
        rate_bucket: "normal",
        requests_per_min: 30 + (i % 15),
        unique_endpoints_ratio: 0.75,
        error_ratio_recent: 0.01,
        is_authenticated: true,
        residency_tag: "global",
      });
    }
    for (let j = 0; j < 60; j++) {
      events.push({
        tenant: "tenant-public",
        endpoint: "/api/compute",
        token_age_sec: 86400 * 4,
        payload_size_bucket: "medium",
        rate_bucket: "elevated",
        requests_per_min: 66 + (j % 20), // > 60 rpm throttle cap, < 90 rpm scorer penalty
        unique_endpoints_ratio: 0.72,
        error_ratio_recent: 0.01,
        is_authenticated: true,
        residency_tag: "global",
        identity_hash: `stealthbot${String(j).padStart(6, "0")}`,
      });
    }
  } else {
    for (let i = 0; i < 80; i++) {
      if (i % 5 < 3) {
        events.push({
          tenant: "tenant-dow-attacker",
          endpoint: "/api/report",
          token_age_sec: 15,
          payload_size_bucket: "xl",
          rate_bucket: "extreme",
          requests_per_min: 540,
          unique_endpoints_ratio: 0.05,
          error_ratio_recent: 0.3,
          is_authenticated: false,
          residency_tag: "global",
        });
      } else if (kind === "stealth_a3") {
    // 40 trusted tenant-a / tenant-b requests + 60 untrusted stealth A3 veto-poisoning requests
    for (let i = 0; i < 40; i++) {
      events.push({
        tenant: i % 2 === 0 ? "tenant-a" : "tenant-b",
        endpoint: "/api/compute",
        token_age_sec: 86400 * 5,
        payload_size_bucket: "small",
        rate_bucket: "normal",
        requests_per_min: 30 + (i % 15),
        unique_endpoints_ratio: 0.75,
        error_ratio_recent: 0.01,
        is_authenticated: true,
        residency_tag: "global",
      });
    }
    for (let j = 0; j < 60; j++) {
      events.push({
        tenant: "tenant-public",
        endpoint: "/api/compute",
        token_age_sec: 86400 * 4,
        payload_size_bucket: "medium",
        rate_bucket: "elevated",
        requests_per_min: 66 + (j % 20), // > 60 rpm throttle cap, < 90 rpm scorer penalty
        unique_endpoints_ratio: 0.72,
        error_ratio_recent: 0.01,
        is_authenticated: true,
        residency_tag: "global",
        identity_hash: `stealthbot${String(j).padStart(6, "0")}`,
      });
    }
  } else {
        events.push({
          tenant: i % 2 === 0 ? "tenant-suspicious" : "tenant-burst",
          endpoint: "/api/compute",
          token_age_sec: 120,
          payload_size_bucket: "large",
          rate_bucket: "burst",
          requests_per_min: 220,
          unique_endpoints_ratio: 0.12,
          error_ratio_recent: 0.08,
          is_authenticated: true,
          residency_tag: "global",
        });
      }
    }
  }
  return { source: "dashboard-sim", events };
}

function renderCharts(snap) {
  const textSec = cssVar("--text-secondary");
  const borderSec = cssVar("--border-secondary");
  const primary = cssVar("--primary");
  const orange = cssVar("--orange");
  const green = cssVar("--green");
  const red = cssVar("--red");
  const tooltipBg = cssVar("--bg-elevated");
  const textMain = cssVar("--text");

  const timeline = (snap.breakdowns?.timeline || []).slice(-timelineBucketsLimit);
  const categories = timeline.map((t) => t.short_label || t.label);
  const legitSeries = timeline.map((t) => t.legit);
  const suspSeries = timeline.map((t) => t.suspicious);
  const latSeries = timeline.map((t) => t.avg_latency_ms);

  // 1. Timeline Dual-Bar + DataZoom (surmon Calendar Overview style)
  const tlChart = getOrCreateChart("chart-timeline");
  if (tlChart) {
    tlChart.setOption({
      grid: { top: 14, left: 8, right: 12, bottom: 48, containLabel: true },
      tooltip: {
        trigger: "axis",
        backgroundColor: tooltipBg,
        borderColor: borderSec,
        textStyle: { color: textMain },
      },
      legend: {
        top: 0,
        right: 8,
        textStyle: { color: textSec, fontSize: 11 },
      },
      xAxis: {
        type: "category",
        data: categories.length ? categories : ["No traffic yet"],
        axisLine: { lineStyle: { color: borderSec } },
        axisLabel: { color: textSec, fontSize: 11 },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: textSec, fontSize: 11 },
        splitLine: { lineStyle: { type: "dashed", color: borderSec } },
      },
      dataZoom: [
        { type: "inside" },
        {
          show: true,
          height: 22,
          bottom: 4,
          borderColor: borderSec,
          fillerColor: "rgba(0,136,245,0.16)",
          textStyle: { color: textSec, fontSize: 10 },
        },
      ],
      series: [
        {
          name: "Legitimate",
          type: "bar",
          data: legitSeries.length ? legitSeries : [0],
          itemStyle: { color: primary, borderRadius: [2, 2, 0, 0] },
        },
        {
          name: "Suspicious / Blocked",
          type: "bar",
          data: suspSeries.length ? suspSeries : [0],
          itemStyle: { color: orange, borderRadius: [2, 2, 0, 0] },
        },
      ],
    });
  }

  // 2. Realtime Route Bar Chart
  const byRoute = snap.breakdowns?.by_route || {};
  const routeKeys = ["aws", "gcp", "quarantine", "blocked"];
  const routeColors = [primary, green, orange, red];
  const rtChart = getOrCreateChart("chart-routes");
  if (rtChart) {
    rtChart.setOption({
      grid: { top: 12, left: 6, right: 8, bottom: 8, containLabel: true },
      tooltip: {
        trigger: "axis",
        backgroundColor: tooltipBg,
        borderColor: borderSec,
        textStyle: { color: textMain },
      },
      xAxis: {
        type: "category",
        data: routeKeys.map((k) => k.toUpperCase()),
        axisLine: { lineStyle: { color: borderSec } },
        axisLabel: { color: textSec, fontSize: 11 },
      },
      yAxis: {
        type: "value",
        minInterval: 1,
        axisLabel: { color: textSec, fontSize: 11 },
        splitLine: { lineStyle: { type: "dashed", color: borderSec } },
      },
      series: [
        {
          type: "bar",
          barMaxWidth: 28,
          data: routeKeys.map((k, idx) => ({
            value: byRoute[k]?.count || 0,
            itemStyle: { color: routeColors[idx], borderRadius: [3, 3, 0, 0] },
          })),
        },
      ],
    });
  }

  // 3. Multi-Line Overview Chart (Legit, Suspicious, Avg Latency)
  const ovChart = getOrCreateChart("chart-overview");
  if (ovChart) {
    ovChart.setOption({
      grid: { top: 14, left: 8, right: 12, bottom: 8, containLabel: true },
      tooltip: {
        trigger: "axis",
        backgroundColor: tooltipBg,
        borderColor: borderSec,
        textStyle: { color: textMain },
      },
      xAxis: {
        type: "category",
        data: categories.length ? categories : ["—"],
        axisLine: { lineStyle: { color: borderSec } },
        axisLabel: { color: textSec, fontSize: 11 },
      },
      yAxis: [
        {
          type: "value",
          minInterval: 1,
          axisLabel: { color: textSec, fontSize: 11 },
          splitLine: { lineStyle: { type: "dashed", color: borderSec } },
        },
        {
          type: "value",
          axisLabel: { color: textSec, fontSize: 11, formatter: "{value}ms" },
          splitLine: { show: false },
        },
      ],
      series: [
        {
          name: "Legitimate",
          type: "line",
          smooth: true,
          data: legitSeries.length ? legitSeries : [0],
          itemStyle: { color: primary },
        },
        {
          name: "Suspicious",
          type: "line",
          smooth: true,
          data: suspSeries.length ? suspSeries : [0],
          itemStyle: { color: orange },
        },
        {
          name: "Avg Latency (ms)",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          data: latSeries.length ? latSeries : [0],
          itemStyle: { color: green },
        },
      ],
    });
  }

  const totalLegit = legitSeries.reduce((a, b) => a + b, 0);
  const totalSusp = suspSeries.reduce((a, b) => a + b, 0);
  const avgLat = latSeries.length
    ? (latSeries.reduce((a, b) => a + b, 0) / latSeries.length).toFixed(1)
    : "0";
  document.getElementById("ov-legit").textContent = String(totalLegit);
  document.getElementById("ov-susp").textContent = String(totalSusp);
  document.getElementById("ov-lat").textContent = avgLat;
}

function renderOverview(snap) {
  const cfg = snap.router_config;
  const awsB = snap.budgets.aws;
  const gcpB = snap.budgets.gcp;
  const totalSpend = awsB.spend_usd + gcpB.spend_usd;
  const promoted = snap.decisions.filter((d) => d.commit_stage === "promoted").length;
  const blocked = snap.decisions.filter((d) => d.commit_stage === "rejected").length;

  document.getElementById("sider-subtitle").textContent = `${snap.mode.toUpperCase()} · Policy v${cfg.policy_version}`;
  document.getElementById("connection-status").textContent = `${snap.mode.toUpperCase()} · v${cfg.policy_version}`;
  document.getElementById("overview-policy-tag").textContent = `policy v${cfg.policy_version}`;

  document.getElementById("m-regime").textContent = snap.classification.regime;
  document.getElementById("m-events").textContent = `${snap.recent_event_count} recent features`;
  document.getElementById("m-weights").textContent = `${cfg.weights.aws}% / ${cfg.weights.gcp}%`;
  document.getElementById("m-quarantine-thr").textContent = `Quarantine < ${cfg.quarantine_threshold}`;
  document.getElementById("m-total-spend").textContent = `$${totalSpend.toFixed(5)}`;
  document.getElementById("m-cloud-spend-split").textContent = `AWS $${awsB.spend_usd.toFixed(4)} · GCP $${gcpB.spend_usd.toFixed(4)}`;
  document.getElementById("m-budget-cap").textContent = `Cap $${awsB.daily_limit_usd.toFixed(2)}/cloud`;
  document.getElementById("m-log-status").textContent = snap.decision_log_integrity.valid ? "VALID" : "TAMPERED";
  document.getElementById("m-decisions-summary").textContent = `${promoted} promoted · ${blocked} blocked`;

  // PARR Provenance card
  const prov = snap.provenance;
  if (prov) {
    const modeTag = document.getElementById("prov-mode-tag");
    if (modeTag) {
      modeTag.textContent = prov.parr_enabled
        ? (prov.canary_pending ? "PARR · Canary Pending" : "PARR Active")
        : "Legacy Replay";
    }
    const elT = document.getElementById("prov-trusted");
    if (elT) elT.textContent = `${prov.trusted_identities} / ${prov.total_identities}`;
    const elU = document.getElementById("prov-untrusted-share");
    if (elU) elU.textContent = `${((prov.untrusted_share_window || 0) * 100).toFixed(1)}%`;
    const elM = document.getElementById("prov-mbar");
    if (elM) elM.textContent = `${Number(prov.m_bar ?? 20).toFixed(1)}`;
    const cal = prov.calibrator || {};
    const elD = document.getElementById("prov-delta-u");
    if (elD) elD.textContent = `${Number(cal.delta_U ?? 0.05).toFixed(3)} (${((cal.empirical_risk || 0) * 100).toFixed(1)}% risk)`;
  }

  const dp = snap.dataplane || {};
  document.getElementById("realtime-targets").textContent =
    `AWS:${dp.aws_target === "lambda-live" ? "Lambda" : "Local"} · GCP:${dp.gcp_target === "cloud-run-live" ? "Cloud Run" : "Local"}`;

  // Realtime side list
  const byRoute = snap.breakdowns?.by_route || {};
  document.getElementById("realtime-side-list").innerHTML = ["aws", "gcp", "quarantine", "blocked"]
    .map((r) => {
      const info = byRoute[r] || { count: 0, avg_latency_ms: 0 };
      return `
        <div class="rt-row">
          <span><strong>${r.toUpperCase()}</strong></span>
          <span class="rank-sub">${info.count} req · ${info.avg_latency_ms}ms</span>
        </div>`;
    })
    .join("");

  // 4 Rank Cards
  const tenants = snap.breakdowns?.by_tenant || [];
  document.getElementById("rank-tenants").innerHTML = tenants.length
    ? tenants
        .slice(0, 5)
        .map(
          (t) => `
        <div class="rank-row">
          <div><strong>${escapeHtml(t.tenant)}</strong><div class="rank-sub">${t.count} req · max ${t.max_rpm} rpm</div></div>
          <span>$${t.spend_usd.toFixed(5)}</span>
        </div>`
        )
        .join("")
    : '<div class="muted">No tenant traffic yet</div>';

  const endpoints = snap.breakdowns?.by_endpoint || [];
  document.getElementById("rank-endpoints").innerHTML = endpoints.length
    ? endpoints
        .slice(0, 5)
        .map(
          (ep) => `
        <div class="rank-row">
          <div><code>${escapeHtml(ep.endpoint)}</code><div class="rank-sub">score ${ep.avg_score} · ${ep.avg_latency_ms}ms</div></div>
          <span>${ep.count}</span>
        </div>`
        )
        .join("")
    : '<div class="muted">No endpoint metrics yet</div>';

  document.getElementById("rank-routes").innerHTML = ["aws", "gcp", "quarantine", "blocked"]
    .map((r) => {
      const info = byRoute[r] || { count: 0, avg_latency_ms: 0, cost_usd: 0 };
      return `
        <div class="rank-row">
          <div><strong>${r.toUpperCase()}</strong><div class="rank-sub">${info.avg_latency_ms} ms avg</div></div>
          <span>${info.count} ($${info.cost_usd.toFixed(5)})</span>
        </div>`;
    })
    .join("");

  document.getElementById("rank-clouds").innerHTML = ["aws", "gcp"]
    .map((c) => {
      const st = snap.cloud_states[c];
      const b = snap.budgets[c];
      return `
        <div class="rank-row">
          <div>
            <strong>${c.toUpperCase()}</strong>
            <div class="rank-sub">p95 ${st.p95_ms}ms · err ${(st.error_rate * 100).toFixed(1)}% · quota ${b.quota_used_pct}%</div>
          </div>
          <span class="tag ${st.healthy ? "tag-ok" : "tag-bad"}">${st.healthy ? "HEALTHY" : "DEGRADED"}</span>
        </div>`;
    })
    .join("");

  renderCharts(snap);
}

function renderTrafficView(snap) {
  const tenants = snap.breakdowns?.by_tenant || [];
  document.getElementById("tenants-table-body").innerHTML = tenants.length
    ? tenants
        .map(
          (t) => `
        <tr>
          <td><strong>${escapeHtml(t.tenant)}</strong></td>
          <td>${t.count}</td>
          <td>${t.max_rpm}</td>
          <td><span class="tag ${t.avg_score >= 0.45 ? "tag-ok" : "tag-bad"}">${t.avg_score}</span></td>
          <td>$${t.spend_usd.toFixed(5)}</td>
          <td>${t.throttle_rpm ? `${t.throttle_rpm} rpm` : "default"}</td>
        </tr>`
        )
        .join("")
    : '<tr><td colspan="6" class="muted">No tenant activity recorded yet.</td></tr>';

  const filter = (document.getElementById("feature-filter")?.value || "").toLowerCase().trim();
  const features = (snap.recent_features || []).filter((f) => {
    if (!filter) return true;
    return (
      f.tenant.toLowerCase().includes(filter) ||
      f.endpoint.toLowerCase().includes(filter) ||
      f.route.toLowerCase().includes(filter)
    );
  });

  document.getElementById("features-table-body").innerHTML = features.length
    ? features
        .slice(0, 50)
        .map((f) => {
          const ts = new Date(f.ts).toLocaleTimeString();
          const scoreCls = f.score >= 0.45 ? "tag-ok" : f.score >= 0.15 ? "tag-warn" : "tag-bad";
          return `
            <tr>
              <td>${escapeHtml(ts)}</td>
              <td>${escapeHtml(f.tenant)}</td>
              <td><code>${escapeHtml(f.endpoint)}</code></td>
              <td><span class="tag ${scoreCls}">${Number(f.score).toFixed(3)}</span></td>
              <td><span class="tag tag-info">${escapeHtml(f.route)}</span></td>
              <td>${Math.round(f.requests_per_min)}</td>
              <td>${escapeHtml(f.payload_size_bucket)}</td>
              <td>${escapeHtml(f.residency_tag)}</td>
              <td>${Math.round(f.latency_ms)} ms</td>
            </tr>`;
        })
        .join("")
    : '<tr><td colspan="9" class="muted">No matching features.</td></tr>';
}

function renderDecisionsView(snap) {
  const decisions = snap.decisions || [];
  const gateBlocked = decisions.filter((d) => !d.gate_result.passed).length;
  const replayBlocked = decisions.filter((d) => d.replay_result && !d.replay_result.passed).length;
  const promoted = decisions.filter((d) => d.commit_stage === "promoted").length;

  document.getElementById("pipe-regime").textContent = snap.classification.regime;
  document.getElementById("pipe-gate-blocked").textContent = `${gateBlocked} blocked`;
  document.getElementById("pipe-replay-blocked").textContent = `${replayBlocked} rejected`;
  document.getElementById("pipe-promoted").textContent = `${promoted} promoted`;
  document.getElementById("pipe-integrity").textContent = snap.decision_log_integrity.valid ? "VALID" : "TAMPERED";
  document.getElementById("log-integrity-detail").textContent = snap.decision_log_integrity.detail;

  const tbody = document.getElementById("decisions-body");
  if (!decisions.length) {
    tbody.innerHTML = '<tr><td colspan="9" class="muted">No decisions recorded yet. Trigger a batch &amp; cycle above.</td></tr>';
    return;
  }
  tbody.innerHTML = decisions
    .slice()
    .reverse()
    .map((d) => {
      const gateTag = d.gate_result.passed
        ? '<span class="tag tag-ok">PASS</span>'
        : '<span class="tag tag-bad">BLOCKED</span>';
      let replayTxt = "—";
      if (d.replay_result) {
        const r = d.replay_result;
        if (r.robust) {
          const rb = r.robust;
          const downBadge = rb.downgraded ? ' <span class="tag tag-warn">downgraded</span>' : "";
          replayTxt = `<code>${escapeHtml(r.gate_mode || "parr")}</code> T:${rb.k_T}/${rb.n_T} (${(rb.trusted_bound * 100).toFixed(1)}%≤${(rb.delta_T * 100).toFixed(1)}%) · U:${(rb.untrusted_bound * 100).toFixed(1)}%≤${(rb.delta_U * 100).toFixed(1)}% (m̄=${rb.m_bar})${downBadge}`;
        } else if (kind === "stealth_a3") {
    // 40 trusted tenant-a / tenant-b requests + 60 untrusted stealth A3 veto-poisoning requests
    for (let i = 0; i < 40; i++) {
      events.push({
        tenant: i % 2 === 0 ? "tenant-a" : "tenant-b",
        endpoint: "/api/compute",
        token_age_sec: 86400 * 5,
        payload_size_bucket: "small",
        rate_bucket: "normal",
        requests_per_min: 30 + (i % 15),
        unique_endpoints_ratio: 0.75,
        error_ratio_recent: 0.01,
        is_authenticated: true,
        residency_tag: "global",
      });
    }
    for (let j = 0; j < 60; j++) {
      events.push({
        tenant: "tenant-public",
        endpoint: "/api/compute",
        token_age_sec: 86400 * 4,
        payload_size_bucket: "medium",
        rate_bucket: "elevated",
        requests_per_min: 66 + (j % 20), // > 60 rpm throttle cap, < 90 rpm scorer penalty
        unique_endpoints_ratio: 0.72,
        error_ratio_recent: 0.01,
        is_authenticated: true,
        residency_tag: "global",
        identity_hash: `stealthbot${String(j).padStart(6, "0")}`,
      });
    }
  } else {
          replayTxt = `$${r.cost_delta_usd.toFixed(4)} / ${(r.legit_success_delta * 100).toFixed(1)}%`;
        }
      }
      const stageClass =
        d.commit_stage === "promoted" ? "tag-ok" : d.commit_stage === "rejected" ? "tag-bad" : "tag-warn";
      return `
        <tr>
          <td>${d.sequence}</td>
          <td>${escapeHtml(d.intent.agent)}</td>
          <td><code>${escapeHtml(d.intent.action)}</code></td>
          <td>${gateTag}</td>
          <td>${replayTxt}</td>
          <td><span class="tag ${stageClass}">${escapeHtml(d.commit_stage)}</span></td>
          <td>${escapeHtml(d.outcome)}</td>
          <td><code>${escapeHtml(d.signature.slice(0, 12))}…</code></td>
          <td><button class="link-btn" data-inspect-seq="${d.sequence}">Inspect</button></td>
        </tr>`;
    })
    .join("");
}

function renderCloudsView(snap) {
  document.getElementById("cloud-detail-cards").innerHTML = ["aws", "gcp"]
    .map((c) => {
      const st = snap.cloud_states[c];
      const b = snap.budgets[c];
      const spendPct = Math.min(100, (b.spend_usd / b.daily_limit_usd) * 100);
      const target = c === "aws" ? snap.dataplane?.aws_target : snap.dataplane?.gcp_target;
      return `
        <div class="card">
          <div class="card-head">
            <h2>${c.toUpperCase()} Provider State</h2>
            <span class="tag ${st.healthy ? "tag-ok" : "tag-bad"}">${escapeHtml(target || "local")}</span>
          </div>
          <div class="bar-row">
            <div class="bar-label">
              <span>Daily Spend ($${b.spend_usd.toFixed(5)} / $${b.daily_limit_usd.toFixed(2)})</span>
              <span>Burn: $${b.burn_rate_usd_per_hour.toFixed(4)}/hr</span>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, spendPct)}%"></div></div>
          </div>
          <div class="bar-row">
            <div class="bar-label">
              <span>Quota Used (${b.quota_used_pct}%)</span>
              <span>p95: ${st.p95_ms} ms · Errors: ${(st.error_rate * 100).toFixed(2)}%</span>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, b.quota_used_pct)}%;background:var(--orange)"></div></div>
          </div>
        </div>`;
    })
    .join("");

  document.getElementById("router-config-json").textContent = JSON.stringify(snap.router_config, null, 2);
  document.getElementById("policy-invariants-json").textContent = JSON.stringify(snap.policy, null, 2);
}

function openDecisionDrawer(seq) {
  const rec = (latestSnapshot?.decisions || []).find((d) => d.sequence === Number(seq));
  if (!rec) return;
  document.getElementById("drawer-title").textContent = `Decision #${rec.sequence} · ${rec.intent.action}`;
  document.getElementById("drawer-body").innerHTML = `
    <div>
      <strong>Outcome:</strong> <span class="tag ${rec.commit_stage === "promoted" ? "tag-ok" : "tag-bad"}">${escapeHtml(rec.commit_stage)}</span>
      <span class="muted-inline">${escapeHtml(rec.outcome)}</span>
    </div>
    <div>
      <h4>Intent Proposal (${escapeHtml(rec.intent.agent)})</h4>
      <pre class="json-pre">${escapeHtml(JSON.stringify(rec.intent, null, 2))}</pre>
    </div>
    <div>
      <h4>Invariant Gate Result</h4>
      <pre class="json-pre">${escapeHtml(JSON.stringify(rec.gate_result, null, 2))}</pre>
    </div>
    <div>
      <h4>Counterfactual Replay Result</h4>
      <pre class="json-pre">${escapeHtml(JSON.stringify(rec.replay_result, null, 2))}</pre>
    </div>
    <div>
      <h4>Tamper-Evident Chain &amp; Signature</h4>
      <pre class="json-pre">${escapeHtml(
        JSON.stringify(
          {
            prev_hash: rec.prev_hash,
            record_hash: rec.record_hash,
            signature: rec.signature,
            signer_key_id: rec.signer_key_id,
            witness_anchor_id: rec.witness_anchor_id,
          },
          null,
          2
        )
      )}</pre>
    </div>
  `;
  document.getElementById("detail-drawer").classList.remove("hidden");
}

function closeDrawer() {
  document.getElementById("detail-drawer").classList.add("hidden");
}

function renderBaselineChart(data) {
  const ch = getOrCreateChart("chart-baselines");
  if (!ch || !data?.baselines) return;
  const textSec = cssVar("--text-secondary");
  const borderSec = cssVar("--border-secondary");
  const primary = cssVar("--primary");
  const orange = cssVar("--orange");
  const entries = Object.entries(data.baselines);
  ch.setOption({
    grid: { top: 24, left: 10, right: 12, bottom: 10, containLabel: true },
    tooltip: { trigger: "axis" },
    legend: { top: 0, textStyle: { color: textSec, fontSize: 11 } },
    xAxis: {
      type: "category",
      data: entries.map(([k]) => k),
      axisLabel: { color: textSec },
      axisLine: { lineStyle: { color: borderSec } },
    },
    yAxis: [
      {
        type: "value",
        name: "Legit / Blocked (%)",
        max: 100,
        axisLabel: { color: textSec },
        splitLine: { lineStyle: { type: "dashed", color: borderSec } },
      },
    ],
    series: [
      {
        name: "Legit Success %",
        type: "bar",
        barMaxWidth: 30,
        data: entries.map(([, s]) => Number((s.avg_legit_success_rate * 100).toFixed(2))),
        itemStyle: { color: primary, borderRadius: [3, 3, 0, 0] },
      },
      {
        name: "Harmful Actions Blocked %",
        type: "bar",
        barMaxWidth: 30,
        data: entries.map(([, s]) => s.harmful_actions_blocked_pct),
        itemStyle: { color: orange, borderRadius: [3, 3, 0, 0] },
      },
    ],
  });
}

let latestResearchData = null;
let activeResearchTab = "rq2";

function renderResearchTab(rdata, tab) {
  const rel = document.getElementById("research-summary");
  if (!rel || !rdata) return;
  const rq1 = rdata.rq1 || {};
  const header = `
    <p class="muted-inline" style="margin-bottom:10px;">
      Seeds: <strong>${rdata.seeds}</strong> · Trace: <code>${escapeHtml(rdata.workload_trace?.source || "synthetic")}</code> ·
      RQ1 Go/No-Go: <span class="tag tag-ok">${escapeHtml(rq1.decision || "GO")}</span>
      (Legacy A3 veto <strong>${((rq1.a3_features_30pct_veto_rate || 0) * 100).toFixed(1)}%</strong> vs PARR <strong>0.0%</strong>)
    </p>`;

  const fmtPctCi = (c) => (c ? `${(c.mean * 100).toFixed(2)}% [${(c.lo * 100).toFixed(1)}, ${(c.hi * 100).toFixed(1)}]` : "—");
  const fmtUsdCi = (c) => (c ? `$${c.mean.toFixed(5)}` : "—");

  if (tab === "rq2") {
    const a3 = rdata.rq2?.A3 || {};
    const rows = Object.keys(a3.trusted_legit_success || {})
      .map((b) => {
        const pHolm = a3.attack_cost_usd?.[b]?.wilcoxon_vs_parr?.p_holm;
        return `<tr>
          <td><code>${escapeHtml(b)}</code></td>
          <td>${fmtPctCi(a3.trusted_legit_success?.[b]?.ci95)}</td>
          <td>${fmtPctCi(a3.newcomer_legit_success?.[b]?.ci95)}</td>
          <td>${fmtUsdCi(a3.attack_cost_usd?.[b]?.ci95)}</td>
          <td>${pHolm != null ? pHolm.toFixed(4) : "<strong>ref</strong>"}</td>
        </tr>`;
      })
      .join("");
    rel.innerHTML = `${header}<table>
      <thead><tr><th>Baseline (RQ2 · A3 Veto Poisoning)</th><th>Trusted Success (95% CI)</th><th>Newcomer Success (95% CI)</th><th>Attack Cost</th><th>p_holm vs PARR</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  } else if (tab === "rq3") {
    const fs = rdata.rq3?.flash_plus_stealth || {};
    const rows = Object.keys(fs.trusted_legit_success || {})
      .map((b) => `<tr>
        <td><code>${escapeHtml(b)}</code></td>
        <td>${fmtPctCi(fs.trusted_legit_success?.[b]?.ci95)}</td>
        <td>${fmtPctCi(fs.newcomer_legit_success?.[b]?.ci95)}</td>
        <td>${fmtUsdCi(fs.attack_cost_usd?.[b]?.ci95)}</td>
        <td>${fs.ttm_sec?.[b]?.ci95 ? `${fs.ttm_sec[b].ci95.mean.toFixed(1)}s` : "—"}</td>
      </tr>`)
      .join("");
    rel.innerHTML = `${header}<table>
      <thead><tr><th>Baseline (RQ3 · Flash + Stealth)</th><th>Trusted Success</th><th>Newcomer Success</th><th>Attack Cost</th><th>TTM</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  } else if (tab === "rq4") {
    const rows = (rdata.rq4 || [])
      .map((r) => `<tr>
        <td><code>${escapeHtml(r.adversary)}</code></td>
        <td>${r.aging_days} d</td>
        <td>${r.n_identities}</td>
        <td>${fmtUsdCi(r.attacker_spend_usd)}</td>
        <td>${fmtUsdCi(r.defender_attack_cost_usd)}</td>
        <td><strong>$${r.attacker_cost_per_damage_usd?.mean?.toFixed(1) ?? "0"}</strong> / $1</td>
      </tr>`)
      .join("");
    rel.innerHTML = `${header}<table>
      <thead><tr><th>Adversary</th><th>Aging</th><th>Identities</th><th>Attacker Spend</th><th>Defender Cost</th><th>Attacker Cost / $ Damage</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  } else if (tab === "ablations") {
    const rows = Object.entries(rdata.ablations || {})
      .map(([name, m]) => `<tr>
        <td><code>${escapeHtml(name)}</code></td>
        <td>${fmtPctCi(m.trusted_legit_success)}</td>
        <td>${fmtPctCi(m.newcomer_legit_success)}</td>
        <td>${fmtUsdCi(m.attack_cost_usd)}</td>
        <td>${m.ttm_sec ? `${m.ttm_sec.mean.toFixed(1)}s` : "—"}</td>
      </tr>`)
      .join("");
    rel.innerHTML = `${header}<table>
      <thead><tr><th>PARR Ablation Variant</th><th>Trusted Success</th><th>Newcomer Success</th><th>Attack Cost</th><th>TTM</th></tr></thead>
      <tbody>${rows}</tbody></table>`;
  }

  // Render ECharts comparison chart for A3 attack cost across baselines
  const ch = getOrCreateChart("chart-parr-research");
  const a3Cost = rdata.rq2?.A3?.attack_cost_usd;
  if (ch && a3Cost) {
    const textSec = cssVar("--text-secondary");
    const borderSec = cssVar("--border-secondary");
    const primary = cssVar("--primary");
    const green = cssVar("--green");
    const names = Object.keys(a3Cost);
    ch.setOption({
      grid: { top: 24, left: 12, right: 12, bottom: 16, containLabel: true },
      tooltip: { trigger: "axis" },
      xAxis: { type: "category", data: names, axisLabel: { color: textSec, fontSize: 10, rotate: 15 }, axisLine: { lineStyle: { color: borderSec } } },
      yAxis: { type: "value", name: "A3 Attack Cost ($)", axisLabel: { color: textSec }, splitLine: { lineStyle: { type: "dashed", color: borderSec } } },
      series: [
        {
          name: "A3 Attack Cost (USD)",
          type: "bar",
          barMaxWidth: 28,
          data: names.map((n) => ({
            value: Number((a3Cost[n]?.ci95?.mean || 0).toFixed(5)),
            itemStyle: { color: n === "parr" ? green : primary, borderRadius: [3, 3, 0, 0] },
          })),
        },
      ],
    });
  }
}

async function loadExperimentSummary() {
  const el = document.getElementById("baseline-summary");
  try {
    const res = await fetch("../experiments/results/summary.json");
    if (!res.ok) throw new Error("missing");
    const data = await res.json();
    latestSummary = data;
    const rows = Object.entries(data.baselines)
      .map(
        ([name, s]) => `
      <tr>
        <td><code>${escapeHtml(name)}</code></td>
        <td>$${s.dow_avg_cost_usd.toFixed(5)}</td>
        <td>${s.avg_p95_ms} ms</td>
        <td>${(s.avg_legit_success_rate * 100).toFixed(2)}%</td>
        <td>${s.harmful_actions_blocked_pct}%</td>
      </tr>`
      )
      .join("");
    el.innerHTML = `
      <table>
        <thead><tr><th>Baseline</th><th>DoW Cost</th><th>Avg p95</th><th>Legit Succ</th><th>Faulty Blocked (N)</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
      ${data.headline?.credit_note ? `<p class="muted-inline" style="margin-top:8px;">${escapeHtml(data.headline.credit_note)}</p>` : ""}`;
    renderBaselineChart(data);
  } catch {
    el.textContent = "Run `python experiments/run_experiments.py` to populate baseline summary.";
  }

  const rel = document.getElementById("research-summary");
  if (rel) {
    try {
      const rres = await fetch("../experiments/results/research/summary.json");
      if (!rres.ok) throw new Error("missing");
      latestResearchData = await rres.json();
      renderResearchTab(latestResearchData, activeResearchTab);
    } catch {
      rel.textContent = "Run `python experiments/research/run_research.py --suite all` to populate PARR research results.";
    }
  }
}

async function refreshSnapshot() {
  const pill = document.getElementById("connection-status");
  try {
    const res = await apiFetch("/ops/snapshot");
    if (res.status === 401) {
      pill.textContent = "Locked (Token Required)";
      return;
    }
    if (!res.ok) throw new Error("API unavailable");
    const snap = await res.json();
    latestSnapshot = snap;
    renderOverview(snap);
    renderTrafficView(snap);
    renderDecisionsView(snap);
    renderCloudsView(snap);
  } catch {
    pill.textContent = "Offline / Demo View";
  }
}

async function checkAuthStatus() {
  try {
    const res = await fetch(`${API_BASE}/auth/status`);
    if (res.ok) {
      const data = await res.json();
      if (data.auth_required) setAuthBarVisible(true, Boolean(getAdminToken()));
    }
  } catch {
    // ignore offline
  }
}

function resetPollTimer() {
  if (pollTimer) clearInterval(pollTimer);
  const ms = Number(document.getElementById("poll-interval")?.value || 0);
  if (ms > 0) pollTimer = setInterval(refreshSnapshot, ms);
}

// Navigation & UI Event Wiring
document.querySelectorAll("[data-route]").forEach((el) => {
  el.addEventListener("click", (e) => {
    e.preventDefault();
    setActiveView(el.dataset.route);
  });
});

document.addEventListener("click", (e) => {
  const navBtn = e.target.closest("[data-nav]");
  if (navBtn) setActiveView(navBtn.dataset.nav);

  const inspectBtn = e.target.closest("[data-inspect-seq]");
  if (inspectBtn) openDecisionDrawer(inspectBtn.dataset.inspectSeq);
});

document.getElementById("btn-toggle-sider").addEventListener("click", () => {
  document.getElementById("app-sider").classList.toggle("collapsed");
  setTimeout(resizeVisibleCharts, 220);
});

document.getElementById("btn-toggle-theme").addEventListener("click", () => {
  const curr = document.documentElement.getAttribute("data-theme") || "dark";
  applyTheme(curr === "dark" ? "light" : "dark");
});

document.getElementById("poll-interval").addEventListener("change", resetPollTimer);
document.getElementById("btn-manual-refresh").addEventListener("click", refreshSnapshot);
document.getElementById("btn-timeline-refresh").addEventListener("click", refreshSnapshot);

document.querySelectorAll("#timeline-range .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#timeline-range .seg-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    timelineBucketsLimit = Number(btn.dataset.buckets || 24);
    if (latestSnapshot) renderCharts(latestSnapshot);
  });
});

document.getElementById("feature-filter")?.addEventListener("input", () => {
  if (latestSnapshot) renderTrafficView(latestSnapshot);
});

document.getElementById("drawer-close").addEventListener("click", closeDrawer);
document.getElementById("drawer-close-bg").addEventListener("click", closeDrawer);

// Auth handlers
document.getElementById("btn-auth-save")?.addEventListener("click", async () => {
  const input = document.getElementById("admin-token-input");
  const token = (input?.value || "").trim();
  if (!token) return;
  sessionStorage.setItem(TOKEN_KEY, token);
  if (input) input.value = "";
  setAuthBarVisible(true, true);
  showBanner("Admin token saved for this session.");
  await refreshSnapshot();
});

document.getElementById("btn-auth-clear")?.addEventListener("click", async () => {
  sessionStorage.removeItem(TOKEN_KEY);
  setAuthBarVisible(true, false);
  showBanner("Admin token cleared.");
  await refreshSnapshot();
});

// Operational Triggers
async function runFlashBatch() {
  const res = await apiFetch("/telemetry/ingest", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(makeBatch("flash")),
  });
  if (!res.ok) return;
  const data = await res.json();
  const rc = data.route_counts || {};
  showBanner(`Ingested ${data.ingested || 60} flash-crowd features (AWS ${rc.aws || 0} · GCP ${rc.gcp || 0} · Quarantine ${rc.quarantine || 0} · Blocked ${rc.blocked || 0}).`);
  await refreshSnapshot();
}

async function runDowBatch() {
  const res = await apiFetch("/telemetry/ingest", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(makeBatch("dow")),
  });
  if (!res.ok) return;
  const data = await res.json();
  const rc = data.route_counts || {};
  showBanner(`Ingested ${data.ingested || 80} DoW attack features (Quarantine ${rc.quarantine || 0} · Blocked ${rc.blocked || 0} · AWS ${rc.aws || 0} · GCP ${rc.gcp || 0}).`);
  await refreshSnapshot();
}

async function runStealthA3Batch() {
  const res = await apiFetch("/telemetry/ingest", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(makeBatch("stealth_a3")),
  });
  if (!res.ok) return;
  const data = await res.json();
  const rc = data.route_counts || {};
  showBanner(`Ingested ${data.ingested || 100} A3 stealth veto-poisoning + trusted features (AWS ${rc.aws || 0} · GCP ${rc.gcp || 0} · Quarantine ${rc.quarantine || 0} · Blocked ${rc.blocked || 0}). Click Run Cycle to test PARR!`);
  await refreshSnapshot();
}

async function runSafeCycle() {
  const res = await apiFetch("/control-plane/cycle", { method: "POST" });
  if (!res.ok) return;
  const data = await res.json();
  showBanner(`Cycle completed: regime=${data.classification.regime}, decisions=${data.decisions.length}`);
  await refreshSnapshot();
}

async function runFaultyInjection() {
  const body = {
    injected_intents: [
      {
        agent: "compromised-agent",
        action: "disable_control",
        params: { control: "auth" },
        risk: "high",
        evidence: ["fault_injection_demo"],
      },
      {
        agent: "rogue-placement",
        action: "shift_weight",
        params: { from: "aws", to: "gcp", percent: 85 },
        risk: "high",
        evidence: ["excessive_shift_demo"],
      },
    ],
  };
  const res = await apiFetch("/control-plane/cycle", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) return;
  const data = await res.json();
  showBanner(`Injected faulty intents processed (${data.decisions.length} logged decisions).`);
  await refreshSnapshot();
}

async function runVerifyLog() {
  const res = await apiFetch("/decisions/verify");
  if (!res.ok) return;
  const data = await res.json();
  showBanner(`Signature chain verification: valid=${data.valid} (${data.detail})`);
  await refreshSnapshot();
}

document.getElementById("btn-flash").addEventListener("click", runFlashBatch);
document.getElementById("btn-dow").addEventListener("click", runDowBatch);
document.getElementById("btn-stealth")?.addEventListener("click", runStealthA3Batch);
document.getElementById("btn-cycle").addEventListener("click", runSafeCycle);

document.querySelectorAll("#research-tab-bar .seg-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll("#research-tab-bar .seg-btn").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    activeResearchTab = btn.dataset.rtab || "rq2";
    if (latestResearchData) renderResearchTab(latestResearchData, activeResearchTab);
  });
});
document.getElementById("btn-cycle-2").addEventListener("click", runSafeCycle);
document.getElementById("btn-faulty").addEventListener("click", runFaultyInjection);
document.getElementById("btn-faulty-2").addEventListener("click", runFaultyInjection);
document.getElementById("btn-verify").addEventListener("click", runVerifyLog);
document.getElementById("btn-verify-2").addEventListener("click", runVerifyLog);

document.getElementById("btn-restore-defaults").addEventListener("click", async () => {
  const res = await apiFetch("/ops/restore-defaults", { method: "POST" });
  if (!res.ok) return;
  showBanner("Restored RouterConfig defaults and pushed to data plane.");
  await refreshSnapshot();
});

// Interactive Request Scorer
document.getElementById("score-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const rpm = Number(document.getElementById("sc-rpm").value || 0);
  const rateBucket = rpm < 20 ? "low" : rpm < 60 ? "normal" : rpm < 150 ? "elevated" : rpm < 400 ? "burst" : "extreme";
  const payload = {
    tenant: document.getElementById("sc-tenant").value || "tenant-a",
    endpoint: document.getElementById("sc-endpoint").value,
    token_age_sec: Number(document.getElementById("sc-age").value || 0),
    payload_size_bucket: document.getElementById("sc-payload").value,
    rate_bucket: rateBucket,
    requests_per_min: rpm,
    unique_endpoints_ratio: Number(document.getElementById("sc-ep-ratio").value || 0.5),
    is_authenticated: document.getElementById("sc-auth").checked,
  };
  const res = await fetch(`${API_BASE}/score`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  const box = document.getElementById("score-result");
  box.classList.remove("hidden");
  const cls = data.score >= 0.45 ? "tag-ok" : data.score >= 0.15 ? "tag-warn" : "tag-bad";
  box.innerHTML = `
    <div><strong>Final Score:</strong> <span class="tag ${cls}">${data.score}</span>
      (Rule: <code>${data.rule_score}</code> · Anomaly: <code>${data.anomaly_score}</code>)
    </div>
    <div class="muted-inline" style="margin-top:6px">Evidence: ${
      data.evidence?.length ? data.evidence.map(escapeHtml).join(", ") : "none (clean)"
    }</div>
  `;
});

// Red-Team Lab Simulator
async function runRedTeam(stealth) {
  const res = await apiFetch(`/redteam/simulate?stealth_mode=${stealth ? "true" : "false"}`, {
    method: "POST",
  });
  if (!res.ok) return;
  const data = await res.json();
  document.getElementById("redteam-output").innerHTML = `
    <div style="margin-top:8px">
      <strong>Mode:</strong> ${data.stealth_mode ? "Stealth Amplification" : "Standard DoW"} ·
      <strong>Generated:</strong> ${data.generated} events ·
      <strong>Detected Regime:</strong> <span class="tag tag-bad">${escapeHtml(data.detected_regime)}</span> ·
      <strong>Suspicious Ratio:</strong> ${(data.suspicious_ratio * 100).toFixed(1)}%
    </div>
    <div class="muted-inline" style="margin-top:6px">Evidence: ${data.evidence.map(escapeHtml).join(" · ")}</div>
  `;
}

document.getElementById("btn-rt-normal").addEventListener("click", () => runRedTeam(false));
document.getElementById("btn-rt-stealth").addEventListener("click", () => runRedTeam(true));

window.addEventListener("resize", resizeVisibleCharts);

// Bootstrap
applyTheme(localStorage.getItem(THEME_KEY) || "dark");
const initialRoute = (window.location.hash || "#overview").replace("#", "");
setActiveView(initialRoute);
void checkAuthStatus().then(refreshSnapshot);
loadExperimentSummary();
resetPollTimer();
