/**
 * Toast when a Beat scheduled task finishes (no loader while it runs).
 * Reuses the delayed-job toast UI; does not touch delayed-job running pills.
 */

const SCHEDULED_TASK_NOTICE_STORAGE_KEY = "marketWatchScheduledTaskNotices";
const SCHEDULED_TASK_POLL_MAX_MS = 12 * 60 * 60 * 1000;
const MANAGEMENT_TASKS_HREF = "/management/?panel=tasks";

let scheduledTaskPollStarted = false;

function getParisTodayIso() {
  return new Date().toLocaleDateString("en-CA", { timeZone: "Europe/Paris" });
}

function sleepMs(delayMs) {
  return new Promise((resolve) => {
    window.setTimeout(resolve, delayMs);
  });
}

function readScheduledTaskNoticeState() {
  try {
    const raw = window.localStorage.getItem(SCHEDULED_TASK_NOTICE_STORAGE_KEY);
    const parsed = raw ? JSON.parse(raw) : null;
    if (
      !parsed ||
      typeof parsed !== "object" ||
      !Array.isArray(parsed.seenRunIds)
    ) {
      return { date: getParisTodayIso(), seenRunIds: [], primed: false };
    }
    return {
      date: typeof parsed.date === "string" ? parsed.date : getParisTodayIso(),
      seenRunIds: parsed.seenRunIds
        .map((runId) => Number(runId))
        .filter((runId) => Number.isFinite(runId)),
      primed: Boolean(parsed.primed),
    };
  } catch (_error) {
    return { date: getParisTodayIso(), seenRunIds: [], primed: false };
  }
}

function writeScheduledTaskNoticeState(state) {
  window.localStorage.setItem(
    SCHEDULED_TASK_NOTICE_STORAGE_KEY,
    JSON.stringify(state),
  );
}

function getScheduledTaskLabel(run) {
  if (run.display_name) {
    return run.display_name;
  }
  if (run.event_id !== null && run.event_id !== undefined) {
    return `Scheduled task ${run.event_id}`;
  }
  return `Scheduled task run ${run.id}`;
}

function formatScheduledTaskOutcomeLabel(outcome) {
  if (outcome === "success") {
    return "finished successfully";
  }
  if (outcome === "partial") {
    return "finished with partial success";
  }
  if (outcome === "skipped") {
    return "finished (skipped)";
  }
  if (outcome === "error") {
    return "failed";
  }
  return "finished";
}

function toastScheduledTaskFinish(run) {
  const label = getScheduledTaskLabel(run);
  const failed = run.outcome === "error";
  const message = `${label} ${formatScheduledTaskOutcomeLabel(run.outcome)}.`;
  if (typeof window.showBackgroundJobToast === "function") {
    window.showBackgroundJobToast(
      message,
      failed,
      failed ? null : MANAGEMENT_TASKS_HREF,
    );
    return;
  }
  window.alert(message);
}

function listFinishedRuns(runs) {
  return runs.filter((run) => run && run.outcome);
}

async function pollScheduledTaskFinishes() {
  if (scheduledTaskPollStarted) {
    return;
  }
  scheduledTaskPollStarted = true;

  let delayMs = 5000;
  const startedAt = Date.now();
  while (Date.now() - startedAt < SCHEDULED_TASK_POLL_MAX_MS) {
    const parisToday = getParisTodayIso();
    let state = readScheduledTaskNoticeState();
    if (state.date !== parisToday) {
      state = { date: parisToday, seenRunIds: [], primed: false };
      writeScheduledTaskNoticeState(state);
    }

    try {
      const response = await fetch(
        `/management/scheduled-task-runs?date=${encodeURIComponent(parisToday)}`,
      );
      if (response.ok) {
        const payload = await response.json();
        const runs = Array.isArray(payload.runs) ? payload.runs : [];
        const finishedRuns = listFinishedRuns(runs);
        const seenRunIdSet = new Set(state.seenRunIds);

        if (!state.primed) {
          // First snapshot: remember already-finished runs so we do not toast history.
          writeScheduledTaskNoticeState({
            date: parisToday,
            seenRunIds: finishedRuns.map((run) => run.id),
            primed: true,
          });
        } else {
          const newlyFinishedRuns = finishedRuns.filter(
            (run) => !seenRunIdSet.has(run.id),
          );
          newlyFinishedRuns.forEach((run) => {
            toastScheduledTaskFinish(run);
            seenRunIdSet.add(run.id);
          });
          if (newlyFinishedRuns.length > 0) {
            writeScheduledTaskNoticeState({
              date: parisToday,
              seenRunIds: Array.from(seenRunIdSet),
              primed: true,
            });
          }
        }
      }
    } catch (_error) {
      // Keep polling; transient network errors should not stop the watcher.
    }

    delayMs = Math.min(delayMs * 1.25, 30000);
    await sleepMs(delayMs);
  }
}

document.addEventListener("DOMContentLoaded", () => {
  pollScheduledTaskFinishes();
});
