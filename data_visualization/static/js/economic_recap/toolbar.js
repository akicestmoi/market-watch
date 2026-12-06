
function buildEconomicRecapAsOfQueryString(asOfState, comparison) {
  const queryParts = [];
  if (asOfState.year != null) {
    queryParts.push(`as_of_year=${asOfState.year}`);
    if (asOfState.quarter != null) {
      queryParts.push(`as_of_quarter=${asOfState.quarter}`);
    } else if (asOfState.month != null) {
      queryParts.push(`as_of_month=${asOfState.month}`);
    }
  }
  const defaultComparison = getDefaultComparisonForAsOf(
    asOfState.year,
    asOfState.quarter,
    asOfState.month
  );
  if (comparison && comparison !== defaultComparison) {
    queryParts.push(`comparison=${encodeURIComponent(comparison)}`);
  }
  return queryParts.join("&");
}

function syncEconomicRecapAsOfUrl() {
  const params = new URLSearchParams();
  const selectedRegionButton = document.querySelector(
    ".region-btn.active[data-region]"
  );
  const selectedRegion =
    (selectedRegionButton && selectedRegionButton.dataset.region) ||
    economicRecapLocations[0];
  if (selectedRegion) {
    params.set("region", selectedRegion);
  }
  if (economicRecapAsOfState.year != null) {
    params.set("as_of_year", String(economicRecapAsOfState.year));
    if (economicRecapAsOfState.quarter != null) {
      params.set("as_of_quarter", String(economicRecapAsOfState.quarter));
    } else if (economicRecapAsOfState.month != null) {
      params.set("as_of_month", String(economicRecapAsOfState.month));
    }
  }
  const defaultComparison = getDefaultComparisonForAsOf(
    economicRecapAsOfState.year,
    economicRecapAsOfState.quarter,
    economicRecapAsOfState.month
  );
  if (economicRecapComparisonState !== defaultComparison) {
    params.set("comparison", economicRecapComparisonState);
  }
  const openAnalysis = new URLSearchParams(window.location.search).get(
    "open_analysis"
  );
  if (openAnalysis === "quarterly" || openAnalysis === "yearly") {
    params.set("open_analysis", openAnalysis);
  }
  const query = params.toString();
  const nextUrl = query
    ? `${window.location.pathname}?${query}`
    : window.location.pathname;
  window.history.replaceState({}, "", nextUrl);

  document.querySelectorAll(".region-btn[data-region]").forEach((regionLink) => {
    const region = regionLink.dataset.region;
    const asOfQuery = buildEconomicRecapAsOfQueryString(
      economicRecapAsOfState,
      economicRecapComparisonState
    );
    regionLink.href = asOfQuery
      ? `?region=${encodeURIComponent(region)}&${asOfQuery}`
      : `?region=${encodeURIComponent(region)}`;
  });
}

function syncRecapModeOptionsForAsOf() {
  /**
   * Hide MoM under year/quarter As-of; hide QoQ/QoQy under year-only As-of.
   * Rel/Contr keep both QoQ/YoY labels; Comparison owns the horizon when set.
   */
  const yearSelected = economicRecapAsOfState.year != null;
  const quarterSelected = economicRecapAsOfState.quarter != null;
  const monthSelected = economicRecapAsOfState.month != null;
  const hideMom = yearSelected && !monthSelected;
  const hideQoq = yearSelected && !quarterSelected && !monthSelected;

  document.querySelectorAll(".indicator-row").forEach((row) => {
    const select = row.querySelector(".recap-mode-select");
    if (!select) {
      return;
    }
    Array.from(select.options).forEach((option) => {
      if (option.value === MODE_MONTH) {
        option.hidden = hideMom;
        option.disabled = hideMom;
      }
      if (
        option.value === MODE_QUARTER ||
        option.value === MODE_ANNUALIZED_QUARTER
      ) {
        option.hidden = hideQoq;
        option.disabled = hideQoq;
      }
    });
    if (select.selectedOptions[0] && select.selectedOptions[0].disabled) {
      const fallback =
        Array.from(select.options).find((option) => !option.disabled) ||
        select.options[0];
      if (fallback) {
        select.value = fallback.value;
      }
    }
  });
}

function syncEconomicRecapAsOfControls() {
  const yearSelect = document.getElementById("as-of-year");
  const quarterSelect = document.getElementById("as-of-quarter");
  const monthSelect = document.getElementById("as-of-month");
  const latestButton = document.getElementById("as-of-latest");
  const comparisonSelect = document.getElementById("recap-comparison");
  const availability = getAsOfAvailability(economicRecapAsOfState.year);

  if (yearSelect) {
    Array.from(yearSelect.options).forEach((option) => {
      if (!option.value) {
        return;
      }
      const year = Number(option.value);
      option.disabled = !availability.years.has(year);
    });
    yearSelect.value =
      economicRecapAsOfState.year != null
        ? String(economicRecapAsOfState.year)
        : "";
  }

  const yearSelected = economicRecapAsOfState.year != null;

  if (quarterSelect) {
    quarterSelect.disabled = !yearSelected;
    Array.from(quarterSelect.options).forEach((option) => {
      if (!option.value) {
        return;
      }
      const quarter = Number(option.value);
      option.disabled = !yearSelected || !availability.quarters.has(quarter);
    });
    quarterSelect.value =
      economicRecapAsOfState.quarter != null
        ? String(economicRecapAsOfState.quarter)
        : "";
  }

  if (monthSelect) {
    monthSelect.disabled = !yearSelected;
    Array.from(monthSelect.options).forEach((option) => {
      if (!option.value) {
        return;
      }
      const month = Number(option.value);
      option.disabled = !yearSelected || !availability.months.has(month);
    });
    monthSelect.value =
      economicRecapAsOfState.monthDisplay != null
        ? String(economicRecapAsOfState.monthDisplay)
        : "";
  }

  if (latestButton) {
    latestButton.classList.toggle(
      "active",
      economicRecapAsOfState.year == null
    );
  }

  if (comparisonSelect) {
    const yearOnly =
      yearSelected &&
      economicRecapAsOfState.quarter == null &&
      economicRecapAsOfState.month == null;
    Array.from(comparisonSelect.options).forEach((option) => {
      if (option.value === COMPARISON_QUARTER) {
        option.disabled = yearOnly;
      }
    });
    economicRecapComparisonState = normalizeComparisonForAsOf(
      economicRecapComparisonState,
      economicRecapAsOfState.year,
      economicRecapAsOfState.quarter,
      economicRecapAsOfState.month
    );
    comparisonSelect.value = economicRecapComparisonState;
  }

  syncRecapModeOptionsForAsOf();
}

function setEconomicRecapAsOfState({ year, quarter, month, resetComparison }) {
  const nextYear = year == null || year === "" ? null : Number(year);
  let nextQuarter =
    quarter == null || quarter === "" ? null : Number(quarter);
  let nextMonth = month == null || month === "" ? null : Number(month);

  if (nextYear == null) {
    nextQuarter = null;
    nextMonth = null;
  } else if (nextMonth != null) {
    // Month and quarter are mutually exclusive; month wins.
    nextQuarter = null;
  } else if (nextQuarter != null) {
    nextMonth = null;
  }

  economicRecapAsOfState = {
    year: nextYear,
    quarter: nextQuarter,
    month: nextMonth,
    monthDisplay: formatAsOfMonthDisplay(nextYear, nextQuarter, nextMonth),
    endDate: getAsOfEndDate(nextYear, nextQuarter, nextMonth),
  };
  if (resetComparison !== false) {
    economicRecapComparisonState = getDefaultComparisonForAsOf(
      nextYear,
      nextQuarter,
      nextMonth
    );
  } else {
    economicRecapComparisonState = normalizeComparisonForAsOf(
      economicRecapComparisonState,
      nextYear,
      nextQuarter,
      nextMonth
    );
  }
  applyEconomicRecapAsOfFilter();
  syncEconomicRecapAsOfControls();
  syncEconomicRecapAsOfUrl();
  refreshAllIndicatorRows();
}

function setEconomicRecapComparison(comparison) {
  economicRecapComparisonState = normalizeComparisonForAsOf(
    comparison,
    economicRecapAsOfState.year,
    economicRecapAsOfState.quarter,
    economicRecapAsOfState.month
  );
  syncEconomicRecapAsOfControls();
  syncEconomicRecapAsOfUrl();
  refreshAllIndicatorRows();
}

function wireEconomicRecapAsOfToolbar() {
  const yearSelect = document.getElementById("as-of-year");
  const quarterSelect = document.getElementById("as-of-quarter");
  const monthSelect = document.getElementById("as-of-month");
  const latestButton = document.getElementById("as-of-latest");
  const comparisonSelect = document.getElementById("recap-comparison");
  if (!yearSelect || !monthSelect || !latestButton || !quarterSelect) {
    return;
  }

  yearSelect.addEventListener("change", () => {
    const year = yearSelect.value ? Number(yearSelect.value) : null;
    if (year == null) {
      setEconomicRecapAsOfState({ year: null, quarter: null, month: null });
      return;
    }
    // Keep quarter/month only when they still have prints under the new year.
    const availability = getAsOfAvailability(year);
    let quarter = economicRecapAsOfState.quarter;
    let month = economicRecapAsOfState.month;
    if (quarter != null && !availability.quarters.has(quarter)) {
      quarter = null;
    }
    if (month != null && !availability.months.has(month)) {
      month = null;
    }
    setEconomicRecapAsOfState({ year, quarter, month });
  });

  quarterSelect.addEventListener("change", () => {
    if (!economicRecapAsOfState.year) {
      return;
    }
    const quarter = quarterSelect.value ? Number(quarterSelect.value) : null;
    setEconomicRecapAsOfState({
      year: economicRecapAsOfState.year,
      quarter,
      month: null,
    });
  });

  monthSelect.addEventListener("change", () => {
    if (!economicRecapAsOfState.year) {
      return;
    }
    const month = monthSelect.value ? Number(monthSelect.value) : null;
    setEconomicRecapAsOfState({
      year: economicRecapAsOfState.year,
      quarter: null,
      month,
    });
  });

  latestButton.addEventListener("click", () => {
    setEconomicRecapAsOfState({ year: null, quarter: null, month: null });
  });

  if (comparisonSelect) {
    comparisonSelect.addEventListener("change", () => {
      setEconomicRecapComparison(comparisonSelect.value);
    });
  }

  economicRecapComparisonState = normalizeComparisonForAsOf(
    economicRecapComparisonState,
    economicRecapAsOfState.year,
    economicRecapAsOfState.quarter,
    economicRecapAsOfState.month
  );
  syncEconomicRecapAsOfControls();
  syncEconomicRecapAsOfUrl();
}

wireEconomicRecapAsOfToolbar();

const indicatorInfoBubble = document.getElementById("indicator-info-bubble");
const economicRecapTableBody = document.querySelector(
  ".economic-table-scroll tbody"
);
let activeIndicatorInfoBubbleRow = null;
if (indicatorInfoBubble && economicRecapTableBody) {
  economicRecapTableBody.addEventListener("mouseover", (event) => {
    // Methodology bubble only on the Name cell — not value / period / source /
    // category / subcategory (or any other) cells.
    if (!isNameCellTarget(event.target)) {
      if (activeIndicatorInfoBubbleRow) {
        hideIndicatorInfoBubble();
      }
      return;
    }
    const row = event.target.closest("tr.indicator-row");
    if (!row || !economicRecapTableBody.contains(row)) {
      return;
    }
    if (row === activeIndicatorInfoBubbleRow) {
      return;
    }
    const record = getIndicatorBubbleRecord(row);
    if (!record) {
      return;
    }
    activeIndicatorInfoBubbleRow = row;
    indicatorInfoBubble.innerHTML = buildIndicatorInfoBubbleHtml(record, row);
    indicatorInfoBubble.hidden = false;
    indicatorInfoBubble.setAttribute("aria-hidden", "false");
    positionIndicatorInfoBubble(indicatorInfoBubble, event);
  });
  economicRecapTableBody.addEventListener("mousemove", (event) => {
    if (!isNameCellTarget(event.target)) {
      if (activeIndicatorInfoBubbleRow) {
        hideIndicatorInfoBubble();
      }
      return;
    }
    if (indicatorInfoBubble.hidden) {
      return;
    }
    positionIndicatorInfoBubble(indicatorInfoBubble, event);
  });
  economicRecapTableBody.addEventListener("mouseout", (event) => {
    const nameCell = event.target.closest
      ? event.target.closest(".name-cell")
      : null;
    if (!nameCell) {
      return;
    }
    const nextNameCell =
      event.relatedTarget && event.relatedTarget.closest
        ? event.relatedTarget.closest(".name-cell")
        : null;
    if (nextNameCell === nameCell) {
      return;
    }
    const row = nameCell.closest("tr.indicator-row");
    if (row && activeIndicatorInfoBubbleRow === row) {
      hideIndicatorInfoBubble();
    }
  });
}
