import init, { Simulator } from "./pkg/pipette_wasm_ui.js";

const sourceEl = document.getElementById("source");
const targetEl = document.getElementById("target");
const volumeEl = document.getElementById("volume");
const volumeValueEl = document.getElementById("volume-value");
const speedEl = document.getElementById("speed");
const transferBtn = document.getElementById("transfer-btn");
const resetBtn = document.getElementById("reset-btn");
const statusEl = document.getElementById("status");
const plateEl = document.getElementById("plate");
const topdownCanvas = document.getElementById("topdown-canvas");
const isometricCanvas = document.getElementById("isometric-canvas");
const agentBtn = document.getElementById("agent-btn");
const protocolBtn = document.getElementById("protocol-btn");
const researchProtocolBtn = document.getElementById("research-protocol-btn");
const layoutEl = document.querySelector(".layout");
const leftClusterEl = document.getElementById("left-cluster");
const toggleLeftClusterBtn = document.getElementById("toggle-left-cluster-btn");
const runsAppMountEl = document.getElementById("runs-app");

const topCtx = topdownCanvas.getContext("2d");
const isoCtx = isometricCanvas.getContext("2d");
const API_BASE = "http://localhost:8001";

let sim;
let animating = false;
let lastAnimation = null;
let selectedRunId = null;
let activeRunView = "runs";
let runsVm = null;
let runsRefreshTimer = null;
let selectedRunRefreshTimer = null;
// Keyed by well_id (e.g. "A2"), holds WellOutcome from prediction agent
let _activePredictions = {};

function scheduleRunsRefresh(delayMs = 120) {
  if (runsRefreshTimer) clearTimeout(runsRefreshTimer);
  runsRefreshTimer = setTimeout(() => {
    refreshRuns();
    runsRefreshTimer = null;
  }, delayMs);
}

function scheduleSelectedRunRefresh(runId, delayMs = 180) {
  if (!runId || selectedRunId !== runId) return;
  if (selectedRunRefreshTimer) clearTimeout(selectedRunRefreshTimer);
  selectedRunRefreshTimer = setTimeout(() => {
    showRunDetail(runId);
    selectedRunRefreshTimer = null;
  }, delayMs);
}

function setLeftClusterCollapsed(collapsed) {
  if (!layoutEl || !leftClusterEl || !toggleLeftClusterBtn) return;
  leftClusterEl.classList.toggle("collapsed", collapsed);
  layoutEl.classList.toggle("left-cluster-collapsed", collapsed);
  toggleLeftClusterBtn.textContent = collapsed ? "Expand" : "Collapse";
  toggleLeftClusterBtn.setAttribute("aria-expanded", String(!collapsed));
  try {
    window.localStorage.setItem("left-cluster-collapsed", collapsed ? "1" : "0");
  } catch {}
}

function setRunDetailVisible(visible) {
  if (runsVm) runsVm.setDetailVisible?.(visible);
}

function refreshRuns() {
  return runsVm?.refreshRuns?.();
}

function setActiveRunView(view) {
  activeRunView = view === "protocols" ? "protocols" : "runs";
  if (runsVm) runsVm.setActiveRunView?.(activeRunView);
}

function showRunDetail(runId) {
  selectedRunId = runId;
  return runsVm?.showRunDetail?.(runId);
}

function createRunsPanelApp() {
  const protocolKinds = new Set(["protocol", "researched_protocol"]);
  const state = {
    activeRunView: activeRunView,
    runs: [],
    selectedRunId: null,
    detailVisible: false,
    detailLoading: false,
    detailText: "",
    detailError: "",
  };

  let mountEl = null;

  function visibleRuns() {
    return state.activeRunView === "protocols"
      ? state.runs.filter(run => protocolKinds.has(run.kind))
      : state.runs.filter(run => !protocolKinds.has(run.kind));
  }

  function emptyMessage() {
    return state.activeRunView === "protocols"
      ? "No protocol runs yet."
      : "No runs recorded yet.";
  }

  function render() {
    if (!mountEl) return;

    mountEl.replaceChildren();

    const shell = document.createElement("div");
    shell.className = "runs-shell";

    const sectionHead = document.createElement("div");
    sectionHead.className = "section-head";

    const title = document.createElement("h2");
    title.textContent = "Run History";

    const actions = document.createElement("div");
    actions.className = "runs-actions";

    const replayBtn = document.createElement("button");
    replayBtn.id = "replay-run-btn";
    replayBtn.className = "secondary small";
    replayBtn.type = "button";
    replayBtn.disabled = !state.selectedRunId || state.detailLoading;
    replayBtn.textContent = "Replay";
    replayBtn.addEventListener("click", () => replaySelectedRun());

    const refreshBtn = document.createElement("button");
    refreshBtn.id = "refresh-runs-btn";
    refreshBtn.className = "secondary small";
    refreshBtn.type = "button";
    refreshBtn.textContent = "Refresh";
    refreshBtn.addEventListener("click", () => refreshRuns());

    actions.append(replayBtn, refreshBtn);
    sectionHead.append(title, actions);

    const tabs = document.createElement("div");
    tabs.className = "runs-tabs";
    tabs.setAttribute("role", "tablist");
    tabs.setAttribute("aria-label", "Run views");

    const runsTab = document.createElement("button");
    runsTab.className = `tab-btn${state.activeRunView === "runs" ? " active" : ""}`;
    runsTab.type = "button";
    runsTab.setAttribute("role", "tab");
    runsTab.setAttribute("aria-selected", String(state.activeRunView === "runs"));
    runsTab.textContent = "Runs";
    runsTab.addEventListener("click", () => selectTab("runs"));

    const protocolsTab = document.createElement("button");
    protocolsTab.className = `tab-btn${state.activeRunView === "protocols" ? " active" : ""}`;
    protocolsTab.type = "button";
    protocolsTab.setAttribute("role", "tab");
    protocolsTab.setAttribute("aria-selected", String(state.activeRunView === "protocols"));
    protocolsTab.textContent = "Protocols";
    protocolsTab.addEventListener("click", () => selectTab("protocols"));

    tabs.append(runsTab, protocolsTab);

    const list = document.createElement("div");
    list.className = "runs-list";

    const runs = visibleRuns();
    if (runs.length) {
      for (const run of runs) {
        const runBtn = document.createElement("button");
        runBtn.className = `run-item${run.id === state.selectedRunId ? " selected" : ""}`;
        runBtn.dataset.status = run.status;
        runBtn.dataset.runId = run.id;
        runBtn.type = "button";
        runBtn.addEventListener("click", () => showRunDetail(run.id));

        const titleLine = document.createElement("strong");
        titleLine.textContent = `${run.kind} · ${run.status}`;

        const metaLine = document.createElement("span");
        metaLine.textContent = `${formatRunTime(run.created_at)} · ${run.model}`;

        const summaryLine = document.createElement("span");
        summaryLine.className = "run-summary";
        summaryLine.textContent = run.summary || run.id;

        runBtn.append(titleLine, metaLine, summaryLine);
        list.append(runBtn);
      }
    } else {
      const empty = document.createElement("div");
      empty.className = "meta";
      empty.textContent = emptyMessage();
      list.append(empty);
    }

    const detail = document.createElement("pre");
    if (state.detailVisible) {
      detail.className = "run-detail has-content";
      detail.textContent = state.detailLoading ? "Loading run..." : (state.detailError || state.detailText);
    } else {
      detail.className = "run-detail";
    }

    shell.append(sectionHead, tabs, list, detail);
    mountEl.append(shell);
  }

  function selectTab(view) {
    state.activeRunView = view === "protocols" ? "protocols" : "runs";
    activeRunView = state.activeRunView;
    render();
    refreshRuns();
  }

  async function refreshRuns() {
    try {
      const resp = await fetch(`${API_BASE}/runs?limit=12`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      state.runs = data.runs || [];
      if (!state.runs.some(run => run.id === state.selectedRunId)) {
        state.detailVisible = false;
        state.detailText = "";
        state.detailError = "";
        state.selectedRunId = null;
        selectedRunId = null;
      }
      render();
    } catch (err) {
      state.runs = [];
      state.detailError = `Could not load runs: ${err.message}`;
      render();
    }
  }

  async function showRunDetail(runId) {
    state.selectedRunId = runId;
    selectedRunId = runId;
    state.detailVisible = true;
    state.detailLoading = true;
    state.detailError = "";
    render();
    try {
      const [runResp, traceResp] = await Promise.all([
        fetch(`${API_BASE}/runs/${runId}`),
        fetch(`${API_BASE}/runs/${runId}/trace`),
      ]);
      if (!runResp.ok) throw new Error(`Run HTTP ${runResp.status}`);
      if (!traceResp.ok) throw new Error(`Trace HTTP ${traceResp.status}`);
      const run = await runResp.json();
      const trace = await traceResp.json();
      const spans = (trace.spans || []).map(span => ({
        name: span.name,
        type: span.attributes?.["ag2.span.type"] || span.attributes?.["gen_ai.operation.name"] || span.kind,
        duration_ms: span.duration_ms,
        status: span.status,
      }));
      state.detailText = JSON.stringify({
        id: run.id,
        kind: run.kind,
        status: run.status,
        trace_id: run.trace_id,
        request: run.request,
        events: run.events,
        result: run.result,
        error: run.error,
        spans,
      }, null, 2);
    } catch (err) {
      state.detailError = `Could not load run: ${err.message}`;
      state.detailText = "";
    } finally {
      state.detailLoading = false;
      render();
    }
  }

  function setDetailVisible(visible) {
    state.detailVisible = Boolean(visible);
    render();
  }

  function setActiveRunView(nextView) {
    state.activeRunView = nextView === "protocols" ? "protocols" : "runs";
    activeRunView = state.activeRunView;
    render();
  }

  function mount(el) {
    mountEl = el;
    render();
    return api;
  }

  const api = {
    mount,
    refreshRuns,
    showRunDetail,
    setDetailVisible,
    setActiveRunView,
    get activeRunView() {
      return state.activeRunView;
    },
    set activeRunView(view) {
      setActiveRunView(view);
    },
    get detailVisible() {
      return state.detailVisible;
    },
    set detailVisible(visible) {
      setDetailVisible(visible);
    },
  };

  return api;
}

// ── Agent WebSocket ───────────────────────────────────────────────────────
// Connects to the FastAPI backend at ws://localhost:8001/ws.
// Queues incoming transfer/reset commands so they play sequentially even
// when the agent fires multiple tool calls rapidly.
let _wsCommandQueue = Promise.resolve();

function connectAgentWS() {
  const ws = new WebSocket("ws://localhost:8001/ws");

  ws.addEventListener("open", () => {
    console.log("[agent-ws] connected");
    // Keep-alive ping every 20 s
    setInterval(() => { if (ws.readyState === WebSocket.OPEN) ws.send("ping"); }, 20_000);
  });

  ws.addEventListener("message", (ev) => {
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }

    if (msg.run_id) {
      scheduleRunsRefresh();
      scheduleSelectedRunRefresh(msg.run_id);
    }

    if (msg.type === "run_updated" && msg.run) {
      const run = msg.run;
      if (selectedRunId === run.id) {
        scheduleSelectedRunRefresh(run.id, 0);
      }
    }

    if (msg.type === "run_started") {
      statusEl.textContent = `${msg.kind} run started: ${msg.run_id}`;
    } else if (msg.type === "plate_config") {
      const wells = msg.wells.map(well => ({
        id: well.id,
        sample: well.sample,
        color: well.color,
        volume_ul: Number(well.volume_ul),
        concentration_mg_ml: Number(well.concentration_mg_ml ?? 0),
      }));
      sim.load_wells_json(JSON.stringify(wells));
      volumeEl.value = "20";
      speedEl.value = "1";
      lastAnimation = null;
      statusEl.innerHTML =
        `<strong>${msg.title}</strong><br>` +
        `<span>${msg.abstract}</span>`;
      syncUI();
    } else if (msg.type === "research_evidence") {
      const count = Array.isArray(msg.evidence) ? msg.evidence.length : 0;
      statusEl.textContent = `Loaded ${count} protocol evidence source${count === 1 ? "" : "s"}.`;
    } else if (msg.type === "transfer") {
      _wsCommandQueue = _wsCommandQueue.then(async () => {
        if (animating) await _waitForIdle();
        const src = Number(msg.source);
        const dst = Number(msg.target);
        const vol = Number(msg.volume_ul);
        // Show step reason in status bar while animating
        if (msg.step_reason) statusEl.textContent = `Step: ${msg.step_reason}`;
        // Align WASM simulator state with what the backend did
        sim.set_source(src);
        sim.set_target(dst);
        sim.set_transfer_ul(vol);
        animating = true;
        syncUI();
        await animateTransfer(src, dst, Number(speedEl.value));
        sim.transfer();
        animating = false;
        syncUI();
      });
    } else if (msg.type === "predictions") {
      // Show prediction overlays on well cards and store for canvas
      _activePredictions = {};
      msg.outcomes.forEach(o => { _activePredictions[o.well_id] = o; });
      statusEl.innerHTML =
        `<strong>Prediction:</strong> ${msg.assessment}<br>` +
        `<em style="font-size:0.82em;opacity:0.7">Transfers about to begin…</em>`;
      renderPredictionOverlays();
    } else if (msg.type === "protocol_done") {
      _activePredictions = {};
      renderPredictionOverlays();
      statusEl.innerHTML =
        `<strong>Protocol complete</strong> — ${msg.steps} steps.<br>` +
        `<em>${msg.assessment}</em>`;
      if (agentBtn) { agentBtn.disabled = false; agentBtn.textContent = "🤖 Run Agent"; }
      if (protocolBtn) { protocolBtn.disabled = false; protocolBtn.textContent = "🧬 Run Protocol Agent"; }
      if (researchProtocolBtn) { researchProtocolBtn.disabled = false; researchProtocolBtn.textContent = "Research Real Protocol"; }
    } else if (msg.type === "reset") {
      _activePredictions = {};
      _wsCommandQueue = _wsCommandQueue.then(() => {
        sim.reset();
        volumeEl.value = "20";
        speedEl.value = "1";
        lastAnimation = null;
        syncUI();
      });
    } else if (msg.type === "plate_read") {
      statusEl.textContent = `Plate read complete — ${Object.keys(msg.readings).length} wells measured.`;
    } else if (msg.type === "agent_done") {
      statusEl.textContent = `Agent finished. ${msg.report?.slice(0, 120) ?? ""}…`;
      if (agentBtn) { agentBtn.disabled = false; agentBtn.textContent = "🤖 Run Agent"; }
      if (researchProtocolBtn) { researchProtocolBtn.disabled = false; researchProtocolBtn.textContent = "Research Real Protocol"; }
    } else if (msg.type === "agent_error") {
      statusEl.textContent = `Agent error: ${msg.error}`;
      if (agentBtn) { agentBtn.disabled = false; agentBtn.textContent = "🤖 Run Agent"; }
      if (protocolBtn) { protocolBtn.disabled = false; protocolBtn.textContent = "🧬 Run Protocol Agent"; }
      if (researchProtocolBtn) { researchProtocolBtn.disabled = false; researchProtocolBtn.textContent = "Research Real Protocol"; }
    }
  });

  ws.addEventListener("close", () => {
    console.log("[agent-ws] disconnected — retrying in 3s");
    setTimeout(connectAgentWS, 3000);
  });

  ws.addEventListener("error", () => ws.close());
}

function _waitForIdle() {
  return new Promise(resolve => {
    const poll = setInterval(() => {
      if (!animating) { clearInterval(poll); resolve(); }
    }, 100);
  });
}

// Render prediction badges on well cards (called when predictions arrive / clear)
function renderPredictionOverlays() {
  document.querySelectorAll(".well-card").forEach(card => {
    card.querySelector(".prediction-badge")?.remove();
  });
  if (!Object.keys(_activePredictions).length) return;

  document.querySelectorAll(".well-card").forEach(card => {
    const header = card.querySelector("header strong");
    if (!header) return;
    const wellId = header.textContent.trim();
    const pred = _activePredictions[wellId];
    if (!pred) return;

    const badge = document.createElement("div");
    badge.className = "prediction-badge";
    badge.style.cssText =
      "margin-top:6px;padding:4px 6px;border-radius:6px;font-size:0.78em;" +
      `background:${pred.predicted_color_hex}22;border:1px solid ${pred.predicted_color_hex};` +
      "color:#1a2a3a;line-height:1.35;";
    badge.innerHTML =
      `<span style="font-weight:600">Predicted</span><br>` +
      `${pred.reaction_summary}<br>` +
      `<span style="opacity:0.7">${pred.predicted_concentration_mg_ml.toFixed(2)} mg/mL · ${pred.confidence}</span>`;
    card.appendChild(badge);
  });
}

connectAgentWS();

const PLATE_LAYOUT = {
  rows: 2,
  cols: 6,
};

function clamp01(v) {
  return Math.max(0, Math.min(1, v));
}

function hexToRgba(hex, alpha = 1) {
  const clean = hex.startsWith("#") ? hex.slice(1) : hex;
  if (clean.length !== 6) return `rgba(120,120,120,${alpha})`;
  const r = Number.parseInt(clean.slice(0, 2), 16);
  const g = Number.parseInt(clean.slice(2, 4), 16);
  const b = Number.parseInt(clean.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function wellGridPosition(index) {
  const row = Math.floor(index / PLATE_LAYOUT.cols);
  const col = index % PLATE_LAYOUT.cols;
  return { row, col };
}

function wellTopPosition(index, width, height) {
  const { row, col } = wellGridPosition(index);
  const stepX = width / (PLATE_LAYOUT.cols + 1);
  const stepY = height / (PLATE_LAYOUT.rows + 1);
  return {
    x: stepX * (col + 1),
    y: stepY * (row + 1),
  };
}

function wellIsoPosition(index, width, height) {
  const { row, col } = wellGridPosition(index);
  // Wells sit on the worktable — leave room at top for rail (26px) and Z-arm
  const originX = width * 0.10;
  const originY = height * 0.36;   // start below rail + pipette rest area
  const colStepX = width * 0.130;
  const colStepY = height * 0.038;
  const rowStepX = width * 0.056;
  const rowStepY = height * 0.295; // rows spread vertically but stay above floor
  return {
    x: originX + col * colStepX + row * rowStepX,
    y: originY + row * rowStepY + col * colStepY,
  };
}

// ====================================================================
// FX SYSTEM — separate particle + ripple pools per canvas
// ====================================================================

const topFX = { particles: [], ripples: [] };
const isoFX = { particles: [], ripples: [] };

function clearFX() {
  topFX.particles = []; topFX.ripples = [];
  isoFX.particles = []; isoFX.ripples = [];
}

function _spawnDroplet(fx, tipX, tipY, targetX, targetY, color) {
  fx.particles.push({
    x: tipX + (Math.random() - 0.5) * 5,
    y: tipY,
    vx: (Math.random() - 0.5) * 2,
    vy: 0.6 + Math.random() * 1.4,
    targetX, targetY,
    color,
    r: 2.5 + Math.random() * 2,
    alpha: 0.92,
    isDispense: true,
  });
}

function _spawnAspirateParticle(fx, wellX, wellY, tipX, tipY, color) {
  const dx = tipX - wellX, dy = tipY - wellY;
  const d = Math.hypot(dx, dy) || 1;
  const speed = 2.2 + Math.random() * 1.4;
  fx.particles.push({
    x: wellX + (Math.random() - 0.5) * 12,
    y: wellY + (Math.random() - 0.5) * 5,
    vx: (dx / d) * speed,
    vy: (dy / d) * speed,
    color,
    r: 1.5 + Math.random() * 1.8,
    alpha: 0.8,
    isAspiration: true,
  });
}

function _spawnRipple(fx, x, y, color) {
  fx.ripples.push({ x, y, r: 3, maxR: 28, alpha: 0.65, color });
}

function tickFX(fx, targetX, targetY) {
  const land = [];
  for (const p of fx.particles) {
    p.x += p.vx;
    p.y += p.vy;
    if (p.isDispense) {
      p.vy += 0.22;
      p.alpha -= 0.016;
      if (p.y >= targetY - 6) {
        _spawnRipple(fx, targetX, targetY, p.color);
        land.push(p);
      }
    } else {
      p.alpha -= 0.048;
    }
  }
  fx.particles = fx.particles.filter(p => p.alpha > 0.02 && !land.includes(p));
  for (const r of fx.ripples) { r.r += 1.4; r.alpha *= 0.87; }
  fx.ripples = fx.ripples.filter(r => r.r < r.maxR && r.alpha > 0.04);
}

function drawFX(ctx, fx) {
  for (const p of fx.particles) {
    ctx.save();
    ctx.globalAlpha = p.alpha;
    ctx.fillStyle = p.color;
    ctx.beginPath();
    ctx.arc(p.x, p.y, p.r, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }
  for (const r of fx.ripples) {
    ctx.save();
    ctx.globalAlpha = r.alpha;
    ctx.strokeStyle = r.color;
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.arc(r.x, r.y, r.r, 0, Math.PI * 2);
    ctx.stroke();
    ctx.restore();
  }
}

// ====================================================================
// PIPETTE RENDERERS
// ====================================================================

// ====================================================================
// MACHINE BODY RENDERERS  (always drawn, even at rest)
// ====================================================================

// ── Top-down: machine enclosure + X-rail + carriage + Z-arm ─────────
function drawMachineTopDown(ctx, W, H, tipX, tipY) {
  const RAIL_Y   = 46;
  const RAIL_L   = 30, RAIL_R = W - 90; // leave room for right panel
  ctx.save();

  // Outer casing
  ctx.fillStyle = "#c8d6ea";
  ctx.strokeStyle = "#7090b4";
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.roundRect(3, 3, W - 6, H - 6, 14);
  ctx.fill(); ctx.stroke();

  // Inner workspace deck
  ctx.fillStyle = "#b0c4dc";
  ctx.beginPath();
  ctx.roundRect(16, 16, W - 106, H - 32, 8);
  ctx.fill();

  // Right: touchscreen panel
  ctx.fillStyle = "#e8f3ff";
  ctx.strokeStyle = "#5876a0";
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.roundRect(W - 86, 20, 72, H - 40, 8);
  ctx.fill(); ctx.stroke();
  // Screen bezel
  ctx.fillStyle = "#111e30";
  ctx.beginPath();
  ctx.roundRect(W - 80, 30, 60, 100, 4);
  ctx.fill();
  // Screen content (glowing text)
  ctx.fillStyle = "#00cc55"; ctx.font = "bold 8px sans-serif"; ctx.textAlign = "center";
  ctx.fillText("HOME", W - 50, 50);
  ctx.fillStyle = "#22ee66"; ctx.beginPath(); ctx.arc(W - 50, 63, 8, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = "#e0ffe6"; ctx.font = "7px sans-serif";
  ctx.fillText("READY", W - 50, 82);
  ctx.fillStyle = "#4488ff"; ctx.fillText("RUN PROTOCOL", W - 50, 96);
  ctx.fillStyle = "#aac4e0"; ctx.fillText("SETTINGS", W - 50, 108);
  ctx.fillStyle = "#aac4e0"; ctx.fillText("MAINTENANCE", W - 50, 120);
  // Bottom panel text
  ctx.fillStyle = "#3a5a78"; ctx.font = "bold 9px Space Grotesk, sans-serif";
  ctx.fillText("PIPETBOT S1", W - 50, H - 36);
  // Status LED
  ctx.fillStyle = "#22ee66"; ctx.shadowBlur = 7; ctx.shadowColor = "#22ee66";
  ctx.beginPath(); ctx.arc(W - 50, H - 22, 5, 0, Math.PI * 2); ctx.fill();
  ctx.shadowBlur = 0;
  ctx.textAlign = "left";

  // Machine brand label on workspace
  ctx.fillStyle = "#3a5070"; ctx.font = "bold 11px Space Grotesk, sans-serif";
  ctx.textAlign = "center"; ctx.fillText("PIPETBOT S1", (W - 86) / 2, 14);
  ctx.textAlign = "left";

  // Status LED bottom-left
  ctx.fillStyle = "#22ee66"; ctx.shadowBlur = 5; ctx.shadowColor = "#22ee66";
  ctx.beginPath(); ctx.arc(26, H - 12, 4, 0, Math.PI * 2); ctx.fill();
  ctx.shadowBlur = 0;

  // X-axis rail
  ctx.fillStyle = "#243a58";
  ctx.beginPath(); ctx.roundRect(RAIL_L, RAIL_Y - 6, RAIL_R - RAIL_L, 12, 4); ctx.fill();
  // Rail sheen
  ctx.fillStyle = "rgba(255,255,255,0.22)";
  ctx.beginPath(); ctx.roundRect(RAIL_L + 4, RAIL_Y - 3, RAIL_R - RAIL_L - 8, 5, 2); ctx.fill();
  // Rail end caps
  ctx.fillStyle = "#182840";
  for (const ex of [RAIL_L, RAIL_R]) {
    ctx.beginPath(); ctx.arc(ex, RAIL_Y, 9, 0, Math.PI * 2); ctx.fill();
  }

  // Carriage (clamped to rail)
  const carX = Math.max(RAIL_L + 16, Math.min(RAIL_R - 16, tipX));
  ctx.fillStyle = "#deeaff"; ctx.strokeStyle = "#243a58"; ctx.lineWidth = 1.5;
  ctx.shadowBlur = 5; ctx.shadowColor = "rgba(30,70,150,0.3)";
  ctx.beginPath(); ctx.roundRect(carX - 18, RAIL_Y - 12, 36, 24, 6); ctx.fill(); ctx.stroke();
  ctx.shadowBlur = 0;
  ctx.fillStyle = "#243a58";
  ctx.beginPath(); ctx.arc(carX, RAIL_Y, 4, 0, Math.PI * 2); ctx.fill();

  // Cable drag chain (carriage → right wall)
  const cStart = carX + 19, cEnd = RAIL_R - 2;
  if (cStart < cEnd) {
    const segs = 8;
    for (let i = 0; i < segs; i++) {
      const x0 = cStart + i * (cEnd - cStart) / segs;
      const x1 = cStart + (i + 1) * (cEnd - cStart) / segs;
      ctx.strokeStyle = i % 2 === 0 ? "#1a2c44" : "#2a3e58";
      ctx.lineWidth = 5; ctx.lineCap = "butt";
      ctx.beginPath(); ctx.moveTo(x0, RAIL_Y); ctx.lineTo(x1, RAIL_Y); ctx.stroke();
    }
  }

  // Z-arm dashed guide from carriage down to tip
  ctx.strokeStyle = "rgba(36,58,88,0.38)";
  ctx.lineWidth = 2; ctx.setLineDash([5, 4]);
  ctx.beginPath(); ctx.moveTo(carX, RAIL_Y + 13); ctx.lineTo(tipX, tipY - 18); ctx.stroke();
  ctx.setLineDash([]);
  ctx.restore();
}

// ── Top-down: 8-channel pipette head viewed from above ──────────────
function drawPipetteTopDown(ctx, cx, cy, inTipColor) {
  ctx.save();
  const N = 8, SP = 8, totalW = (N - 1) * SP;
  const startX = cx - totalW / 2;

  ctx.shadowBlur = 8; ctx.shadowColor = "rgba(20,60,160,0.2)";
  ctx.fillStyle = "#f0f7ff"; ctx.strokeStyle = "#1a3060"; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.roundRect(startX - 8, cy - 28, totalW + 16, 36, 6);
  ctx.fill(); ctx.stroke(); ctx.shadowBlur = 0;

  if (inTipColor) {
    ctx.globalAlpha = 0.52; ctx.fillStyle = inTipColor;
    ctx.beginPath(); ctx.roundRect(startX - 4, cy - 23, totalW + 8, 18, 4);
    ctx.fill(); ctx.globalAlpha = 1;
  }
  // Retention ring
  ctx.fillStyle = "#1460cc";
  ctx.beginPath(); ctx.roundRect(startX - 8, cy - 5, totalW + 16, 7, 2); ctx.fill();
  // 8 tip openings (circles from above)
  for (let i = 0; i < N; i++) {
    const nx = startX + i * SP;
    ctx.fillStyle = inTipColor ? hexToRgba(inTipColor, 0.9) : "#78a8d0";
    ctx.strokeStyle = "#0e2848"; ctx.lineWidth = 0.7;
    ctx.beginPath(); ctx.arc(nx, cy + 7, 3, 0, Math.PI * 2);
    ctx.fill(); ctx.stroke();
  }
  ctx.restore();
}

// ── Iso: machine enclosure frame (pillars + X-rail + status) ────────
function drawMachineIso(ctx, W, H, tipX, tipY) {
  const RAIL_Y = 26;
  const PL = 12, PR = W - 12;
  const FLOOR_Y = H - 22;
  ctx.save();

  // Left pillar
  ctx.fillStyle = "#c0d0e6"; ctx.strokeStyle = "#6882a8"; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.roundRect(PL - 10, RAIL_Y - 8, 20, FLOOR_Y - RAIL_Y + 16, 4);
  ctx.fill(); ctx.stroke();
  // Right pillar
  ctx.beginPath(); ctx.roundRect(PR - 10, RAIL_Y - 8, 20, FLOOR_Y - RAIL_Y + 16, 4);
  ctx.fill(); ctx.stroke();
  // Floor shelf
  ctx.fillStyle = "#aac0da"; ctx.strokeStyle = "#6080a4"; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.roundRect(PL - 10, FLOOR_Y, PR - PL + 20, 16, 4);
  ctx.fill(); ctx.stroke();

  // X-axis rail beam
  ctx.fillStyle = "#1e3050";
  ctx.beginPath(); ctx.roundRect(PL + 6, RAIL_Y - 5, PR - PL - 12, 10, 4); ctx.fill();
  ctx.fillStyle = "rgba(255,255,255,0.22)";
  ctx.beginPath(); ctx.roundRect(PL + 12, RAIL_Y - 2, PR - PL - 24, 4, 2); ctx.fill();
  // Rail end mounts
  ctx.fillStyle = "#142440";
  for (const ex of [PL + 2, PR - 12]) {
    ctx.beginPath(); ctx.roundRect(ex, RAIL_Y - 9, 12, 18, 3); ctx.fill();
  }

  // Title + LED
  ctx.fillStyle = "#2e4870"; ctx.font = "bold 11px Space Grotesk, sans-serif";
  ctx.textAlign = "center"; ctx.fillText("PIPETBOT S1", W / 2, 16); ctx.textAlign = "left";
  ctx.fillStyle = "#22ee66"; ctx.shadowBlur = 6; ctx.shadowColor = "#22ee66";
  ctx.beginPath(); ctx.arc(PL + 22, RAIL_Y + 22, 4, 0, Math.PI * 2); ctx.fill();
  ctx.shadowBlur = 0;

  // Carriage on rail
  const carX = Math.max(PL + 18, Math.min(PR - 18, tipX));
  ctx.fillStyle = "#ddeaff"; ctx.strokeStyle = "#1e3050"; ctx.lineWidth = 1.5;
  ctx.shadowBlur = 4; ctx.shadowColor = "rgba(30,70,140,0.22)";
  ctx.beginPath(); ctx.roundRect(carX - 18, RAIL_Y - 12, 36, 24, 6); ctx.fill(); ctx.stroke();
  ctx.shadowBlur = 0;
  ctx.fillStyle = "#1e3050";
  ctx.beginPath(); ctx.arc(carX, RAIL_Y, 4, 0, Math.PI * 2); ctx.fill();

  // Cable drag chain (carriage → right)
  const cStart = carX + 19, cEnd = PR - 14;
  if (cStart < cEnd) {
    const segs = 8;
    for (let i = 0; i < segs; i++) {
      const x0 = cStart + i * (cEnd - cStart) / segs;
      const x1 = cStart + (i + 1) * (cEnd - cStart) / segs;
      ctx.strokeStyle = i % 2 === 0 ? "#182840" : "#263a58";
      ctx.lineWidth = 5; ctx.lineCap = "butt";
      ctx.beginPath(); ctx.moveTo(x0, RAIL_Y); ctx.lineTo(x1, RAIL_Y); ctx.stroke();
    }
  }

  // Z-arm
  ctx.strokeStyle = "rgba(30,48,80,0.55)"; ctx.lineWidth = 4; ctx.lineCap = "round";
  ctx.beginPath(); ctx.moveTo(carX, RAIL_Y + 12); ctx.lineTo(tipX, tipY - 48); ctx.stroke();
  // Z-arm housing
  ctx.fillStyle = "#d0e0f4"; ctx.strokeStyle = "#3a5880"; ctx.lineWidth = 1;
  ctx.beginPath(); ctx.roundRect(tipX - 8, tipY - 56, 16, 18, 3); ctx.fill(); ctx.stroke();

  ctx.restore();
}

// ── Iso: 8-channel pipette head front view ───────────────────────────
function drawPipetteIso(ctx, cx, cy, inTipColor) {
  ctx.save();
  const N = 8, SP = 8.5, totalW = (N - 1) * SP;
  const startX = cx - totalW / 2;
  const BH = 40;

  // Drop shadow
  ctx.globalAlpha = 0.15; ctx.fillStyle = "#000";
  ctx.beginPath(); ctx.ellipse(cx + 3, cy + 14, totalW / 2 + 12, 6, 0, 0, Math.PI * 2);
  ctx.fill(); ctx.globalAlpha = 1;

  // Barrel
  ctx.shadowBlur = 8; ctx.shadowColor = "rgba(20,60,180,0.22)";
  ctx.fillStyle = "#eaf4ff"; ctx.strokeStyle = "#183060"; ctx.lineWidth = 1.5;
  ctx.beginPath(); ctx.roundRect(startX - 8, cy - BH, totalW + 16, BH - 4, 6);
  ctx.fill(); ctx.stroke(); ctx.shadowBlur = 0;

  // Liquid in barrel
  if (inTipColor) {
    ctx.globalAlpha = 0.62; ctx.fillStyle = inTipColor;
    ctx.beginPath(); ctx.roundRect(startX - 4, cy - BH + 5, totalW + 8, BH - 18, 4);
    ctx.fill(); ctx.globalAlpha = 1;
  }

  // Label
  ctx.fillStyle = "#3a527a"; ctx.font = "bold 7px sans-serif"; ctx.textAlign = "center";
  ctx.fillText("8-CH", cx, cy - BH / 2 + 4); ctx.textAlign = "left";

  // Retention clip
  ctx.fillStyle = "#1260cc";
  ctx.beginPath(); ctx.roundRect(startX - 8, cy - 10, totalW + 16, 8, 2); ctx.fill();

  // 8 tip cones
  for (let i = 0; i < N; i++) {
    const nx = startX + i * SP;
    ctx.fillStyle = "#b8d4f0"; ctx.strokeStyle = "#1a3050"; ctx.lineWidth = 0.8;
    ctx.beginPath();
    ctx.moveTo(nx - 3.5, cy - 2); ctx.lineTo(nx + 3.5, cy - 2);
    ctx.lineTo(nx + 1.8, cy + 13); ctx.lineTo(nx - 1.8, cy + 13);
    ctx.closePath(); ctx.fill(); ctx.stroke();
    ctx.fillStyle = inTipColor ? hexToRgba(inTipColor, 0.9) : "#4a6e92";
    ctx.beginPath(); ctx.arc(nx, cy + 13, 1.6, 0, Math.PI * 2); ctx.fill();
  }
  ctx.restore();
}

// ====================================================================
// CANVAS RENDERERS
// ====================================================================

function drawTopDown(state, anim = null) {
  const W = topdownCanvas.width, H = topdownCanvas.height;
  topCtx.clearRect(0, 0, W, H);

  // Resolve tip position (rest = centre above plate, animated = from anim)
  const REST_X = (W - 90) / 2;
  const REST_Y = 46;
  const tipX = anim ? anim.tipX : REST_X;
  const tipY = anim ? anim.tipY : REST_Y;

  // ── Background gradient ───────────────────────────────────────────
  const bg = topCtx.createLinearGradient(0, 0, W, H);
  bg.addColorStop(0, "#dce8f8"); bg.addColorStop(1, "#c8d8ee");
  topCtx.fillStyle = bg; topCtx.fillRect(0, 0, W, H);

  // ── Machine body (enclosure + rail + carriage + Z-arm) ───────────
  drawMachineTopDown(topCtx, W, H, tipX, tipY);

  // ── Row/col labels ────────────────────────────────────────────────
  topCtx.font = "10px Space Grotesk, sans-serif";
  topCtx.fillStyle = "#7090b0"; topCtx.textAlign = "center";
  for (let c = 0; c < 6; c++)
    topCtx.fillText(String(c + 1), ((W - 90) / 7) * (c + 1), 62);
  for (let r = 0; r < 2; r++) {
    topCtx.textAlign = "right";
    topCtx.fillText(String.fromCharCode(65 + r), 22, ((H - 20) / 3) * (r + 1) + 68);
  }
  topCtx.textAlign = "left";

  // ── Animated volume overrides ─────────────────────────────────────
  const vols = state.wells.map(w => w.volume_ul);
  if (anim) {
    if (anim.srcVolNow !== undefined) vols[anim.source] = anim.srcVolNow;
    if (anim.dstVolNow !== undefined) vols[anim.target] = anim.dstVolNow;
  }

  // ── Wells ─────────────────────────────────────────────────────────
  state.wells.forEach((well, idx) => {
    const p = wellTopPosition(idx, W - 90, H - 20);
    p.y += 20; // shift down to leave room for rail
    const level = clamp01(vols[idx] / 260);
    const fillR = 9 + level * 13;
    const isSrc = idx === state.source, isDst = idx === state.target;

    topCtx.shadowBlur = 5; topCtx.shadowColor = "rgba(40,80,160,0.1)";
    topCtx.fillStyle = "#fff";
    topCtx.beginPath(); topCtx.arc(p.x, p.y, 22, 0, Math.PI * 2); topCtx.fill();
    topCtx.shadowBlur = 0;

    topCtx.fillStyle = hexToRgba(well.color, 0.88);
    topCtx.beginPath(); topCtx.arc(p.x, p.y, fillR, 0, Math.PI * 2); topCtx.fill();

    topCtx.save(); topCtx.globalAlpha = 0.35; topCtx.fillStyle = "#fff";
    topCtx.beginPath(); topCtx.arc(p.x - fillR * 0.28, p.y - fillR * 0.28, fillR * 0.38, 0, Math.PI * 2);
    topCtx.fill(); topCtx.restore();

    topCtx.strokeStyle = isSrc ? "#0f7f72" : isDst ? "#cf5a2e" : "#7494b8";
    topCtx.lineWidth = isSrc || isDst ? 2.5 : 1.4;
    topCtx.beginPath(); topCtx.arc(p.x, p.y, 22, 0, Math.PI * 2); topCtx.stroke();

    topCtx.fillStyle = "#1d3248"; topCtx.font = "bold 10px Space Grotesk, sans-serif";
    topCtx.textAlign = "center"; topCtx.fillText(well.id, p.x, p.y + 36);
  });
  topCtx.textAlign = "left";

  // ── Travel path (animation only) ─────────────────────────────────
  if (anim) {
    const sp = wellTopPosition(anim.source, W - 90, H - 20); sp.y += 20;
    const tp = wellTopPosition(anim.target, W - 90, H - 20); tp.y += 20;
    const srcColor = state.wells[anim.source].color;

    topCtx.save();
    topCtx.strokeStyle = "rgba(30,100,220,0.16)";
    topCtx.setLineDash([6, 6]); topCtx.lineWidth = 1.5;
    topCtx.beginPath(); topCtx.moveTo(sp.x, sp.y); topCtx.lineTo(tp.x, tp.y); topCtx.stroke();
    topCtx.setLineDash([]); topCtx.restore();

    if (anim.isAspirating) {
      topCtx.save();
      const g = topCtx.createLinearGradient(sp.x, sp.y, tipX, tipY);
      g.addColorStop(0, hexToRgba(srcColor, 0.75)); g.addColorStop(1, hexToRgba(srcColor, 0.1));
      topCtx.strokeStyle = g; topCtx.lineWidth = 3; topCtx.lineCap = "round";
      topCtx.beginPath(); topCtx.moveTo(sp.x, sp.y); topCtx.lineTo(tipX, tipY + 2); topCtx.stroke();
      topCtx.restore();
    }

    if (anim.isDispensing && anim.streamLength > 0) {
      topCtx.save();
      const g = topCtx.createLinearGradient(tipX, tipY, tp.x, tp.y);
      g.addColorStop(0, hexToRgba(srcColor, 0.8)); g.addColorStop(1, hexToRgba(srcColor, 0.25));
      topCtx.strokeStyle = g; topCtx.lineWidth = 4; topCtx.lineCap = "round";
      topCtx.beginPath(); topCtx.moveTo(tipX, tipY + 2); topCtx.lineTo(tp.x, tp.y - 10 + anim.streamLength); topCtx.stroke();
      topCtx.strokeStyle = hexToRgba(srcColor, 0.3); topCtx.lineWidth = 1.5;
      topCtx.beginPath(); topCtx.moveTo(tipX + 3, tipY + 2); topCtx.lineTo(tp.x + 3, tp.y - 10 + anim.streamLength * 0.78); topCtx.stroke();
      topCtx.restore();
    }

    drawFX(topCtx, topFX);
  }

  // ── 8-channel pipette head (always drawn) ────────────────────────
  drawPipetteTopDown(topCtx, tipX, tipY, anim?.hasLiquid ? state.wells[anim.source].color : null);
}

function drawIsoWell(ctx, x, y, w, h, liquidHeight, color, stroke) {
  const rx = w / 2, ry = 7;
  const bot = y + h;

  ctx.save();
  ctx.strokeStyle = stroke;
  ctx.lineWidth = 1.5;

  // Back fill
  ctx.fillStyle = "rgba(234,244,255,0.96)";
  ctx.beginPath();
  ctx.moveTo(x - rx, y); ctx.lineTo(x + rx, y);
  ctx.lineTo(x + rx, bot); ctx.lineTo(x - rx, bot);
  ctx.closePath();
  ctx.fill(); ctx.stroke();

  // Liquid column
  if (liquidHeight > 0) {
    const liqTop = bot - liquidHeight;
    ctx.fillStyle = hexToRgba(color, 0.75);
    ctx.fillRect(x - rx + 1.5, liqTop, (rx - 1.5) * 2, liquidHeight);
    // Liquid surface ellipse
    ctx.fillStyle = hexToRgba(color, 0.92);
    ctx.beginPath();
    ctx.ellipse(x, liqTop, rx - 1, ry - 1, 0, 0, Math.PI * 2);
    ctx.fill();
    // Specular on liquid surface
    ctx.save();
    ctx.globalAlpha = 0.38;
    ctx.fillStyle = "#fff";
    ctx.beginPath();
    ctx.ellipse(x - rx * 0.22, liqTop - 1, (rx - 1) * 0.38, (ry - 1) * 0.42, -0.2, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }

  // Rim ellipse
  ctx.fillStyle = "rgba(255,255,255,0.6)";
  ctx.beginPath();
  ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
  ctx.fill(); ctx.stroke();

  // Bottom ellipse
  ctx.beginPath();
  ctx.ellipse(x, bot, rx, ry, 0, 0, Math.PI * 2);
  ctx.stroke();

  ctx.restore();
}

function drawIsometric(state, anim = null) {
  const W = isometricCanvas.width, H = isometricCanvas.height;
  isoCtx.clearRect(0, 0, W, H);

  // Resolve tip position
  const REST_X = W / 2;
  const REST_Y = 52;
  const tipX = anim ? anim.tipX : REST_X;
  const tipY = anim ? anim.tipY : REST_Y;

  // ── Background ────────────────────────────────────────────────────
  const bg = isoCtx.createLinearGradient(0, 0, 0, H);
  bg.addColorStop(0, "#e4eef8"); bg.addColorStop(1, "#cdd9ee");
  isoCtx.fillStyle = bg; isoCtx.fillRect(0, 0, W, H);

  // ── Machine frame (pillars + X-rail + carriage + Z-arm) ──────────
  drawMachineIso(isoCtx, W, H, tipX, tipY);

  // ── Floor shadow under plate ──────────────────────────────────────
  isoCtx.fillStyle = "rgba(160,190,230,0.22)";
  isoCtx.beginPath();
  isoCtx.ellipse(W * 0.48, H - 30, W * 0.38, 10, 0, 0, Math.PI * 2);
  isoCtx.fill();

  // ── Animated volumes ──────────────────────────────────────────────
  const vols = state.wells.map(w => w.volume_ul);
  if (anim) {
    if (anim.srcVolNow !== undefined) vols[anim.source] = anim.srcVolNow;
    if (anim.dstVolNow !== undefined) vols[anim.target] = anim.dstVolNow;
  }

  // ── Wells ─────────────────────────────────────────────────────────
  state.wells.forEach((well, idx) => {
    const p = wellIsoPosition(idx, W, H);
    const level = clamp01(vols[idx] / 260);
    const liqH = 4 + level * 38;
    const stroke = idx === state.source ? "#0f7f72" : idx === state.target ? "#cf5a2e" : "#6880a4";
    drawIsoWell(isoCtx, p.x, p.y, 42, 50, liqH, well.color, stroke);

    isoCtx.fillStyle = "#243858"; isoCtx.font = "10px Space Grotesk, sans-serif";
    isoCtx.textAlign = "center"; isoCtx.fillText(well.id, p.x, p.y + 62);
  });
  isoCtx.textAlign = "left";

  // ── Animation streams ─────────────────────────────────────────────
  if (anim) {
    const srcColor = state.wells[anim.source].color;
    const sp = wellIsoPosition(anim.source, W, H);
    const tp = wellIsoPosition(anim.target, W, H);

    if (anim.isAspirating) {
      isoCtx.save();
      const g = isoCtx.createLinearGradient(sp.x, sp.y, tipX, tipY);
      g.addColorStop(0, hexToRgba(srcColor, 0.78)); g.addColorStop(1, hexToRgba(srcColor, 0.05));
      isoCtx.strokeStyle = g; isoCtx.lineWidth = 3; isoCtx.lineCap = "round";
      isoCtx.beginPath(); isoCtx.moveTo(sp.x, sp.y); isoCtx.lineTo(tipX, tipY + 4); isoCtx.stroke();
      isoCtx.restore();
    }

    if (anim.isDispensing && anim.streamLength > 0) {
      isoCtx.save();
      const g = isoCtx.createLinearGradient(tipX, tipY, tipX + (tp.x - tipX) * 0.18, tipY + anim.streamLength);
      g.addColorStop(0, hexToRgba(srcColor, 0.88)); g.addColorStop(1, hexToRgba(srcColor, 0.2));
      isoCtx.strokeStyle = g; isoCtx.lineWidth = 4; isoCtx.lineCap = "round";
      isoCtx.beginPath(); isoCtx.moveTo(tipX, tipY + 2); isoCtx.lineTo(tipX + (tp.x - tipX) * 0.18, tipY + anim.streamLength); isoCtx.stroke();
      isoCtx.strokeStyle = hexToRgba(srcColor, 0.32); isoCtx.lineWidth = 1.5;
      isoCtx.beginPath(); isoCtx.moveTo(tipX + 3, tipY + 2); isoCtx.lineTo(tipX + 3 + (tp.x - tipX) * 0.18, tipY + anim.streamLength * 0.82); isoCtx.stroke();
      isoCtx.restore();
    }

    drawFX(isoCtx, isoFX);
  }

  // ── 8-channel pipette head (always drawn) ─────────────────────────
  drawPipetteIso(isoCtx, tipX, tipY, anim?.hasLiquid ? state.wells[anim.source].color : null);
}

function drawExperimentViews(state, anim = null) {
  drawTopDown(state, anim);
  drawIsometric(state, anim);
}

function parseState() {
  return JSON.parse(sim.state_json());
}

function optionText(well) {
  return `${well.id} | ${well.sample} | ${well.volume_ul.toFixed(1)} uL`;
}

function renderSelects(state) {
  sourceEl.innerHTML = "";
  targetEl.innerHTML = "";

  state.wells.forEach((well, idx) => {
    const srcOpt = document.createElement("option");
    srcOpt.value = String(idx);
    srcOpt.textContent = optionText(well);
    sourceEl.appendChild(srcOpt);

    const dstOpt = document.createElement("option");
    dstOpt.value = String(idx);
    dstOpt.textContent = optionText(well);
    targetEl.appendChild(dstOpt);
  });

  sourceEl.value = state.source != null ? String(state.source) : "0";
  targetEl.value = state.target != null ? String(state.target) : "1";
}

function renderPlate(state) {
  plateEl.innerHTML = "";

  state.wells.forEach((well, idx) => {
    const card = document.createElement("article");
    card.className = "well-card";

    if (state.source === idx) card.classList.add("selected-source");
    if (state.target === idx) card.classList.add("selected-target");

    card.innerHTML = `
      <header>
        <strong>${well.id}</strong>
        <span class="dot" style="background:${well.color}"></span>
      </header>
      <div class="meta">${well.sample}</div>
      <div class="meta">Volume: ${well.volume_ul.toFixed(1)} uL</div>
      <div class="meta">Conc: ${well.concentration_mg_ml.toFixed(2)} mg/mL</div>
    `;

    card.addEventListener("click", () => {
      if (state.source == null || (state.source != null && state.target != null)) {
        sim.set_source(idx);
      } else {
        sim.set_target(idx);
      }
      syncUI();
    });

    plateEl.appendChild(card);
  });
}

function renderStatus(state) {
  statusEl.textContent = state.status;
}

function formatRunTime(value) {
  if (!value) return "";
  return new Date(value).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function getReplayTransfers(run) {
  return (run.events || [])
    .map(event => event.payload)
    .filter(payload => payload?.type === "transfer");
}

function deckFromRun(run) {
  const plateConfig = (run.events || [])
    .map(event => event.payload)
    .find(payload => payload?.type === "plate_config" && Array.isArray(payload.wells));
  if (plateConfig) {
    return plateConfig.wells.map(well => ({
      id: well.id,
      sample: well.sample,
      color: well.color,
      volume_ul: Number(well.volume_ul),
      concentration_mg_ml: Number(well.concentration_mg_ml ?? 0),
    }));
  }

  const deck = run.result?.deck;
  if (Array.isArray(deck)) {
    return deck.map(well => ({
      id: well.well_id,
      sample: well.sample,
      color: well.color_hex,
      volume_ul: Number(well.volume_ul),
      concentration_mg_ml: Number(well.concentration_mg_ml ?? 0),
    }));
  }

  return null;
}

function predictionsFromRun(run) {
  const predictionEvent = (run.events || [])
    .map(event => event.payload)
    .find(payload => payload?.type === "predictions" && Array.isArray(payload.outcomes));
  return predictionEvent?.outcomes || run.result?.predictions?.well_outcomes || [];
}

function applyTransferToDeck(deck, transfer) {
  const nextDeck = deck.map(well => ({ ...well }));
  const sourceIndex = Number(transfer.source);
  const targetIndex = Number(transfer.target);
  const transferVolume = Number(transfer.volume_ul);
  const source = nextDeck[sourceIndex];
  const target = nextDeck[targetIndex];

  if (!source || !target || !Number.isFinite(sourceIndex) || !Number.isFinite(targetIndex) || !Number.isFinite(transferVolume)) {
    return nextDeck;
  }

  const movedVolume = Math.min(transferVolume, Number(source.volume_ul) || 0);
  const sourceVolumeBefore = Number(source.volume_ul) || 0;
  const targetVolumeBefore = Number(target.volume_ul) || 0;
  const sourceConc = Number(source.concentration_mg_ml ?? 0);
  const targetConc = Number(target.concentration_mg_ml ?? 0);

  const sourceVolumeAfter = Math.max(0, sourceVolumeBefore - movedVolume);
  const targetVolumeAfter = targetVolumeBefore + movedVolume;
  const targetConcAfter = targetVolumeAfter > 0
    ? ((targetVolumeBefore * targetConc) + (movedVolume * sourceConc)) / targetVolumeAfter
    : 0;

  source.volume_ul = sourceVolumeAfter;
  source.concentration_mg_ml = sourceVolumeAfter > 0 ? sourceConc : 0;
  target.volume_ul = targetVolumeAfter;
  target.concentration_mg_ml = targetConcAfter;

  return nextDeck;
}

async function replaySelectedRun() {
  if (!selectedRunId || animating) return;
  let finalStatus = "";
  try {
    const resp = await fetch(`${API_BASE}/runs/${selectedRunId}`);
    if (!resp.ok) throw new Error(`Run HTTP ${resp.status}`);
    const run = await resp.json();
    const transfers = getReplayTransfers(run);
    if (!transfers.length) throw new Error("Selected run has no recorded transfer events.");

    let deck = deckFromRun(run);
    if (deck) {
      sim.load_wells_json(JSON.stringify(deck));
    } else {
      sim.reset();
      deck = parseState().wells.map(well => ({
        id: well.id,
        sample: well.sample,
        color: well.color,
        volume_ul: Number(well.volume_ul),
        concentration_mg_ml: Number(well.concentration_mg_ml ?? 0),
      }));
    }

    _activePredictions = {};
    predictionsFromRun(run).forEach(outcome => {
      _activePredictions[outcome.well_id] = outcome;
    });

    volumeEl.value = "20";
    speedEl.value = "1";
    lastAnimation = null;
    animating = true;
    syncUI();
    statusEl.textContent = `Replaying ${run.kind} run ${run.id}...`;

    for (const transfer of transfers) {
      const src = Number(transfer.source);
      const dst = Number(transfer.target);
      const vol = Number(transfer.volume_ul);
      if (!Number.isFinite(src) || !Number.isFinite(dst) || !Number.isFinite(vol)) continue;
      sim.set_source(src);
      sim.set_target(dst);
      sim.set_transfer_ul(vol);
      syncUI();
      statusEl.textContent = transfer.step_reason ? `Replay step: ${transfer.step_reason}` : "Replaying transfer...";
      await new Promise(resolve => setTimeout(resolve, 120));
      deck = applyTransferToDeck(deck, transfer);
      sim.load_wells_json(JSON.stringify(deck));
      syncUI();
    }

    finalStatus = `Replay complete: ${run.id}`;
  } catch (err) {
    finalStatus = `Replay failed: ${err.message}`;
  } finally {
    animating = false;
    syncUI();
    if (finalStatus) statusEl.textContent = finalStatus;
  }
}

function syncUI() {
  const state = parseState();
  renderSelects(state);
  renderPlate(state);
  renderPredictionOverlays();
  renderStatus(state);
  drawExperimentViews(state, lastAnimation);
  volumeValueEl.textContent = `${Number(volumeEl.value).toFixed(0)} uL`;
  transferBtn.disabled = animating;
  resetBtn.disabled = animating;
}

// ====================================================================
// ANIMATION TIMELINE  (7-phase pipette cycle)
// ====================================================================

// Each phase: [startT, endT] within the overall 0-1 range
const PHASES = {
  DESCEND_SRC: [0.00, 0.12],   // Lower tip to source well
  ASPIRATE:    [0.12, 0.32],   // Suck liquid up — source level drops
  LIFT_SRC:    [0.32, 0.44],   // Lift tip away from source
  TRAVEL:      [0.44, 0.62],   // Arc across plate to target
  DESCEND_DST: [0.62, 0.72],   // Lower tip to target well
  DISPENSE:    [0.72, 0.90],   // Eject liquid — target level rises + FX
  LIFT_DST:    [0.90, 1.00],   // Return to rest
};

function phaseT(t, phase) {
  const [s, e] = Array.isArray(phase) ? phase : PHASES[phase];
  return clamp01((t - s) / (e - s));
}

function easeInOut(t) {
  return t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
}

function animateTransfer(sourceIndex, targetIndex, speed = 1) {
  const stateBefore = parseState();
  const srcWell = stateBefore.wells[sourceIndex];
  const transferVol = stateBefore.transfer_ul;
  const srcVolBefore = srcWell.volume_ul;
  const dstVolBefore = stateBefore.wells[targetIndex].volume_ul;
  const srcVolAfter = Math.max(0, srcVolBefore - transferVol);
  const dstVolAfter = dstVolBefore + Math.min(transferVol, srcVolBefore);

  const DURATION = 2400 / speed;
  clearFX();

  // Throttle spawn counters (separate for each canvas × each event type)
  let lastAspTop = -1, lastAspIso = -1;
  let lastDspTop = -1, lastDspIso = -1;

  return new Promise((resolve) => {
    const start = performance.now();

    function frame(now) {
      const rawT = clamp01((now - start) / DURATION);

      const topW = topdownCanvas.width,  topH = topdownCanvas.height;
      const isoW = isometricCanvas.width, isoH = isometricCanvas.height;

      const srcTop = wellTopPosition(sourceIndex, topW - 90, topH - 20);
      srcTop.y += 20; // same offset as drawTopDown
      const dstTop = wellTopPosition(targetIndex, topW - 90, topH - 20);
      dstTop.y += 20;
      const srcIso = wellIsoPosition(sourceIndex, isoW, isoH);
      const dstIso = wellIsoPosition(targetIndex, isoW, isoH);

      // Rest: parked at centre of X-rail (must match drawTopDown / drawIsometric rest positions)
      const restTopX = (topW - 90) / 2, restTopY = 46;
      const restIsoX = isoW * 0.5, restIsoY = 52;

      // Declare mutable state for this frame
      let tipTopX = restTopX, tipTopY = restTopY;
      let tipIsoX = restIsoX, tipIsoY = restIsoY;
      let hasLiquid = false;
      let isAspirating = false;
      let isDispensing = false;
      let streamLength = 0;
      let srcVolNow = srcVolBefore;
      let dstVolNow = dstVolBefore;
      const t = rawT;

      // ── Phase logic ──────────────────────────────────────────────
      if (t <= PHASES.DESCEND_SRC[1]) {
        const e = easeInOut(phaseT(t, PHASES.DESCEND_SRC));
        tipTopX = restTopX + (srcTop.x - restTopX) * e;
        tipTopY = restTopY + (srcTop.y - restTopY) * e;
        tipIsoX = restIsoX + (srcIso.x - restIsoX) * e;
        tipIsoY = restIsoY + (srcIso.y - restIsoY) * e;

      } else if (t <= PHASES.ASPIRATE[1]) {
        const e = easeInOut(phaseT(t, PHASES.ASPIRATE));
        tipTopX = srcTop.x; tipTopY = srcTop.y;
        tipIsoX = srcIso.x; tipIsoY = srcIso.y - 5;
        isAspirating = true;
        srcVolNow = srcVolBefore - (srcVolBefore - srcVolAfter) * e;

        // Spawn aspiration particles periodically
        const stepTop = Math.floor(e * 10);
        if (stepTop > lastAspTop) {
          lastAspTop = stepTop;
          for (let i = 0; i < 3; i++)
            _spawnAspirateParticle(topFX, srcTop.x, srcTop.y, srcTop.x, srcTop.y - 34, srcWell.color);
        }
        const stepIso = Math.floor(e * 10);
        if (stepIso > lastAspIso) {
          lastAspIso = stepIso;
          for (let i = 0; i < 2; i++)
            _spawnAspirateParticle(isoFX, srcIso.x, srcIso.y, srcIso.x, srcIso.y - 40, srcWell.color);
        }

      } else if (t <= PHASES.LIFT_SRC[1]) {
        const e = easeInOut(phaseT(t, PHASES.LIFT_SRC));
        tipTopX = srcTop.x + (restTopX - srcTop.x) * e * 0.4;
        tipTopY = srcTop.y + (restTopY - srcTop.y) * e * 0.55;
        tipIsoX = srcIso.x + (restIsoX - srcIso.x) * e * 0.4;
        tipIsoY = srcIso.y - 5 + (restIsoY - srcIso.y + 5) * e * 0.55;
        hasLiquid = true;
        srcVolNow = srcVolAfter;

      } else if (t <= PHASES.TRAVEL[1]) {
        const e = easeInOut(phaseT(t, PHASES.TRAVEL));
        const arc = -46;
        tipTopX = srcTop.x + (dstTop.x - srcTop.x) * e;
        tipTopY = srcTop.y + (dstTop.y - srcTop.y) * e + arc * Math.sin(e * Math.PI);
        tipIsoX = srcIso.x + (dstIso.x - srcIso.x) * e;
        tipIsoY = srcIso.y + (dstIso.y - srcIso.y) * e + arc * Math.sin(e * Math.PI);
        hasLiquid = true;
        srcVolNow = srcVolAfter;

      } else if (t <= PHASES.DESCEND_DST[1]) {
        const e = easeInOut(phaseT(t, PHASES.DESCEND_DST));
        tipTopX = dstTop.x; tipTopY = dstTop.y - 18 + 18 * e;
        tipIsoX = dstIso.x; tipIsoY = dstIso.y - 20 + 20 * e;
        hasLiquid = true;
        srcVolNow = srcVolAfter;

      } else if (t <= PHASES.DISPENSE[1]) {
        const e = easeInOut(phaseT(t, PHASES.DISPENSE));
        tipTopX = dstTop.x; tipTopY = dstTop.y - 8;
        tipIsoX = dstIso.x; tipIsoY = dstIso.y - 10;
        isDispensing = true;
        streamLength = 8 + e * 26;
        dstVolNow = dstVolBefore + (dstVolAfter - dstVolBefore) * e;
        srcVolNow = srcVolAfter;

        // Spawn dispense droplets periodically (rate = ~12 bursts across phase)
        const stepTopD = Math.floor(e * 12);
        if (stepTopD > lastDspTop) {
          lastDspTop = stepTopD;
          for (let i = 0; i < 3; i++)
            _spawnDroplet(topFX, tipTopX, tipTopY + 4, dstTop.x, dstTop.y, srcWell.color);
        }
        const stepIsoD = Math.floor(e * 12);
        if (stepIsoD > lastDspIso) {
          lastDspIso = stepIsoD;
          for (let i = 0; i < 2; i++)
            _spawnDroplet(isoFX, tipIsoX, tipIsoY + 4, dstIso.x, dstIso.y, srcWell.color);
        }

      } else {
        // LIFT_DST
        const e = easeInOut(phaseT(t, PHASES.LIFT_DST));
        tipTopX = dstTop.x + (restTopX - dstTop.x) * e;
        tipTopY = dstTop.y - 8 + (restTopY - dstTop.y + 8) * e;
        tipIsoX = dstIso.x + (restIsoX - dstIso.x) * e;
        tipIsoY = dstIso.y - 10 + (restIsoY - dstIso.y + 10) * e;
        srcVolNow = srcVolAfter;
        dstVolNow = dstVolAfter;
      }

      // ── Tick physics for both FX pools ───────────────────────────
      tickFX(topFX, dstTop.x, dstTop.y);
      tickFX(isoFX, dstIso.x, dstIso.y);

      // ── Render ───────────────────────────────────────────────────
      drawTopDown(stateBefore, {
        source: sourceIndex, target: targetIndex,
        tipX: tipTopX, tipY: tipTopY,
        hasLiquid, isAspirating, isDispensing, streamLength,
        srcVolNow, dstVolNow,
      });
      drawIsometric(stateBefore, {
        source: sourceIndex, target: targetIndex,
        tipX: tipIsoX, tipY: tipIsoY,
        hasLiquid, isAspirating, isDispensing, streamLength,
        srcVolNow, dstVolNow,
      });

      if (rawT < 1) {
        requestAnimationFrame(frame);
      } else {
        clearFX();
        lastAnimation = null;
        resolve();
      }
    }

    requestAnimationFrame(frame);
  });
}

async function main() {
  await init();
  sim = new Simulator();
  runsVm = createRunsPanelApp();
  runsVm.mount(runsAppMountEl);

  let leftClusterCollapsed = false;
  try {
    leftClusterCollapsed = window.localStorage.getItem("left-cluster-collapsed") === "1";
  } catch {}

  if (toggleLeftClusterBtn) {
    setLeftClusterCollapsed(leftClusterCollapsed);
    toggleLeftClusterBtn.addEventListener("click", () => {
      const next = !leftClusterEl?.classList.contains("collapsed");
      setLeftClusterCollapsed(next);
    });
  }

  sourceEl.addEventListener("change", (e) => {
    sim.set_source(Number(e.target.value));
    syncUI();
  });

  targetEl.addEventListener("change", (e) => {
    sim.set_target(Number(e.target.value));
    syncUI();
  });

  volumeEl.addEventListener("input", (e) => {
    sim.set_transfer_ul(Number(e.target.value));
    volumeValueEl.textContent = `${Number(e.target.value).toFixed(0)} uL`;
    syncUI();
  });

  transferBtn.addEventListener("click", async () => {
    if (animating) return;

    try {
      const state = parseState();
      const source = state.source;
      const target = state.target;

      if (source == null || target == null) {
        statusEl.textContent = "Select source and target wells before transfer.";
        return;
      }

      animating = true;
      syncUI();

      await animateTransfer(source, target, Number(speedEl.value));
      sim.transfer();
    } catch (err) {
      statusEl.textContent = String(err);
    } finally {
      animating = false;
    }
    syncUI();
  });

  resetBtn.addEventListener("click", () => {
    if (animating) return;
    sim.reset();
    volumeEl.value = "20";
    speedEl.value = "1";
    lastAnimation = null;
    syncUI();
  });

  if (agentBtn) {
    agentBtn.addEventListener("click", async () => {
      if (agentBtn.disabled) return;
      agentBtn.disabled = true;
      agentBtn.textContent = "Agent running…";
      statusEl.textContent = "Agent started — watch the robot!";
      try {
        const resp = await fetch(`${API_BASE}/run-agent`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ model: "gpt-4o-mini", max_cycles: 3 }),
        });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        statusEl.textContent = `Agent run queued: ${data.run_id}`;
        scheduleRunsRefresh(0);
      } catch (err) {
        statusEl.textContent = `Could not reach backend: ${err.message}`;
        agentBtn.disabled = false;
        agentBtn.textContent = "🤖 Run Agent";
      }
    });
  }

  if (protocolBtn) {
    protocolBtn.addEventListener("click", async () => {
      if (protocolBtn.disabled) return;
      const goal = prompt(
        "Describe the protocol goal:",
        "Prepare a 5-point serial dilution from A1 into A2–A6, then combine enzyme from B1 with each dilution well."
      );
      if (!goal) return;
      protocolBtn.disabled = true;
      protocolBtn.textContent = "Agents thinking…";
      statusEl.textContent = "Protocol agent generating steps, prediction agent analysing outcomes…";
      try {
        const resp = await fetch(`${API_BASE}/run-protocol`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ goal, model: "gpt-4o-mini" }),
        });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        statusEl.textContent = `Protocol run queued: ${data.run_id}`;
        scheduleRunsRefresh(0);
      } catch (err) {
        statusEl.textContent = `Could not reach backend: ${err.message}`;
        protocolBtn.disabled = false;
        protocolBtn.textContent = "🧬 Run Protocol Agent";
      }
    });
  }

  if (researchProtocolBtn) {
    researchProtocolBtn.addEventListener("click", async () => {
      if (researchProtocolBtn.disabled) return;
      const goal = prompt(
        "What real protocol should the twin research and animate?",
        "Generate a Bradford protein assay protocol and animate standard/sample preparation in the 12-well deck."
      );
      if (!goal) return;
      researchProtocolBtn.disabled = true;
      researchProtocolBtn.textContent = "Researching…";
      statusEl.textContent = "Searching protocol sources and building a real deck...";
      try {
        const resp = await fetch(`${API_BASE}/run-researched-protocol`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ goal, model: "gpt-4o-mini" }),
        });
        if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
        const data = await resp.json();
        statusEl.textContent = `Research protocol run queued: ${data.run_id}`;
        scheduleRunsRefresh(0);
      } catch (err) {
        statusEl.textContent = `Could not reach backend: ${err.message}`;
        researchProtocolBtn.disabled = false;
        researchProtocolBtn.textContent = "Research Real Protocol";
      }
    });
  }

  syncUI();
  refreshRuns();
}

main().catch((err) => {
  statusEl.textContent = `Failed to initialize WASM: ${String(err)}`;
});
