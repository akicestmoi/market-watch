/**
 * Management Tasks panel: date picker + grouped scheduled task runs.
 */

const TASK_TAG_COLORS = {
  market_prices: "#2563eb",
  economic_data: "#059669",
  stir: "#7c3aed",
  bond_auctions: "#d97706",
  bond_holders: "#a16207",
  sector_analysis: "#db2777",
  earnings: "#0891b2",
  holidays: "#4b5563",
  central_banks: "#c2410c",
  industry_profitability: "#0d9488",
  trade_rankings: "#ea580c",
  market_analysis: "#f87171",
  economic_analysis: "#b45309",
  management: "#475569",
};

const TASK_TAG_LABELS = {
  market_prices: "Market prices",
  economic_data: "Economic data",
  stir: "STIR",
  bond_auctions: "Bond auctions",
  bond_holders: "Bond holders",
  sector_analysis: "Sector analysis",
  earnings: "Earnings",
  holidays: "Holidays",
  central_banks: "Central banks",
  industry_profitability: "Industry profitability",
  trade_rankings: "Trade rankings",
  market_analysis: "Market analysis",
  economic_analysis: "Economic analysis",
  management: "Management",
};

const TASK_TYPE_COLORS = {
  ingestion: "#0f766e",
  update: "#0f172a",
  cleanup: "#9a3412",
};

const TASK_TYPE_LABELS = {
  ingestion: "Ingestion",
  update: "Update",
  cleanup: "Cleanup",
};

const TASK_DOMAIN_FILTER_ORDER = Object.keys(TASK_TAG_LABELS);
const TASK_TYPE_FILTER_ORDER = Object.keys(TASK_TYPE_LABELS);

let tasksPanelPayload = null;
const selectedDomainFilters = new Set();
const selectedTypeFilters = new Set();

function formatScheduledCellHtml(row) {
  const dependsOn = Array.isArray(row.depends_on) ? row.depends_on : [];
  let html = "";
  if (row.schedule_cadence) {
    html += `<div class="task-schedule-cadence">${escapeHtml(row.schedule_cadence)}</div>`;
  }
  if (dependsOn.length > 0) {
    html += `<div class="task-schedule-after">After ${escapeHtml(dependsOn.join(", "))}</div>`;
  } else if (row.scheduled_for) {
    html += `<div class="task-schedule-time">${escapeHtml(row.scheduled_for)}</div>`;
  }
  return html || "—";
}

function formatTaskDisplayName(row) {
  return `${row.event_id}. ${row.display_name}`;
}

function formatRanAt(isoValue) {
  if (!isoValue) {
    return "—";
  }
  const parsed = new Date(isoValue);
  if (Number.isNaN(parsed.getTime())) {
    return isoValue;
  }
  return parsed.toLocaleTimeString("en-GB", {
    timeZone: "Europe/Paris",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

function formatRunTime(runTimeSeconds) {
  if (runTimeSeconds === null || runTimeSeconds === undefined) {
    return "—";
  }
  const seconds = Number(runTimeSeconds);
  if (Number.isNaN(seconds)) {
    return "—";
  }
  return `${seconds.toFixed(2)} s`;
}

function formatTaskOutcome(outcome) {
  if (!outcome) {
    return { label: "Pending", className: "task-outcome-pending" };
  }
  if (outcome === "success") {
    return { label: "Success", className: "task-outcome-success" };
  }
  if (outcome === "partial") {
    return { label: "Partial", className: "task-outcome-partial" };
  }
  if (outcome === "skipped") {
    return { label: "Skipped", className: "task-outcome-skipped" };
  }
  return { label: "Error", className: "task-outcome-error" };
}

function formatJsonBlock(value) {
  if (value === null || value === undefined) {
    return "null";
  }
  try {
    return JSON.stringify(value, null, 2);
  } catch (error) {
    return String(value);
  }
}

function escapeHtml(text) {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function listTagsPresentInPayload(payload) {
  const domainTags = new Set();
  const typeTags = new Set();
  (payload.groups || []).forEach((group) => {
    (group.rows || []).forEach((row) => {
      if (row.tag) {
        domainTags.add(row.tag);
      }
      if (row.task_type) {
        typeTags.add(row.task_type);
      }
    });
  });
  return { domainTags, typeTags };
}

function doesRowMatchFilters(row) {
  const domainOk =
    selectedDomainFilters.size === 0 || selectedDomainFilters.has(row.tag);
  const typeOk =
    selectedTypeFilters.size === 0 || selectedTypeFilters.has(row.task_type);
  return domainOk && typeOk;
}

function renderTasksFilterBar(payload) {
  const filterBar = document.getElementById("tasks-filter-bar");
  if (!filterBar) {
    return;
  }
  const { domainTags, typeTags } = listTagsPresentInPayload(payload);
  const domainOrder = TASK_DOMAIN_FILTER_ORDER.filter((tag) => domainTags.has(tag));
  const typeOrder = TASK_TYPE_FILTER_ORDER.filter((tag) => typeTags.has(tag));

  let html = "";
  domainOrder.forEach((tag) => {
    const isActive = selectedDomainFilters.has(tag);
    const label = TASK_TAG_LABELS[tag] || tag;
    const color = TASK_TAG_COLORS[tag] || "#64748b";
    html += `<button type="button" class="tasks-filter-chip${isActive ? " is-active" : ""}" data-filter-kind="domain" data-filter-value="${tag}" style="background-color:${color}">${label}</button>`;
  });
  typeOrder.forEach((tag) => {
    const isActive = selectedTypeFilters.has(tag);
    const label = TASK_TYPE_LABELS[tag] || tag;
    const color = TASK_TYPE_COLORS[tag] || "#64748b";
    html += `<button type="button" class="tasks-filter-chip${isActive ? " is-active" : ""}" data-filter-kind="type" data-filter-value="${tag}" style="background-color:${color}">${label}</button>`;
  });
  filterBar.innerHTML = html;
}

function findTaskRowByEventId(eventId) {
  if (!tasksPanelPayload || !Array.isArray(tasksPanelPayload.groups)) {
    return null;
  }
  for (const group of tasksPanelPayload.groups) {
    for (const row of group.rows || []) {
      if (row.event_id === eventId) {
        return row;
      }
    }
  }
  return null;
}

function getTasksCsrfToken() {
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
  return match ? decodeURIComponent(match[1]) : "";
}

let openTaskPayloadRow = null;
let pendingTriggerRow = null;

function ensureTaskConfirmModal() {
  let overlay = document.getElementById("task-confirm-modal-overlay");
  if (overlay) {
    return overlay;
  }
  overlay = document.createElement("div");
  overlay.id = "task-confirm-modal-overlay";
  overlay.className = "task-payload-modal-overlay";
  overlay.innerHTML = `
    <div class="task-confirm-modal" role="dialog" aria-modal="true" aria-labelledby="task-confirm-modal-title">
      <div class="task-payload-modal-header">
        <h3 class="task-payload-modal-title" id="task-confirm-modal-title">Trigger</h3>
        <button type="button" class="modal-close" data-task-confirm-close aria-label="Close">&times;</button>
      </div>
      <div class="task-payload-modal-body">
        <p class="task-confirm-message" id="task-confirm-message"></p>
      </div>
      <div class="task-payload-modal-footer">
        <button type="button" class="result-modal-btn task-rerun-modal-btn" data-task-confirm-submit>Trigger</button>
        <button type="button" class="result-modal-btn" data-task-confirm-close>Cancel</button>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) {
      closeTaskConfirmModal();
    }
  });
  overlay.querySelectorAll("[data-task-confirm-close]").forEach((button) => {
    button.addEventListener("click", () => {
      closeTaskConfirmModal();
    });
  });
  const submitButton = overlay.querySelector("[data-task-confirm-submit]");
  if (submitButton) {
    submitButton.addEventListener("click", () => {
      submitScheduledTaskTrigger();
    });
  }
  return overlay;
}

function openTaskConfirmModal(row) {
  pendingTriggerRow = row;
  const overlay = ensureTaskConfirmModal();
  const message = document.getElementById("task-confirm-message");
  const submitButton = overlay.querySelector("[data-task-confirm-submit]");
  if (message) {
    message.textContent = `Trigger ${formatTaskDisplayName(row)} again?`;
    message.classList.remove("is-error");
  }
  if (submitButton instanceof HTMLButtonElement) {
    submitButton.hidden = false;
    submitButton.disabled = false;
  }
  overlay.classList.add("active");
}

function closeTaskConfirmModal() {
  const overlay = document.getElementById("task-confirm-modal-overlay");
  if (overlay) {
    overlay.classList.remove("active");
  }
  pendingTriggerRow = null;
}

function showTaskConfirmError(message) {
  const overlay = ensureTaskConfirmModal();
  const messageNode = document.getElementById("task-confirm-message");
  const submitButton = overlay.querySelector("[data-task-confirm-submit]");
  if (messageNode) {
    messageNode.textContent = message;
    messageNode.classList.add("is-error");
  }
  if (submitButton instanceof HTMLButtonElement) {
    submitButton.hidden = true;
    submitButton.disabled = false;
  }
}

async function submitScheduledTaskTrigger() {
  const row = pendingTriggerRow;
  if (!row) {
    return;
  }
  const overlay = ensureTaskConfirmModal();
  const submitButton = overlay.querySelector("[data-task-confirm-submit]");
  if (submitButton instanceof HTMLButtonElement) {
    submitButton.disabled = true;
  }
  const body = { event_id: row.event_id };
  const reportingDate = row.call_kwargs && row.call_kwargs.reporting_date;
  if (reportingDate) {
    body.reporting_date = reportingDate;
  }
  const headers = { "Content-Type": "application/json" };
  const csrfToken = getTasksCsrfToken();
  if (csrfToken) {
    headers["X-CSRFToken"] = csrfToken;
  }
  const response = await fetch("/management/scheduled-tasks/run", {
    method: "POST",
    headers,
    credentials: "same-origin",
    body: JSON.stringify(body),
  });
  if (!response.ok) {
    let message = "Could not queue the task.";
    try {
      const payload = await response.json();
      if (payload && payload.message) {
        message = payload.message;
      }
    } catch (_error) {
      // Keep the fallback message when the body is not JSON.
    }
    showTaskConfirmError(message);
    return;
  }
  window.location.reload();
}

function ensureTaskPayloadModal() {
  let overlay = document.getElementById("task-payload-modal-overlay");
  if (overlay) {
    return overlay;
  }
  overlay = document.createElement("div");
  overlay.id = "task-payload-modal-overlay";
  overlay.className = "task-payload-modal-overlay";
  overlay.innerHTML = `
    <div class="task-payload-modal" role="dialog" aria-modal="true" aria-labelledby="task-payload-modal-title">
      <div class="task-payload-modal-header">
        <h3 class="task-payload-modal-title" id="task-payload-modal-title">Task payload</h3>
        <button type="button" class="modal-close" data-task-payload-close aria-label="Close">&times;</button>
      </div>
      <div class="task-payload-modal-body">
        <section class="task-payload-section">
          <h4>Args</h4>
          <pre class="task-payload-pre" id="task-payload-args"></pre>
        </section>
        <section class="task-payload-section">
          <h4>Result</h4>
          <pre class="task-payload-pre" id="task-payload-result"></pre>
        </section>
      </div>
      <div class="task-payload-modal-footer">
        <button type="button" class="result-modal-btn task-rerun-modal-btn" data-task-rerun>Trigger again</button>
        <button type="button" class="result-modal-btn" data-task-payload-close>Close</button>
      </div>
    </div>
  `;
  document.body.appendChild(overlay);
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) {
      closeTaskPayloadModal();
    }
  });
  overlay.querySelectorAll("[data-task-payload-close]").forEach((button) => {
    button.addEventListener("click", () => {
      closeTaskPayloadModal();
    });
  });
  const rerunButton = overlay.querySelector("[data-task-rerun]");
  if (rerunButton) {
    rerunButton.addEventListener("click", () => {
      if (!openTaskPayloadRow) {
        return;
      }
      openTaskConfirmModal(openTaskPayloadRow);
    });
  }
  return overlay;
}

function openTaskPayloadModal(row) {
  openTaskPayloadRow = row;
  const overlay = ensureTaskPayloadModal();
  const title = document.getElementById("task-payload-modal-title");
  const argsNode = document.getElementById("task-payload-args");
  const resultNode = document.getElementById("task-payload-result");
  if (title) {
    title.textContent = formatTaskDisplayName(row);
  }
  if (argsNode) {
    argsNode.textContent = formatJsonBlock(row.call_kwargs || {});
  }
  if (resultNode) {
    resultNode.textContent = formatJsonBlock(row.result);
  }
  overlay.classList.add("active");
}

function closeTaskPayloadModal() {
  const overlay = document.getElementById("task-payload-modal-overlay");
  if (overlay) {
    overlay.classList.remove("active");
  }
}

function renderTasksPanel(payload) {
  const container = document.getElementById("tasks-panel-content");
  if (!container) {
    return;
  }
  if (!payload || !Array.isArray(payload.groups)) {
    container.innerHTML = "<p class=\"tasks-empty\">No scheduled task data.</p>";
    return;
  }

  renderTasksFilterBar(payload);

  let html = "";
  let visibleRowCount = 0;
  payload.groups.forEach((group) => {
    const visibleRows = (group.rows || []).filter(doesRowMatchFilters);
    if (visibleRows.length === 0) {
      return;
    }
    visibleRowCount += visibleRows.length;
    const isExpectedRunDay = group.is_expected_run_day !== false;
    const groupClass = isExpectedRunDay
      ? "tasks-group"
      : "tasks-group tasks-group-off-day";
    html += `<section class="${groupClass}">`;
    html += `<h3 class="tasks-group-title">${escapeHtml(group.schedule_group_label)}</h3>`;
    html += "<div class=\"management-table-wrap tasks-table-wrap\"><table class=\"management-table tasks-table\">";
    html += `<thead><tr>
      <th class="tasks-col-name">Task</th>
      <th class="tasks-col-tags">Tags</th>
      <th class="tasks-col-schedule">Schedule Time</th>
      <th class="tasks-col-started">Start Time</th>
      <th class="tasks-col-executed">Execution Time</th>
      <th class="tasks-col-ran">Run Time</th>
      <th class="tasks-col-status">Status</th>
      <th class="tasks-col-trigger">Trigger</th>
    </tr></thead><tbody>`;
    visibleRows.forEach((row) => {
      const outcome = formatTaskOutcome(row.outcome);
      const tagLabel = TASK_TAG_LABELS[row.tag] || row.tag;
      const tagColor = TASK_TAG_COLORS[row.tag] || "#64748b";
      const typeLabel = TASK_TYPE_LABELS[row.task_type] || row.task_type;
      const typeColor = TASK_TYPE_COLORS[row.task_type] || "#64748b";
      const descriptionText = escapeHtml(row.description || "");
      html += `<tr>
        <td class="tasks-col-name">
          <div class="task-name-title">${escapeHtml(formatTaskDisplayName(row))}</div>
          <div class="task-name-description">${descriptionText}</div>
        </td>
        <td class="tasks-col-tags">
          <span class="task-tag-chip" style="background-color:${tagColor}">${escapeHtml(tagLabel)}</span>
          <span class="task-tag-chip" style="background-color:${typeColor}">${escapeHtml(typeLabel)}</span>
        </td>
        <td class="tasks-col-schedule">${formatScheduledCellHtml(row)}</td>
        <td class="tasks-col-started">${escapeHtml(formatRanAt(row.started_at))}</td>
        <td class="tasks-col-executed">${escapeHtml(formatRanAt(row.ran_at))}</td>
        <td class="tasks-col-ran">${escapeHtml(formatRunTime(row.run_time_seconds))}</td>
        <td class="tasks-col-status">
          <div class="task-status-cell">
            <span class="task-outcome-badge ${outcome.className}">${outcome.label}</span>
            <button type="button" class="task-payload-btn" data-task-event-id="${row.event_id}" aria-label="Show args and result">›</button>
          </div>
        </td>
        <td class="tasks-col-trigger">
          <button type="button" class="task-rerun-btn" data-task-rerun-event-id="${row.event_id}">Trigger</button>
        </td>
      </tr>`;
    });
    html += "</tbody></table></div></section>";
  });
  if (visibleRowCount === 0) {
    container.innerHTML =
      "<p class=\"tasks-empty\">No tasks match the selected filters.</p>";
    return;
  }
  container.innerHTML = html;
}

function toggleTasksFilter(kind, value) {
  const selected =
    kind === "domain" ? selectedDomainFilters : selectedTypeFilters;
  if (selected.has(value)) {
    selected.delete(value);
  } else {
    selected.add(value);
  }
  if (tasksPanelPayload) {
    renderTasksPanel(tasksPanelPayload);
  }
}

function initTasksFilterBar() {
  const filterBar = document.getElementById("tasks-filter-bar");
  if (!filterBar) {
    return;
  }
  filterBar.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) {
      return;
    }
    const chip = target.closest(".tasks-filter-chip");
    if (!(chip instanceof HTMLElement)) {
      return;
    }
    const kind = chip.getAttribute("data-filter-kind");
    const value = chip.getAttribute("data-filter-value");
    if (!kind || !value) {
      return;
    }
    toggleTasksFilter(kind, value);
  });
}

function initTasksPayloadButtons() {
  const container = document.getElementById("tasks-panel-content");
  if (!container) {
    return;
  }
  container.addEventListener("click", (event) => {
    const target = event.target;
    if (!(target instanceof HTMLElement)) {
      return;
    }
    const rerunButton = target.closest(".task-rerun-btn");
    if (rerunButton instanceof HTMLElement) {
      const rawRerunEventId = rerunButton.getAttribute("data-task-rerun-event-id");
      if (!rawRerunEventId) {
        return;
      }
      const rerunEventId = Number(rawRerunEventId);
      const rerunRow = findTaskRowByEventId(rerunEventId);
      if (!rerunRow) {
        return;
      }
      openTaskConfirmModal(rerunRow);
      return;
    }
    const button = target.closest(".task-payload-btn");
    if (!(button instanceof HTMLElement)) {
      return;
    }
    const rawEventId = button.getAttribute("data-task-event-id");
    if (!rawEventId) {
      return;
    }
    const eventId = Number(rawEventId);
    const row = findTaskRowByEventId(eventId);
    if (!row) {
      return;
    }
    openTaskPayloadModal(row);
  });
}

function navigateTasksRunDate(runDate) {
  const nextUrl = new URL(window.location.href);
  nextUrl.searchParams.set("tasks_run_date", runDate);
  nextUrl.searchParams.set("panel", "tasks");
  window.location.assign(nextUrl.toString());
}

function activateManagementPanel(panelName) {
  const tabs = document.querySelectorAll(".management-panel-tab");
  const panels = document.querySelectorAll(".management-panel");
  tabs.forEach((tab) => {
    const isActive = tab.getAttribute("data-panel") === panelName;
    tab.classList.toggle("is-active", isActive);
    tab.setAttribute("aria-selected", isActive ? "true" : "false");
  });
  panels.forEach((panel) => {
    const isActive = panel.getAttribute("data-panel") === panelName;
    panel.classList.toggle("is-active", isActive);
    panel.hidden = !isActive;
  });
}

function initManagementPanelTabs() {
  const tabs = document.querySelectorAll(".management-panel-tab");
  tabs.forEach((tab) => {
    tab.addEventListener("click", () => {
      const panelName = tab.getAttribute("data-panel");
      if (!panelName) {
        return;
      }
      activateManagementPanel(panelName);
    });
  });
}

function initTasksLastButton() {
  const lastBtn = document.getElementById("tasks-last-btn");
  if (!lastBtn) {
    return;
  }
  lastBtn.addEventListener("click", () => {
    const lastRunDate = window.tasksToday || "";
    if (!lastRunDate) {
      return;
    }
    navigateTasksRunDate(lastRunDate);
  });
}

function initTasksPanel() {
  tasksPanelPayload = window.scheduledTaskRunsJSON || null;
  const dateInput = document.getElementById("tasks-run-date");
  if (dateInput) {
    dateInput.value = window.tasksRunDate || window.tasksToday || "";
    dateInput.addEventListener("change", () => {
      if (!dateInput.value) {
        return;
      }
      navigateTasksRunDate(dateInput.value);
    });
  }
  initTasksLastButton();
  initTasksFilterBar();
  initTasksPayloadButtons();
  initManagementPanelTabs();
  activateManagementPanel(window.managementActivePanel || "monitoring");
  if (tasksPanelPayload) {
    renderTasksPanel(tasksPanelPayload);
  }
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") {
      return;
    }
    const confirmOverlay = document.getElementById("task-confirm-modal-overlay");
    if (confirmOverlay && confirmOverlay.classList.contains("active")) {
      closeTaskConfirmModal();
      return;
    }
    closeTaskPayloadModal();
  });
}

document.addEventListener("DOMContentLoaded", initTasksPanel);
