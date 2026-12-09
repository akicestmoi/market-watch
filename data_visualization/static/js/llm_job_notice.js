const LLM_JOB_STORAGE_KEY = "marketWatchLlmJobs";
const LLM_JOB_POLL_MAX_MS = 20 * 60 * 1000;

const pollingRequestIds = new Set();
let confirmHandler = null;

function readLlmJobs() {
  try {
    const raw = window.localStorage.getItem(LLM_JOB_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch (_error) {
    return [];
  }
}

function writeLlmJobs(jobs) {
  window.localStorage.setItem(LLM_JOB_STORAGE_KEY, JSON.stringify(jobs));
}

function removeLlmJob(requestId) {
  writeLlmJobs(readLlmJobs().filter((job) => job.requestId !== requestId));
}

function sleepMs(delayMs) {
  return new Promise((resolve) => {
    window.setTimeout(resolve, delayMs);
  });
}

const RUNNING_MESSAGE_BY_TASK_NAME = {
  "llm_analysis.delayed.generate_daily_recap_task": "Generating daily recap…",
  "llm_analysis.delayed.generate_weekly_recap_task": "Generating weekly recap…",
  "llm_analysis.delayed.generate_economic_recap_task": "Generating economic recap…",
  "management.delayed.ingest_market_watch_historical_task": "Ingesting historical data…",
};

function getNoticeStack() {
  let stack = document.getElementById("llm-job-notices");
  if (stack) {
    return stack;
  }
  stack = document.createElement("div");
  stack.id = "llm-job-notices";
  stack.className = "llm-job-notices";
  document.body.appendChild(stack);
  return stack;
}

function getRunningMessage(job) {
  if (job.runningMessage) {
    return job.runningMessage;
  }
  return RUNNING_MESSAGE_BY_TASK_NAME[job.taskName] || "Working…";
}

function updateStoredJob(job) {
  const jobs = readLlmJobs().filter((stored) => stored.requestId !== job.requestId);
  jobs.push(job);
  writeLlmJobs(jobs);
}

function runningJobElementId(requestId) {
  return `llm-job-running-${requestId}`;
}

function removeRunningJob(requestId) {
  const card = document.getElementById(runningJobElementId(requestId));
  if (card) {
    card.remove();
  }
}

function ensureRunningJob(job) {
  const existing = document.getElementById(runningJobElementId(job.requestId));
  if (existing) {
    const label = existing.querySelector(".llm-job-running-label");
    const taskValue = existing.querySelector("[data-field='task']");
    if (label) {
      label.textContent = getRunningMessage(job);
    }
    if (taskValue) {
      taskValue.textContent = job.taskName || "Waiting for the worker…";
    }
    return existing;
  }

  const card = document.createElement("div");
  card.id = runningJobElementId(job.requestId);
  card.className = "llm-job-running";
  card.setAttribute("role", "status");

  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "llm-job-running-toggle";
  toggle.setAttribute("aria-expanded", "false");

  const label = document.createElement("span");
  label.className = "llm-job-running-label";
  label.textContent = getRunningMessage(job);

  const chevron = document.createElement("span");
  chevron.className = "llm-job-running-chevron";
  chevron.setAttribute("aria-hidden", "true");
  chevron.textContent = "▸";

  toggle.appendChild(label);
  toggle.appendChild(chevron);
  toggle.addEventListener("click", () => {
    const expanded = !card.classList.contains("is-expanded");
    card.classList.toggle("is-expanded", expanded);
    toggle.setAttribute("aria-expanded", expanded ? "true" : "false");
    chevron.textContent = expanded ? "▾" : "▸";
  });

  const details = document.createElement("dl");
  details.className = "llm-job-running-details";

  const requestTerm = document.createElement("dt");
  requestTerm.textContent = "Request id";
  const requestValue = document.createElement("dd");
  requestValue.textContent = job.requestId;

  const taskTerm = document.createElement("dt");
  taskTerm.textContent = "Task";
  const taskValue = document.createElement("dd");
  taskValue.dataset.field = "task";
  taskValue.textContent = job.taskName || "Waiting for the worker…";

  details.append(requestTerm, requestValue, taskTerm, taskValue);
  card.append(toggle, details);
  getNoticeStack().appendChild(card);
  return card;
}

function showBackgroundJobToast(message, failed, href) {
  const toast = document.createElement("div");
  toast.className = failed ? "llm-job-toast is-failed" : "llm-job-toast";
  toast.setAttribute("role", "status");

  const closeButton = document.createElement("button");
  closeButton.type = "button";
  closeButton.className = "llm-job-toast-close";
  closeButton.setAttribute("aria-label", "Close");
  closeButton.textContent = "×";
  closeButton.addEventListener("click", (event) => {
    event.stopPropagation();
    toast.remove();
  });

  const body = document.createElement("button");
  body.type = "button";
  body.className = "llm-job-toast-body";
  body.textContent = message;
  if (!failed && href) {
    body.addEventListener("click", () => {
      if (typeof window.assignWithPageLoader === "function") {
        window.assignWithPageLoader(href);
      } else {
        window.location.assign(href);
      }
    });
  }

  toast.appendChild(closeButton);
  toast.appendChild(body);
  getNoticeStack().appendChild(toast);
}

function showLlmJobNotice(job, message, failed) {
  showBackgroundJobToast(message, failed, job.href || null);
}

async function pollLlmJob(job) {
  if (!job || !job.requestId || pollingRequestIds.has(job.requestId)) {
    return;
  }
  pollingRequestIds.add(job.requestId);
  ensureRunningJob(job);
  let delayMs = 1000;
  const startedAt = Date.now();
  try {
    while (Date.now() - startedAt < LLM_JOB_POLL_MAX_MS) {
      const response = await fetch(`/management/delayed-jobs/${job.requestId}/`);
      const payload = await response.json();
      if (payload && payload.task_name && payload.task_name !== job.taskName) {
        job.taskName = payload.task_name;
        updateStoredJob(job);
        ensureRunningJob(job);
      }
      if (response.status === 202) {
        delayMs = Math.min(delayMs * 2, 15000);
        await sleepMs(delayMs);
        continue;
      }
      removeLlmJob(job.requestId);
      removeRunningJob(job.requestId);
      if (response.ok && payload.status === "success") {
        showLlmJobNotice(job, `${job.label} is ready.`, false);
      } else {
        const detail = payload.error_message || payload.message || "The job failed.";
        showLlmJobNotice(job, `${job.label} failed. ${detail}`, true);
      }
      return;
    }
    removeLlmJob(job.requestId);
    removeRunningJob(job.requestId);
    showLlmJobNotice(job, `${job.label} is still running. Check back later.`, true);
  } catch (_error) {
    removeRunningJob(job.requestId);
    showLlmJobNotice(job, `${job.label} could not be checked.`, true);
  } finally {
    pollingRequestIds.delete(job.requestId);
  }
}

function trackLlmAnalysisJob(job) {
  const jobs = readLlmJobs().filter((stored) => stored.requestId !== job.requestId);
  jobs.push(job);
  writeLlmJobs(jobs);
  ensureRunningJob(job);
  pollLlmJob(job);
}

function notifyLlmJobAlreadyRunning(options) {
  ensureBackgroundConfirm();
  const title = document.getElementById("llm-job-confirm-title");
  const message = document.getElementById("llm-job-confirm-message");
  const okButton = document.getElementById("llm-job-confirm-ok");
  const cancelButton = document.getElementById("llm-job-confirm-cancel");
  if (title) {
    title.textContent = options.title || "Already running";
  }
  if (message) {
    message.textContent =
      options.message ||
      "This job is already running. Request id: " + (options.requestId || "");
  }
  if (okButton) {
    okButton.textContent = "OK";
  }
  if (cancelButton) {
    cancelButton.hidden = true;
  }
  confirmHandler = () => {
    if (cancelButton) {
      cancelButton.hidden = false;
    }
    if (okButton) {
      okButton.textContent = "Generate";
    }
  };
  document.getElementById("llm-job-confirm-overlay").classList.add("is-open");
}

function closeBackgroundConfirm() {
  const overlay = document.getElementById("llm-job-confirm-overlay");
  if (overlay) {
    overlay.classList.remove("is-open");
  }
  const okButton = document.getElementById("llm-job-confirm-ok");
  const cancelButton = document.getElementById("llm-job-confirm-cancel");
  if (okButton) {
    okButton.textContent = "Generate";
  }
  if (cancelButton) {
    cancelButton.hidden = false;
  }
  confirmHandler = null;
}

function ensureBackgroundConfirm() {
  if (document.getElementById("llm-job-confirm-overlay")) {
    return;
  }
  const overlay = document.createElement("div");
  overlay.id = "llm-job-confirm-overlay";
  overlay.className = "llm-job-confirm-overlay";
  overlay.innerHTML =
    "<div class=\"llm-job-confirm\" role=\"dialog\" aria-modal=\"true\" aria-labelledby=\"llm-job-confirm-title\">" +
    "<div class=\"llm-job-confirm-header\">" +
    "<h3 class=\"llm-job-confirm-title\" id=\"llm-job-confirm-title\">Generate recap</h3>" +
    "<button type=\"button\" class=\"llm-job-confirm-close\" id=\"llm-job-confirm-close\" aria-label=\"Close\">&times;</button>" +
    "</div>" +
    "<div class=\"llm-job-confirm-body\"><p id=\"llm-job-confirm-message\"></p></div>" +
    "<div class=\"llm-job-confirm-footer\">" +
    "<button type=\"button\" class=\"btn-cancel\" id=\"llm-job-confirm-cancel\">Cancel</button>" +
    "<button type=\"button\" class=\"btn-primary\" id=\"llm-job-confirm-ok\">Generate</button>" +
    "</div></div>";
  document.body.appendChild(overlay);
  overlay.addEventListener("click", (event) => {
    if (event.target === overlay) {
      closeBackgroundConfirm();
    }
  });
  document.getElementById("llm-job-confirm-close").addEventListener("click", closeBackgroundConfirm);
  document.getElementById("llm-job-confirm-cancel").addEventListener("click", closeBackgroundConfirm);
  document.getElementById("llm-job-confirm-ok").addEventListener("click", () => {
    const handler = confirmHandler;
    closeBackgroundConfirm();
    if (typeof handler === "function") {
      handler();
    }
  });
}

function confirmBackgroundLlmJob(options) {
  ensureBackgroundConfirm();
  const title = document.getElementById("llm-job-confirm-title");
  const message = document.getElementById("llm-job-confirm-message");
  if (title) {
    title.textContent = options.title || "Generate recap";
  }
  if (message) {
    message.textContent =
      options.message ||
      "This will run in the background and may take a while. You can keep using the site. A notice will appear when the recap is ready.";
  }
  confirmHandler = options.onConfirm;
  document.getElementById("llm-job-confirm-overlay").classList.add("is-open");
}

window.trackLlmAnalysisJob = trackLlmAnalysisJob;
window.confirmBackgroundLlmJob = confirmBackgroundLlmJob;
window.notifyLlmJobAlreadyRunning = notifyLlmJobAlreadyRunning;
window.showBackgroundJobToast = showBackgroundJobToast;

document.addEventListener("DOMContentLoaded", () => {
  readLlmJobs().forEach((job) => {
    ensureRunningJob(job);
    pollLlmJob(job);
  });
});
