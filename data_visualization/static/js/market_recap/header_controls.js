
function submitHeaderDateForm() {
  const form = document.querySelector(".header-date-form");
  if (!form) {
    return;
  }
  if (typeof window.submitFormWithPageLoader === "function") {
    window.submitFormWithPageLoader(form);
  } else {
    form.submit();
  }
}

function initializeLastButton() {
  const lastBtn = document.getElementById("lastBtn");
  if (!lastBtn || !window.defaultReferenceDate) {
    return;
  }
  lastBtn.addEventListener("click", () => {
    const referenceDateInput = document.getElementById("reference_date");
    const previousDateInput = document.getElementById("previous_date");
    if (!referenceDateInput) {
      return;
    }
    if (window.ComparisonPeriod) {
      window.ComparisonPeriod.setSelectedPeriod(
        window.ComparisonPeriod.PERIOD_DAY,
      );
    }
    referenceDateInput.value = window.defaultReferenceDate;
    if (previousDateInput) {
      previousDateInput.value =
        window.defaultPreviousDate ||
        (window.ComparisonPeriod &&
          window.ComparisonPeriod.previousBusinessDayIso &&
          window.ComparisonPeriod.previousBusinessDayIso(
            window.defaultReferenceDate,
          )) ||
        previousDateInput.value;
    }
    submitHeaderDateForm();
  });
}

function initializeComparisonPeriod() {
  if (!window.ComparisonPeriod) {
    return;
  }
  window.ComparisonPeriod.initializeComparisonPeriodSelect({
    formSelector: ".header-date-form",
  });
  window.ComparisonPeriod.initializeRecapDateInputs({
    formSelector: ".header-date-form",
  });
}

function getReportingDate() {
  const referenceDateInput = document.getElementById("reference_date");
  return referenceDateInput ? referenceDateInput.value : "";
}

function getPreviousDate() {
  const previousDateInput = document.getElementById("previous_date");
  return previousDateInput ? previousDateInput.value : "";
}

function isDayComparisonActive() {
  if (!window.ComparisonPeriod || !window.ComparisonPeriod.isDayOverDayComparison) {
    return true;
  }
  return window.ComparisonPeriod.isDayOverDayComparison(
    getReportingDate(),
    getPreviousDate()
  );
}

function setDailyRecapActionsEnabled(enabled) {
  const generateBtn = document.getElementById("generateRecapBtn");
  const openChatBtn = document.getElementById("openChatBtn");
  if (generateBtn) {
    generateBtn.disabled = !enabled;
    generateBtn.title = enabled
      ? ""
      : "Available for day comparisons only";
  }
  if (openChatBtn) {
    openChatBtn.disabled = !enabled;
    openChatBtn.title = enabled
      ? ""
      : "Available for day comparisons only";
  }
}

function getDailyRecapContentEl() {
  return document.getElementById("dailyRecapContent");
}

function getDailyRecapDetailEl() {
  return document.getElementById("dailyRecapDetail");
}

function getDailyRecapEventsEl() {
  return document.getElementById("dailyRecapEvents");
}

function renderDailyRecapUnavailableForComparison() {
  const card = document.getElementById("dailyRecapCard");
  const titleEl = document.getElementById("dailyRecapTitle");
  const contentEl = getDailyRecapContentEl();
  if (card) {
    card.classList.add("is-unavailable");
  }
  if (titleEl) {
    titleEl.textContent = "Daily Market Recap";
  }
  if (contentEl) {
    contentEl.classList.remove("error");
    contentEl.classList.add("unavailable");
    contentEl.style.whiteSpace = "normal";
    contentEl.textContent =
      "The written daily recap covers a single session day. It is only available for daily comparisons.";
  }
  const detailEl = getDailyRecapDetailEl();
  if (detailEl) {
    detailEl.innerHTML = "";
  }
  setRecapExpanded(false);
  setDailyRecapActionsEnabled(false);
}

