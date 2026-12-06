function previousBusinessDayIso(isoDate) {
  if (
    window.ComparisonPeriod &&
    typeof window.ComparisonPeriod.previousBusinessDayIso === "function"
  ) {
    return window.ComparisonPeriod.previousBusinessDayIso(isoDate);
  }
  const date = new Date(`${isoDate}T12:00:00`);
  do {
    date.setDate(date.getDate() - 1);
  } while (date.getDay() === 0 || date.getDay() === 6);
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function navigateToWeekFriday(weekFridayIso) {
  const referenceDateInput = document.getElementById("reference_date");
  const previousDateInput = document.getElementById("previous_date");
  if (!referenceDateInput || !weekFridayIso) {
    return;
  }
  if (window.ComparisonPeriod) {
    window.ComparisonPeriod.setSelectedPeriod(window.ComparisonPeriod.PERIOD_DAY);
  }
  referenceDateInput.value = weekFridayIso;
  if (previousDateInput) {
    previousDateInput.value = previousBusinessDayIso(weekFridayIso);
  }
  submitHeaderDateForm();
}

function initializeWeekPager() {
  const previousWeekBtn = document.getElementById("previousWeekBtn");
  const nextWeekBtn = document.getElementById("nextWeekBtn");
  if (previousWeekBtn) {
    previousWeekBtn.addEventListener("click", () => {
      navigateToWeekFriday(window.previousWeekFriday);
    });
  }
  if (nextWeekBtn) {
    const parisToday = window.parisToday || "";
    const nextWeekFriday = window.nextWeekFriday || "";
    if (parisToday && nextWeekFriday && nextWeekFriday >= parisToday) {
      nextWeekBtn.disabled = true;
      nextWeekBtn.title = "Next week is not available yet";
    }
    nextWeekBtn.addEventListener("click", () => {
      if (nextWeekBtn.disabled) {
        return;
      }
      navigateToWeekFriday(window.nextWeekFriday);
    });
  }
}

function isWeeklyRecapOverlayOpen() {
  const overlay = document.getElementById("weeklyRecapOverlay");
  return Boolean(overlay && overlay.classList.contains("active"));
}

function openWeeklyRecapOverlay() {
  const overlay = document.getElementById("weeklyRecapOverlay");
  if (!overlay) {
    return;
  }
  overlay.classList.add("active");
  overlay.setAttribute("aria-hidden", "false");
}

function closeWeeklyRecapOverlay() {
  const overlay = document.getElementById("weeklyRecapOverlay");
  if (!overlay) {
    return;
  }
  overlay.classList.remove("active");
  overlay.setAttribute("aria-hidden", "true");
}

function renderWeeklyRecap(data) {
  const contentEl = document.getElementById("weeklyRecapContent");
  const detailEl = document.getElementById("weeklyRecapDetail");
  const titleEl = document.getElementById("weeklyRecapTitle");
  const regenerateBtn = document.getElementById("regenerateWeeklyRecapBtn");
  if (!contentEl) {
    return;
  }
  if (titleEl) {
    titleEl.textContent = "Weekly Market Recap";
  }
  if (regenerateBtn) {
    regenerateBtn.disabled = false;
    regenerateBtn.title = "";
  }
  contentEl.classList.remove("error");
  const headline = data.title
    ? `<p class="daily-recap-headline">${escapeHtml(data.title)}</p>`
    : "";
  contentEl.innerHTML = headline + buildRecapSection("Summary", data.main_summary || "");
  if (detailEl) {
    detailEl.innerHTML =
      buildRecapSection("United States", data.us_summary || "") +
      buildRecapSection("Europe", data.eur_summary || "") +
      buildRecapSection("Japan", data.jp_summary || "") +
      buildRecapSection("Additional", data.additional_summary || "");
  }
}

function renderWeeklyRecapMissing(data) {
  const contentEl = document.getElementById("weeklyRecapContent");
  const detailEl = document.getElementById("weeklyRecapDetail");
  const regenerateBtn = document.getElementById("regenerateWeeklyRecapBtn");
  if (!contentEl) {
    return;
  }
  const missing = Array.isArray(data.missing_session_dates)
    ? data.missing_session_dates
    : [];
  const holidayDates = Array.isArray(data.full_holiday_dates)
    ? data.full_holiday_dates
    : [];
  contentEl.classList.add("error");
  contentEl.style.whiteSpace = "pre-wrap";
  contentEl.textContent =
    "Weekly recap is not ready yet.\n" +
    (missing.length
      ? `Missing daily recaps for: ${missing.join(", ")}.`
      : "All required daily recaps are present, but the weekly recap has not been generated.") +
    (holidayDates.length
      ? `\nFull US/FR/JP holiday sessions (no daily required): ${holidayDates.join(", ")}.`
      : "");
  if (detailEl) {
    detailEl.innerHTML = "";
  }
  if (regenerateBtn) {
    regenerateBtn.disabled = missing.length > 0;
    regenerateBtn.title = missing.length
      ? "Generate after every required daily recap exists"
      : "";
  }
}

function renderWeeklyRecapError(message) {
  const contentEl = document.getElementById("weeklyRecapContent");
  const detailEl = document.getElementById("weeklyRecapDetail");
  if (contentEl) {
    contentEl.classList.add("error");
    contentEl.textContent = message;
  }
  if (detailEl) {
    detailEl.innerHTML = "";
  }
}

async function loadWeeklyRecap() {
  const contentEl = document.getElementById("weeklyRecapContent");
  if (!contentEl || !window.weekFriday) {
    return;
  }
  contentEl.classList.remove("error");
  contentEl.textContent = "Loading weekly recap…";
  const params = new URLSearchParams({ week_friday: window.weekFriday });
  try {
    const response = await fetch(`/analysis/weekly-recap?${params.toString()}`, {
      headers: { Accept: "application/json" },
    });
    const data = await response.json();
    if (response.status === 409) {
      renderWeeklyRecapMissing(data);
      return;
    }
    if (response.status === 404) {
      renderWeeklyRecapMissing({
        missing_session_dates: [],
        full_holiday_dates: [],
      });
      return;
    }
    if (!response.ok) {
      const detail =
        (data && (data.detail || data.error_message)) ||
        `Failed to load weekly recap (${response.status}).`;
      renderWeeklyRecapError(
        typeof detail === "string" ? detail : JSON.stringify(detail)
      );
      return;
    }
    renderWeeklyRecap(data);
  } catch (error) {
    renderWeeklyRecapError(error.message || "Failed to load weekly recap.");
  }
}

function buildWeeklyRecapJobHref(weekFriday) {
  const href = new URL("/market-recap/", window.location.origin);
  href.searchParams.set("reference_date", weekFriday);
  href.searchParams.set("previous_date", previousBusinessDayIso(weekFriday));
  href.searchParams.set("open", "weekly");
  return `${href.pathname}${href.search}`;
}

async function queueWeeklyRecap() {
  if (!window.weekFriday) {
    return;
  }
  try {
    const response = await fetch("/analysis/weekly-recap/generate", {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": getCsrfToken(),
      },
      body: JSON.stringify({ week_friday: window.weekFriday }),
    });
    const data = await response.json();
    if (response.status === 409) {
      openWeeklyRecapOverlay();
      renderWeeklyRecapMissing(data);
      return;
    }
    if (!response.ok || !data.request_id) {
      const detail =
        (data && (data.detail || data.error_message || data.message)) ||
        `Failed to queue weekly recap (${response.status}).`;
      openWeeklyRecapOverlay();
      renderWeeklyRecapError(
        typeof detail === "string" ? detail : JSON.stringify(detail)
      );
      return;
    }
    window.trackLlmAnalysisJob({
      requestId: data.request_id,
      label: `Weekly recap for the week ending ${window.weekFriday}`,
      runningMessage: "Generating weekly recap…",
      href: buildWeeklyRecapJobHref(window.weekFriday),
    });
    if (data.already_running && typeof window.notifyLlmJobAlreadyRunning === "function") {
      window.notifyLlmJobAlreadyRunning({
        title: "Already running",
        requestId: data.request_id,
        message:
          "This weekly recap is already being generated. Request id: " +
          data.request_id,
      });
    }
    closeWeeklyRecapOverlay();
  } catch (error) {
    openWeeklyRecapOverlay();
    renderWeeklyRecapError(error.message || "Failed to queue the weekly recap.");
  }
}

function generateWeeklyRecap() {
  if (!window.weekFriday || typeof window.confirmBackgroundLlmJob !== "function") {
    return;
  }
  window.confirmBackgroundLlmJob({
    title: "Generate weekly recap",
    message:
      `Generate the weekly recap for the week ending ${window.weekFriday}? ` +
      "This will run in the background and may take a while. You can keep using the site. " +
      "A notice will appear when the recap is ready.",
    onConfirm: queueWeeklyRecap,
  });
}

function initializeWeeklyRecapControls() {
  const weeklyRecapBtn = document.getElementById("weeklyRecapBtn");
  const closeBtn = document.getElementById("weeklyRecapClose");
  const regenerateBtn = document.getElementById("regenerateWeeklyRecapBtn");
  const overlay = document.getElementById("weeklyRecapOverlay");

  initializeWeekPager();

  if (weeklyRecapBtn) {
    weeklyRecapBtn.addEventListener("click", () => {
      if (weeklyRecapBtn.disabled) {
        return;
      }
      openWeeklyRecapOverlay();
      loadWeeklyRecap();
    });
  }
  if (closeBtn) {
    closeBtn.addEventListener("click", closeWeeklyRecapOverlay);
  }
  if (regenerateBtn) {
    regenerateBtn.addEventListener("click", generateWeeklyRecap);
  }
  if (new URLSearchParams(window.location.search).get("open") === "weekly") {
    openWeeklyRecapOverlay();
    loadWeeklyRecap();
  }
  if (overlay) {
    overlay.addEventListener("click", (event) => {
      if (event.target === overlay) {
        closeWeeklyRecapOverlay();
      }
    });
  }
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && isWeeklyRecapOverlayOpen()) {
      closeWeeklyRecapOverlay();
    }
  });
}
