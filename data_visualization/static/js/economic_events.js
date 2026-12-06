function getUpcomingWeekPairs() {
  const body = document.getElementById("upcomingReleasesBody");
  if (!body) {
    return [];
  }
  return Array.from(body.querySelectorAll(".upcoming-week-pair"));
}

function getUpcomingWeekPairLabel(pair) {
  const weekLabels = Array.from(pair.querySelectorAll(".upcoming-week-label")).map(
    (labelEl) => labelEl.textContent.trim()
  );
  if (weekLabels.length === 0) {
    return "";
  }
  if (weekLabels.length === 1) {
    return weekLabels[0];
  }
  const rangeStart = weekLabels[0].split(" – ")[0];
  const rangeEndParts = weekLabels[weekLabels.length - 1].split(" – ");
  const rangeEnd = rangeEndParts[rangeEndParts.length - 1];
  if (!rangeStart || !rangeEnd) {
    return weekLabels.join(" – ");
  }
  return `${rangeStart} – ${rangeEnd}`;
}

function updateUpcomingWeekPager(activePageIndex) {
  const pairs = getUpcomingWeekPairs();
  const prevBtn = document.getElementById("upcomingWeekPrev");
  const nextBtn = document.getElementById("upcomingWeekNext");
  const pageLabel = document.getElementById("upcomingWeekPagerLabel");
  if (!pairs.length) {
    return;
  }

  pairs.forEach((pair, index) => {
    pair.hidden = index !== activePageIndex;
  });

  if (pageLabel) {
    pageLabel.textContent = getUpcomingWeekPairLabel(pairs[activePageIndex]);
  }
  if (prevBtn) {
    prevBtn.disabled = activePageIndex <= 0;
  }
  if (nextBtn) {
    nextBtn.disabled = activePageIndex >= pairs.length - 1;
  }
}

function getInitialUpcomingWeekPairIndex(pairCount) {
  const body = document.getElementById("upcomingReleasesBody");
  const rawInitialPage = body ? body.getAttribute("data-initial-page") : null;
  const parsedInitialPage = rawInitialPage == null ? 0 : Number.parseInt(rawInitialPage, 10);
  if (!Number.isFinite(parsedInitialPage) || parsedInitialPage < 0) {
    return 0;
  }
  return Math.min(parsedInitialPage, Math.max(pairCount - 1, 0));
}

function initializeUpcomingEventsPager() {
  const pairs = getUpcomingWeekPairs();
  if (!pairs.length) {
    return;
  }

  let activePageIndex = getInitialUpcomingWeekPairIndex(pairs.length);
  const prevBtn = document.getElementById("upcomingWeekPrev");
  const nextBtn = document.getElementById("upcomingWeekNext");

  if (prevBtn) {
    prevBtn.addEventListener("click", () => {
      if (activePageIndex <= 0) {
        return;
      }
      activePageIndex -= 1;
      updateUpcomingWeekPager(activePageIndex);
    });
  }
  if (nextBtn) {
    nextBtn.addEventListener("click", () => {
      if (activePageIndex >= pairs.length - 1) {
        return;
      }
      activePageIndex += 1;
      updateUpcomingWeekPager(activePageIndex);
    });
  }

  updateUpcomingWeekPager(activePageIndex);
}

function getEnabledEventTypes() {
  const enabledTypes = new Set();
  document.querySelectorAll(".upcoming-event-type-toggle.active").forEach((button) => {
    const eventType = button.getAttribute("data-event-type");
    if (!eventType) {
      return;
    }
    enabledTypes.add(eventType);
  });
  return enabledTypes;
}

function updateEventTypeToggleLabels() {
  document.querySelectorAll(".upcoming-event-type-toggle").forEach((button) => {
    const eventType = button.getAttribute("data-event-type");
    const label = button.getAttribute("data-label");
    if (!eventType || !label) {
      return;
    }
    const count = document.querySelectorAll(
      `.upcoming-event-row[data-event-type="${eventType}"]`
    ).length;
    button.textContent = count > 0 ? `${label} (${count})` : label;
  });
}

function setElementFilteredOut(element, isFilteredOut) {
  element.classList.toggle("is-filtered-out", isFilteredOut);
  element.hidden = isFilteredOut;
}

function updateUpcomingEventTypeVisibility() {
  const enabledTypes = getEnabledEventTypes();
  document.querySelectorAll(".upcoming-event-row[data-event-type]").forEach((eventRow) => {
    const eventType = eventRow.getAttribute("data-event-type");
    setElementFilteredOut(eventRow, !enabledTypes.has(eventType));
  });

  document.querySelectorAll(".upcoming-day").forEach((daySection) => {
    daySection
      .querySelectorAll(".upcoming-day-holidays, .upcoming-day-releases")
      .forEach((container) => {
        const hasVisibleEventRow = Array.from(
          container.querySelectorAll(".upcoming-event-row[data-event-type]")
        ).some((eventRow) => !eventRow.classList.contains("is-filtered-out"));
        setElementFilteredOut(container, !hasVisibleEventRow);
      });

    const hasVisibleEvent = Array.from(
      daySection.querySelectorAll(".upcoming-event-row[data-event-type]")
    ).some((eventRow) => !eventRow.classList.contains("is-filtered-out"));
    const emptyMessage = daySection.querySelector(".upcoming-day-empty");
    if (emptyMessage) {
      setElementFilteredOut(emptyMessage, hasVisibleEvent);
    }
  });
}

function initializeUpcomingEventTypeToggles() {
  const toggleButtons = Array.from(
    document.querySelectorAll(".upcoming-event-type-toggle")
  );
  if (!toggleButtons.length) {
    return;
  }

  toggleButtons.forEach((button) => {
    button.addEventListener("click", () => {
      const willEnable = !button.classList.contains("active");
      button.classList.toggle("active", willEnable);
      button.setAttribute("aria-pressed", willEnable ? "true" : "false");
      updateUpcomingEventTypeVisibility();
    });
  });

  updateEventTypeToggleLabels();
  updateUpcomingEventTypeVisibility();
}

initializeUpcomingEventsPager();
initializeUpcomingEventTypeToggles();
