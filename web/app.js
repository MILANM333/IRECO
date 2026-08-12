/**
 * app.js (v6 - Kanpur Stabling Yard Parking & Radio Terminal Auto-Scroll)
 * =========================================================================
 * - Automatically stows finished trains into Kanpur Central Stabling Yard.
 * - Ensures Radio Terminal auto-scrolls to newest midnight logs.
 */

const API_BASE = "/api";

let currentState = null;
let selectedTrainId = null;
let pollTimer = null;
let geoMap = null;
let stationMarkers = {};
let trainMarkers = {};
let renderedCommsCount = 0;

const STATION_COORDS = {
  "NDLS": [28.62, 77.2202],
  "GZB":  [28.6652, 77.380],
  "ALJN": [27.891, 78.0776],
  "TDL":  [27.2083, 78.222],
  "ETW":  [26.7801, 79.0253],
  "CNB":  [26.57, 80.3512]
};

const STATIONS = ["NDLS", "GZB", "ALJN", "TDL", "ETW", "CNB"];
const STATION_DIST = { "NDLS": 0.0, "GZB": 25.6, "ALJN": 155.6, "TDL": 210.6, "ETW": 300.6, "CNB": 0.0 };
const TOTAL_DIST = 440.0;

const chartCanvas = document.getElementById("chart-canvas");
const chartCtx = chartCanvas ? chartCanvas.getContext("2d") : null;

function getTrainColor(trainType, priority) {
  if (priority >= 12 || trainType === "VandeBharat") return "#ec4899"; // Pink
  if (priority >= 10 || trainType === "Rajdhani" || trainType === "Tejas") return "#f59e0b"; // Gold
  if (priority >= 8 || trainType === "Shatabdi" || trainType === "Duronto") return "#06b6d4"; // Cyan
  if (priority >= 5 || trainType === "Superfast" || trainType === "MailExpress") return "#3b82f6"; // Blue
  return "#f97316"; // Orange
}

document.addEventListener("DOMContentLoaded", () => {
  setupEventListeners();
  initLeafletMap();
  fetchState();
  startPolling();
});

function setupEventListeners() {
  const btnPlay = document.getElementById("btn-play");
  const btnPause = document.getElementById("btn-pause");
  const btnReset = document.getElementById("btn-reset");

  if (btnPlay) btnPlay.addEventListener("click", () => sendControl("play"));
  if (btnPause) btnPause.addEventListener("click", () => sendControl("pause"));
  if (btnReset) btnReset.addEventListener("click", () => {
    renderedCommsCount = 0;
    const term = document.getElementById("comms-terminal");
    if (term) term.innerHTML = `<div class="comms-msg sys-msg"><span class="time">[05:50]</span> <strong class="tag tag-sys">[SYS]</strong> <span class="txt">Terminal reset. Listening...</span></div>`;
    sendControl("reset");
  });

  const divSelect = document.getElementById("div-select");
  if (divSelect) {
    divSelect.addEventListener("change", () => {
      fetchState();
    });
  }

  const slider = document.getElementById("speed-slider");
  if (slider) {
    slider.addEventListener("input", (e) => {
      const val = e.target.value;
      document.getElementById("speed-val").innerText = `${val}x`;
      sendControl("set_speed", { speed: parseFloat(val) });
    });
  }
}


function initLeafletMap() {
  if (geoMap) return;

  geoMap = L.map("geo-map").setView([27.55, 78.8], 8);

  L.tileLayer("https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png", {
    attribution: '&copy; OpenStreetMap contributors &copy; CARTO',
    maxZoom: 18,
    subdomains: 'abcd'
  }).addTo(geoMap);


  STATIONS.forEach((stn) => {
    const coords = STATION_COORDS[stn];
    const marker = L.circleMarker(coords, {
      radius: 8,
      fillColor: "#06b6d4",
      color: "#ffffff",
      weight: 2,
      opacity: 1,
      fillOpacity: 0.9
    }).addTo(geoMap);

    marker.bindTooltip(`<b>${stn}</b> (${STATION_DIST[stn]} km)`, { permanent: true, direction: "top", className: "stn-tooltip" });
    stationMarkers[stn] = marker;
  });

  fetchTracks();
}

async function fetchTracks() {
  try {
    const res = await fetch(`${API_BASE}/corridor_tracks`);
    if (res.ok) {
      const data = await res.json();
      if (data.backbone) {
        L.polyline(data.backbone, { color: '#06b6d4', weight: 4, opacity: 0.8 }).addTo(geoMap);
      }
      if (data.track_polylines) {
        data.track_polylines.forEach(pts => {
          L.polyline(pts, { color: '#3b82f6', weight: 2, opacity: 0.4 }).addTo(geoMap);
        });
      }
    }
  } catch (err) {
    console.warn("Could not fetch track polylines:", err);
  }
}

function startPolling() {
  if (pollTimer) clearInterval(pollTimer);
  pollTimer = setInterval(fetchState, 300);
}

async function fetchState() {
  try {
    const res = await fetch(`${API_BASE}/state`);
    if (res.ok) {
      currentState = await res.json();
      updateUI();
    }
  } catch (err) {
    console.warn("Failed to fetch state:", err);
  }
}

async function sendControl(action, extra = {}) {
  try {
    const res = await fetch(`${API_BASE}/control`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, ...extra }),
    });
    if (res.ok) {
      const data = await res.json();
      currentState = data.state;
      updateUI();
    }
  } catch (err) {
    console.error("Control error:", err);
  }
}

function jumpTime(timeMin) {
  sendControl("jump", { time_min: timeMin });
}

async function injectDisruption(eventType, params = {}) {
  try {
    const res = await fetch(`${API_BASE}/disrupt`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ event_type: eventType, params }),
    });
    if (res.ok) {
      fetchState();
    }
  } catch (err) {
    console.error("Disruption error:", err);
  }
}

function toggleFog() { injectDisruption("fog", { duration: 360 }); }
function toggleRefusal() { injectDisruption("line_clear_refusal", { duration: 60 }); }

function updateUI() {
  if (!currentState) return;

  try {
    const clockEl = document.getElementById("sim-clock");
    if (clockEl) clockEl.innerText = `${currentState.clock_format}:00`;

    const playBtn = document.getElementById("btn-play");
    const pauseBtn = document.getElementById("btn-pause");
    if (playBtn) playBtn.disabled = currentState.is_running;
    if (pauseBtn) pauseBtn.disabled = !currentState.is_running;
  } catch (e) { console.error("Clock update error:", e); }

  try {
    const badge = document.getElementById("active-disruption-badge");
    const dis = currentState.active_disruptions;
    let activeCount = Object.keys(dis.signal_failures || {}).length + Object.keys(dis.ohe_trips || {}).length + (dis.fog_remaining_min > 0 ? 1 : 0) + (dis.line_clear_refusal_min > 0 ? 1 : 0) + Object.keys(dis.block_bursts || {}).length;
    
    if (badge) {
      if (activeCount > 0) {
        badge.innerHTML = ` ${activeCount} Incident(s) Active`;
        badge.style.background = "rgba(25, 158, 11, 0.15)";
        badge.style.borderColor = "rgba(25, 158, 11, 0.3)";
        badge.style.color = "#f59e0b";
      } else {
        badge.innerHTML = ` Normal Rulebook Operations`;
        badge.style.background = "rgba(16, 185, 129, 0.15)";
        badge.style.borderColor = "rgba(16, 185, 129, 0.3)";
        badge.style.color = "#10b981";
      }
    }
  } catch (e) { console.error("Badge update error:", e); }

  try {
    const m = currentState.metrics || {};
    if (document.getElementById("m-pass-delay")) document.getElementById("m-pass-delay").innerText = (m.total_passenger_delay_min || 0).toFixed(1);
    if (document.getElementById("m-fg-detention")) document.getElementById("m-fg-detention").innerText = (m.total_freight_detention_min || 0).toFixed(1);
    if (document.getElementById("m-overtakes")) document.getElementById("m-overtakes").innerText = m.overtakes_executed || 0;
    if (document.getElementById("m-finished")) document.getElementById("m-finished").innerText = `${m.finished_trains || 0} / ${currentState.trains.length}`;
  } catch (e) { console.error("Metrics update error:", e); }

  try { renderMapTrainMarkers(); } catch (e) {}
  try { renderChartCanvas(); } catch (e) {}
  try { renderCommsTerminal(); } catch (e) {}
  renderMareyChart();
  renderAiRecommendations();
  renderActiveOfficers();
  renderCascadeSync();

  if (selectedTrainId) {
    try { updateInspector(selectedTrainId); } catch (e) {}
  }
}

function renderActiveOfficers() {
  if (!currentState || !currentState.active_officers) return;
  const listEl = document.getElementById("officers-roster-list");
  if (!listEl) return;

  listEl.innerHTML = currentState.active_officers.map(off => `
    <span class="officer-pill" style="background: rgba(16, 185, 129, 0.15); border: 1px solid rgba(16, 185, 129, 0.); color: #34d399; font-size: 0.78rem; padding: 3px 10px; border-radius: 20px; font-weight: 600;" title="${off.role}">
       ${off.id} (${off.division})
    </span>
  `).join("");
}

function renderCascadeSync() {
  if (!currentState || !currentState.cascade_propagation) return;
  const cas = currentState.cascade_propagation;
  
  const hsText = document.getElementById("cascade-handshake-text");
  const foisText = document.getElementById("cascade-fois-text");
  const icmsText = document.getElementById("cascade-icms-text");
  const cmsText = document.getElementById("cascade-cms-text");

  if (cas.cross_divisional_handshakes && cas.cross_divisional_handshakes.length > 0 && hsText) {
    hsText.innerText = cas.cross_divisional_handshakes[0].handshake_message;
  }
  if (cas.external_system_syncs) {
    const syncs = cas.external_system_syncs;
    if (syncs.fois_freight_system && foisText) foisText.innerText = syncs.fois_freight_system.impact_summary;
    if (syncs.icms_coaching_system && icmsText) icmsText.innerText = syncs.icms_coaching_system.impact_summary;
    if (syncs.cms_crew_system && cmsText) cmsText.innerText = syncs.cms_crew_system.impact_summary;
  }
}


let decisionTimerInterval = null;
let decisionSecondsRemaining = 5;
let hasPoppedUpForCurrentRec = false;

function renderAiRecommendations() {
  if (!currentState || !currentState.ai_recommendations || currentState.ai_recommendations.length === 0) return;
  const rec = currentState.ai_recommendations[0];

  const titleEl = document.getElementById("rec-action-title");
  const ratEl = document.getElementById("rec-rationale");
  const savEl = document.getElementById("rec-savings");
  const typeEl = document.getElementById("rec-type");
  const ruleEl = document.getElementById("rec-rule-tag");

  if (titleEl) titleEl.innerText = `RECOMMENDATION: ${rec.recommended_action} (Train #${rec.target_train_id} ${rec.target_train_name ? rec.target_train_name.slice(0, 20) : ''})`;
  if (ratEl) ratEl.innerText = rec.rationale;
  if (savEl) savEl.innerText = ` Net Savings: ${rec.delay_savings_min.toFixed(0)} min delay`;
  if (typeEl) typeEl.innerText = rec.conflict_type || "OVERTAKE PRECEDENCE";
  if (ruleEl) ruleEl.innerText = ` ${rec.gsr_rule || 'Standard G&SR Rule 4.08 & Precedence Matrix'}`;

  // Start Countdown Timer
  if (!decisionTimerInterval) {
    decisionSecondsRemaining = rec.decision_deadline_sec || 45;
    hasPoppedUpForCurrentRec = false;
    startDecisionTimer(rec);
  }
}

function startDecisionTimer(rec) {
  if (decisionTimerInterval) clearInterval(decisionTimerInterval);
  decisionTimerInterval = setInterval(() => {
    decisionSecondsRemaining--;
    
    const clockEl = document.getElementById("countdown-clock");
    const popupClock = document.getElementById("popup-timer-ring");
    
    if (clockEl) clockEl.innerText = `${decisionSecondsRemaining}s`;
    if (popupClock) popupClock.innerText = ` ${decisionSecondsRemaining}s REMAINING`;

    if (decisionSecondsRemaining <= 25 && !hasPoppedUpForCurrentRec) {
      hasPoppedUpForCurrentRec = true;
      // openUrgentModal(rec); // User explicitly requested to remove the initial/automatic popup
    }

    if (decisionSecondsRemaining <= 0) {
      clearInterval(decisionTimerInterval);
      decisionTimerInterval = null;
      autoExecuteDefaultAction(rec);
    }
  }, 1000);
}

function openUrgentModal(rec) {
  const modal = document.getElementById("urgent-decision-modal");
  const popTitle = document.getElementById("popup-action-title");
  const popRat = document.getElementById("popup-rationale");

  if (modal) modal.style.display = "flex";
  if (popTitle) popTitle.innerText = `RECOMMENDATION: ${rec.recommended_action} (Train #${rec.target_train_id})`;
  if (popRat) popRat.innerText = rec.rationale;
}

function closeUrgentModal() {
  const modal = document.getElementById("urgent-decision-modal");
  if (modal) modal.style.display = "none";
}

function approveUrgentPopUp() {
  closeUrgentModal();
  approveRecommendation();
}

function autoExecuteDefaultAction(rec) {
  closeUrgentModal();
  if (rec && rec.target_train_id) {
    appendOfficerBroadcast(`[TIMER EXPIRED - AUTO-DISPATCHED DEFAULT SAFE ACTION]: Executed ${rec.recommended_action} for Train #${rec.target_train_id}.`);
    approveRecommendation();
  }
}


function toggleLogsDrawer() {
  const drawer = document.getElementById("logs-drawer");
  if (!drawer) return;
  if (drawer.style.display === "flex") {
    drawer.style.display = "none";
  } else {
    drawer.style.display = "flex";
    renderDrawerComms();
  }
}

function renderDrawerComms() {
  if (!currentState || !currentState.comms_log) return;
  const listEl = document.getElementById("drawer-comms-list");
  if (!listEl) return;

  const logs = currentState.comms_log;
  listEl.innerHTML = logs.map(entry => `
    <div style="background: rgba(30, 41, 59, 0.6); padding: 8px 10px; border-radius: 4px; border-left: 3px solid ${entry.sender.includes('SCOR') ? '#818cf8' : '#38bdf8'};">
      <span style="color: #94a3b8; font-size: 0.75rem;">[${entry.time}]</span>
      <strong style="color: #e2e8f0; display: block; margin: 2px 0;">${entry.sender} -> ${entry.recipient}</strong>
      <span style="color: #cbd5e1;">${entry.message}</span>
    </div>
  `).join("");

  listEl.scrollTop = listEl.scrollHeight;
}

function appendOfficerBroadcast(msg) {
  const feed = document.getElementById("officer-broadcast-feed");
  if (!feed) return;
  const timeStr = currentState ? currentState.clock_format : "05:50 AM";
  const div = document.createElement("div");
  div.style.cssText = "font-size: 0.8rem; color: #cbd5e1; background: rgba(30, 41, 59, 0.8); padding: 8px 10px; border-radius: 4px; border-left: 3px solid #34d399;";
  div.innerHTML = `
    <strong style="color: #34d399; display: block;">[BROADCAST -> ALL OFFICERS]</strong>
    <span>[${timeStr}] ${msg}</span>
  `;
  feed.insertBefore(div, feed.firstChild);
}

function approveRecommendation() {
  if (!currentState || !currentState.ai_recommendations || currentState.ai_recommendations.length === 0) return;
  const rec = currentState.ai_recommendations[0];
  
  fetch("/api/evaluate_override", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      train_id: rec.target_train_id,
      proposed_action: rec.recommended_action,
      location: rec.recommended_location,
      reason: rec.rationale,
      is_insisted: false
    })
  })
  .then(res => res.json())
  .then(data => {
    const msg = `SCOR Officer APPROVED dispatch: ${rec.recommended_action} for Train #${rec.target_train_id}. Broadcast to SCOR-DLI, SCOR-PRYJ, SCOR-AGRA, TPC, DOM.`;
    appendOfficerBroadcast(msg);
    alert(` Decision Approved & Broadcast to All Network Officers!\n\nAction: ${rec.recommended_action}\nTrain: #${rec.target_train_id}\nSaved: ${rec.delay_savings_min} mins`);
    fetchState();
  })
  .catch(err => console.error("Could not approve recommendation:", err));
}


function openOverrideModal() {
  const modal = document.getElementById("override-modal");
  if (modal) modal.style.display = "flex";
}

function closeOverrideModal() {
  const modal = document.getElementById("override-modal");
  if (modal) modal.style.display = "none";
  const evalBox = document.getElementById("eval-result-box");
  if (evalBox) evalBox.style.display = "none";
  const btnInsist = document.getElementById("btn-insist-override");
  if (btnInsist) btnInsist.style.display = "none";
}

function evaluateOverride(isInsisted) {
  const trainId = document.getElementById("override-train-id").value;
  const action = document.getElementById("override-action").value;
  const location = document.getElementById("override-location").value;
  const reason = document.getElementById("override-reason").value || "Operational priority override";

  fetch("/api/evaluate_override", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      train_id: trainId,
      proposed_action: action,
      location: location,
      reason: reason,
      is_insisted: isInsisted
    })
  })
  .then(res => res.json())
  .then(data => {
    const evalData = data.evaluation;
    const evalBox = document.getElementById("eval-result-box");
    const warnText = document.getElementById("eval-warning-text");
    const counterText = document.getElementById("eval-counter-proposal");
    const btnInsist = document.getElementById("btn-insist-override");

    if (evalData.status === "WARNING_COUNTER_PROPOSAL" && !isInsisted) {
      if (evalBox) evalBox.style.display = "block";
      if (warnText) warnText.innerText = evalData.warning;
      if (counterText) counterText.innerText = evalData.counter_proposal;
      if (btnInsist) btnInsist.style.display = "inline-block";
    } else {
      alert(isInsisted ? ` Officer INSISTED Override Logged & Executed!\n\nStored in Officer_Feedback_DB for RL training.` : ` Officer Decision Approved & Dispatched!`);
      closeOverrideModal();
      fetchState();
    }
  })
  .catch(err => console.error("Error evaluating override:", err));
}

// . Render Moving Geographic Train Markers with Yard Parking
function renderMapTrainMarkers() {
  if (!geoMap || !currentState || !currentState.trains) return;

  currentState.trains.forEach((t) => {
    // If train has NOT_STARTED, hide marker
    if (t.status === "NOT_STARTED") {
      if (trainMarkers[t.train_id]) {
        geoMap.removeLayer(trainMarkers[t.train_id]);
        delete trainMarkers[t.train_id];
      }
      return;
    }

    // If train HAS FINISHED, clear it from main line and park in Kanpur Yard
    if (t.status === "FINISHED") {
      if (trainMarkers[t.train_id]) {
        // Park marker in Stabling Yard area (slightly offset from main line)
        const yardLat = STATION_COORDS["CNB"][0] - 0.015;
        const yardLon = STATION_COORDS["CNB"][1] + 0.02;
        trainMarkers[t.train_id].setLatLng([yardLat, yardLon]);
        trainMarkers[t.train_id].setStyle({ fillColor: "#64748b", fillOpacity: 0.4, radius: 4 });
        trainMarkers[t.train_id].bindTooltip(`Train #${t.train_id} (${t.name}) -- PARKED IN KANPUR PIT YARD`, { direction: "top" });
      }
      return;
    }

    const lat = t.lat || STATION_COORDS["NDLS"][0];
    const lon = t.lon || STATION_COORDS["NDLS"][1];
    const color = getTrainColor(t.train_type, t.priority);

    if (trainMarkers[t.train_id]) {
      trainMarkers[t.train_id].setLatLng([lat, lon]);
      trainMarkers[t.train_id].setStyle({ fillColor: color, fillOpacity: 0.95, radius: 6 });
    } else {
      const marker = L.circleMarker([lat, lon], {
        radius: 6,
        fillColor: color,
        color: "#ffffff",
        weight: 1.5,
        opacity: 1,
        fillOpacity: 0.95
      }).addTo(geoMap);

      marker.bindTooltip(`Train #${t.train_id} (${t.name})`, { direction: "top" });
      marker.on("click", () => {
        selectedTrainId = t.train_id;
        updateInspector(t.train_id);
      });

      trainMarkers[t.train_id] = marker;
    }
  });
}

function renderCommsTerminal() {
  if (!currentState || !currentState.comms_log) return;
  const terminal = document.getElementById("comms-terminal");
  if (!terminal) return;

  const logs = currentState.comms_log;

  let html = `<div class="comms-msg sys-msg"><span class="time">[05:50]</span> <strong class="tag tag-sys">[SYS]</strong> <span class="txt">IRECO G&SR Control Desk Initialized for Delhi-Kanpur Corridor.</span></div>`;
  
  logs.forEach((entry) => {
    let tagClass = "tag-sys";
    if (entry.sender.includes("SM")) tagClass = "tag-sm";
    else if (entry.sender.includes("SCOR")) tagClass = "tag-scor";
    else if (entry.sender.includes("TPC")) tagClass = "tag-tpc";
    else if (entry.sender.includes("LOCO")) tagClass = "tag-loco";

    html += `
      <div class="comms-msg cat-${(entry.category || 'general').toLowerCase()}">
        <span class="time">[${entry.time}]</span>
        <strong class="tag ${tagClass}">[${entry.sender} -> ${entry.recipient}]</strong>
        <span class="txt">${entry.message}</span>
      </div>
    `;
  });

  terminal.innerHTML = html;
  terminal.scrollTop = terminal.scrollHeight;
}


function updateInspector(trainId) {
  const body = document.getElementById("inspector-body");
  const badge = document.getElementById("inspect-train-id");

  if (!currentState || !currentState.trains) return;
  const train = currentState.trains.find((t) => t.train_id === trainId);

  if (!train) {
    if (body) body.innerHTML = `<p class="placeholder-text">Train ${trainId} not active.</p>`;
    return;
  }

  if (badge) badge.innerText = `Train #${train.train_id}`;

  const isHeld = train.status.startsWith("HELD");
  const isFinished = train.status === "FINISHED";
  const color = getTrainColor(train.train_type, train.priority);
  const schedTime = `${Math.floor(train.scheduled_entry_min / 60).toString().padStart(2, '0')}:${(train.scheduled_entry_min % 60).toString().padStart(2, '0')}`;

  if (body) {
    body.innerHTML = `
      <div style="margin-bottom: 0.5rem;">
        <strong style="font-size: 1rem; color: ${color};">${train.name}</strong>
        <span style="font-size: 0.75rem; color: var(--text-muted); margin-left: 0.5rem;">(${train.train_type})</span>
      </div>
      <div class="train-spec-grid">
        <div class="spec-item">
          <span>Priority Weight</span>
          <strong>W = ${train.priority}</strong>
        </div>
        <div class="spec-item">
          <span>Operational Status</span>
          <strong style="color: ${isFinished ? '#10b981' : (isHeld ? '#ef4444' : '#06b6d4')}">${isFinished ? 'FINISHED (Parked in Yard)' : train.status}</strong>
        </div>
        <div class="spec-item">
          <span>Scheduled Departure</span>
          <strong>${schedTime}</strong>
        </div>
        <div class="spec-item">
          <span>Current Speed</span>
          <strong>${train.current_speed_kmh} km/h</strong>
        </div>
        <div class="spec-item">
          <span>GPS Coords</span>
          <strong>${train.lat}, ${train.lon}</strong>
        </div>
        <div class="spec-item">
          <span>Total Delay</span>
          <strong class="${isHeld ? 'status-held' : ''}">${train.total_delay_min} min</strong>
        </div>
      </div>
      ${isFinished ? `<div class="reason-box" style="border-left-color: #10b981; background: rgba(16, 185, 129, 0.1); color: #6ee7b7;"> <strong>Journey Complete:</strong> Train reached Kanpur Central (CNB) and is stabled in the passenger washing pit lines.</div>` : ''}
      ${train.statutory_authority ? `<div class="reason-box" style="border-left-color: #06b6d4; background: rgba(6, 182, 212, 0.1);"> <strong>Statutory Authority Form:</strong> ${train.statutory_authority}</div>` : ""}
      ${train.held_reason ? `<div class="reason-box"> <strong>Driver Action:</strong> ${train.held_reason}</div>` : ""}
    `;
  }
}

function renderChartCanvas() {
  if (!chartCtx || !chartCanvas) return;

  const W = chartCanvas.width;
  const H = chartCanvas.height;

  chartCtx.fillStyle = "#ffffff";
  chartCtx.fillRect(0, 0, W, H);

  chartCtx.fillStyle = "#334155";
  chartCtx.font = "700 10px Inter";
  chartCtx.textAlign = "right";

  STATIONS.forEach((stn) => {
    const y = 30 + (STATION_DIST[stn] / TOTAL_DIST) * (H - 60);
    chartCtx.fillText(stn, 45, y + 3);
    chartCtx.strokeStyle = "#e2e8f0";
    chartCtx.lineWidth = 1;
    chartCtx.beginPath();
    chartCtx.moveTo(50, y);
    chartCtx.lineTo(W - 20, y);
    chartCtx.stroke();
  });


  if (currentState && currentState.trains) {
    currentState.trains.forEach((t) => {
      if (t.status === "NOT_STARTED" || t.trajectory_count < 2) return;

      const color = getTrainColor(t.train_type, t.priority);
      const y = 30 + (t.current_distance_km / TOTAL_DIST) * (H - 60);
      const x = 50 + (currentState.current_time_min / 1440.0) * (W - 70);

      chartCtx.beginPath();
      chartCtx.arc(x, y, 3.5, 0, Math.PI * 2);
      chartCtx.fillStyle = color;
      chartCtx.fill();
    });
  }
}
