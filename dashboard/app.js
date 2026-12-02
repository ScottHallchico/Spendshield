const API_BASE = window.location.protocol.startsWith("http") ? "" : "http://localhost:8000";
const TOKEN_KEY = "spendshield_admin_token";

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

async function apiFetch(path, options = {}) {
  const headers = new Headers(options.headers || {});
  const token = getAdminToken();
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401) {
    setAuthBarVisible(true, Boolean(token));
    showBanner("Admin token missing or invalid. Enter SPENDSHIELD_ADMIN_TOKEN above.");
  }
  return res;
}

function showBanner(msg) {
  const el = document.getElementById("action-banner");
  el.textContent = msg;
  el.classList.remove("hidden");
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
        requests_per_min: 80,
        unique_endpoints_ratio: 0.7,
        error_ratio_recent: 0.01,
        is_authenticated: true,
        residency_tag: "global",
        route: i % 2 === 0 ? "aws" : "gcp",
        latency_ms: 110,
      });
    }
  } else {
    for (let i = 0; i < 80; i++) {
      events.push({
        tenant: "tenant-dow-attacker",
        endpoint: "/api/report",
        token_age_sec: 30,
        payload_size_bucket: "xl",
        rate_bucket: "extreme",
        requests_per_min: 520,
        unique_endpoints_ratio: 0.05,
        error_ratio_recent: 0.25,
        is_authenticated: false,
        residency_tag: "global",
        route: "aws",
        latency_ms: 280,
      });
    }
  }
  return { source: "dashboard-sim", events };
}

async function checkAuthStatus() {
  try {
    const res = await fetch(`${API_BASE}/auth/status`);
    if (res.ok) {
      const data = await res.json();
      const tok = getAdminToken();
      if (data.auth_required) {
        setAuthBarVisible(true, Boolean(tok));
      }
    }
  } catch {
    // Ignore when offline
  }
}

async function refreshState() {
  const pill = document.getElementById("connection-status");
  try {
    const res = await apiFetch("/state");
    if (res.status === 401) {
      pill.textContent = "Locked (Admin Token Required)";
      return;
    }
    if (!res.ok) throw new Error("API unavailable");
    const state = await res.json();
    const modeLabel = state.mode ? ` [${state.mode}]` : "";
    pill.textContent = `Control Plane${modeLabel} (v${state.router_config.policy_version})`;

    document.getElementById("m-regime").textContent = state.classification.regime;
    document.getElementById("m-events").textContent = `${state.recent_event_count} recent features`;
    document.getElementById("m-weights").textContent =
      `${state.router_config.weights.aws}% / ${state.router_config.weights.gcp}%`;
    document.getElementById("m-quarantine-thr").textContent =
      `Quarantine < ${state.router_config.quarantine_threshold}`;

    const awsB = state.budgets.aws;
    const gcpB = state.budgets.gcp;
    document.getElementById("m-aws-spend").textContent = `$${awsB.spend_usd.toFixed(5)}`;
    document.getElementById("m-aws-quota").textContent = `Quota used: ${awsB.quota_used_pct}%`;
    document.getElementById("m-gcp-spend").textContent = `$${gcpB.spend_usd.toFixed(5)}`;
    document.getElementById("m-gcp-quota").textContent = `Quota used: ${gcpB.quota_used_pct}%`;

    const bars = document.getElementById("cloud-bars");
    bars.innerHTML = ["aws", "gcp"]
      .map((c) => {
        const st = state.cloud_states[c];
        const b = state.budgets[c];
        const spendPct = Math.min(100, (b.spend_usd / b.daily_limit_usd) * 100);
        return `
          <div class="bar-row">
            <div class="bar-label">
              <span>${c.toUpperCase()} Daily Budget ($${b.spend_usd.toFixed(4)} / $${b.daily_limit_usd.toFixed(2)})</span>
              <span>p95: ${st.p95_ms} ms | Quota: ${st.quota_used_pct}%</span>
            </div>
            <div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, spendPct)}%"></div></div>
          </div>`;
      })
      .join("");

    document.getElementById("log-integrity").textContent =
      `Decision log integrity: ${state.decision_log_integrity.valid ? "VALID" : "TAMPERED"} — ${state.decision_log_integrity.detail}`;

    renderDecisions(state.decisions);
  } catch {
    pill.textContent = "Offline / Demo View";
  }
}

function renderDecisions(decisions) {
  const tbody = document.getElementById("decisions-body");
  if (!decisions || decisions.length === 0) {
    tbody.innerHTML = '<tr><td colspan="8" class="muted">No decisions recorded yet. Trigger a batch &amp; cycle above.</td></tr>';
    return;
  }
  tbody.innerHTML = decisions
    .slice()
    .reverse()
    .map((d) => {
      const gateTag = d.gate_result.passed
        ? '<span class="tag tag-ok">PASS</span>'
        : '<span class="tag tag-bad">BLOCKED</span>';
      const replayTxt = d.replay_result
        ? `$${d.replay_result.cost_delta_usd.toFixed(4)} / ${(d.replay_result.legit_success_delta * 100).toFixed(1)}%`
        : "—";
      const stageClass =
        d.commit_stage === "promoted" ? "tag-ok" : d.commit_stage === "rejected" ? "tag-bad" : "tag-warn";
      return `
        <tr>
          <td>${d.sequence}</td>
          <td>${d.intent.agent}</td>
          <td><code>${d.intent.action}</code></td>
          <td>${gateTag}</td>
          <td>${replayTxt}</td>
          <td><span class="tag ${stageClass}">${d.commit_stage}</span></td>
          <td>${d.outcome}</td>
          <td><code>${d.signature.slice(0, 12)}…</code></td>
        </tr>`;
    })
    .join("");
}

async function loadExperimentSummary() {
  const el = document.getElementById("baseline-summary");
  try {
    const res = await fetch("../experiments/results/summary.json");
    if (!res.ok) throw new Error("missing");
    const data = await res.json();
    const rows = Object.entries(data.baselines)
      .map(
        ([name, s]) => `
      <tr>
        <td><code>${name}</code></td>
        <td>$${s.dow_avg_cost_usd.toFixed(5)}</td>
        <td>${s.avg_p95_ms} ms</td>
        <td>${(s.avg_legit_success_rate * 100).toFixed(2)}%</td>
        <td>${s.harmful_actions_blocked_pct}%</td>
      </tr>`
      )
      .join("");
    el.innerHTML = `
      <table>
        <thead><tr><th>Baseline</th><th>DoW Cost</th><th>Avg p95</th><th>Legit Succ</th><th>Harmful Blocked</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>`;
  } catch {
    el.textContent = "Run `python experiments/run_experiments.py` to populate baseline summary.";
  }
}

document.getElementById("btn-auth-save")?.addEventListener("click", async () => {
  const input = document.getElementById("admin-token-input");
  const token = (input?.value || "").trim();
  if (!token) return;
  sessionStorage.setItem(TOKEN_KEY, token);
  if (input) input.value = "";
  setAuthBarVisible(true, true);
  showBanner("Admin token saved for this session.");
  await refreshState();
});

document.getElementById("btn-auth-clear")?.addEventListener("click", async () => {
  sessionStorage.removeItem(TOKEN_KEY);
  setAuthBarVisible(true, false);
  showBanner("Admin token cleared.");
  await refreshState();
});

document.getElementById("btn-flash").addEventListener("click", async () => {
  const res = await apiFetch("/telemetry/ingest", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(makeBatch("flash")),
  });
  if (!res.ok) return;
  showBanner("Ingested 60 flash-crowd request features.");
  await refreshState();
});

document.getElementById("btn-dow").addEventListener("click", async () => {
  const res = await apiFetch("/telemetry/ingest", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(makeBatch("dow")),
  });
  if (!res.ok) return;
  showBanner("Ingested 80 Denial-of-Wallet attack features.");
  await refreshState();
});

document.getElementById("btn-cycle").addEventListener("click", async () => {
  const res = await apiFetch("/control-plane/cycle", { method: "POST" });
  if (!res.ok) return;
  const data = await res.json();
  showBanner(`Cycle completed: regime=${data.classification.regime}, decisions=${data.decisions.length}`);
  await refreshState();
});

document.getElementById("btn-faulty").addEventListener("click", async () => {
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
  await refreshState();
});

document.getElementById("btn-verify").addEventListener("click", async () => {
  const res = await apiFetch("/decisions/verify");
  if (!res.ok) return;
  const data = await res.json();
  showBanner(`Signature chain verification: valid=${data.valid} (${data.detail})`);
  await refreshState();
});

void checkAuthStatus().then(refreshState);
loadExperimentSummary();
