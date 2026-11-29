/** Next scheduled print (call date + street estimates). */
function getEarningsUpcomingInformation(company) {
  return company.upcoming || {};
}

/** Latest reported results shown in the Past group. */
function getEarningsCurrentInformation(company) {
  return company.current || {};
}

/** Print before the latest, used for Past change baselines. */
function getEarningsPreviousInformation(company) {
  return company.previous || {};
}

function formatEarningsSpacedNumber(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  const number = Number(value);
  const sign = number < 0 ? "-" : "";
  const [intPart, decPart] = Math.abs(number).toFixed(digits).split(".");
  const spacedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  return `${sign}${spacedInt}.${decPart}`;
}

function formatEarningsWeight(weightPct) {
  if (weightPct === null || weightPct === undefined || Number.isNaN(Number(weightPct))) {
    return "—";
  }
  return `${formatEarningsSpacedNumber(weightPct, 2)}%`;
}

function formatEarningsPeriodLabel(isoDate) {
  if (!isoDate) {
    return "—";
  }
  const periodEnd = new Date(`${isoDate}T00:00:00Z`);
  if (Number.isNaN(periodEnd.getTime())) {
    return "—";
  }
  const quarter = Math.floor(periodEnd.getUTCMonth() / 3) + 1;
  const yearShort = periodEnd.getUTCFullYear() % 100;
  return `${String(yearShort).padStart(2, "0")}Q${quarter}`;
}

function formatEarningsPeriodWindow(previousIsoDate, currentIsoDate) {
  const previousLabel = formatEarningsPeriodLabel(previousIsoDate);
  const currentLabel = formatEarningsPeriodLabel(currentIsoDate);
  if (previousLabel === "—" && currentLabel === "—") {
    return "—";
  }
  if (previousLabel === "—") {
    return currentLabel;
  }
  if (currentLabel === "—") {
    return previousLabel;
  }
  return `${previousLabel} → ${currentLabel}`;
}

function formatEarningsAnnouncement(isoDatetime) {
  if (!isoDatetime) {
    return "—";
  }
  const announcementDate = new Date(isoDatetime);
  if (Number.isNaN(announcementDate.getTime())) {
    return "—";
  }
  return announcementDate.toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

function getEarningsAmountScale(value) {
  let scaled = Math.abs(Number(value));
  let magnitudeIndex = 0;
  while (scaled > 999 && magnitudeIndex < EARNINGS_AMOUNT_MAGNITUDES.length - 1) {
    scaled /= 1000;
    magnitudeIndex += 1;
  }
  return { scaled, magnitudeIndex };
}

function formatEarningsAmount(value, currencySymbol) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  const { scaled, magnitudeIndex } = getEarningsAmountScale(value);
  const signedScaled = Number(value) < 0 ? -scaled : scaled;
  const magnitudeLabel = EARNINGS_AMOUNT_MAGNITUDES[magnitudeIndex];
  const unitLabel = magnitudeLabel
    ? `${magnitudeLabel}${currencySymbol}`
    : currencySymbol;
  return `${formatEarningsSpacedNumber(signedScaled, 2)} ${unitLabel}`;
}

function getEarningsAbsoluteChange(actual, baseline) {
  if (
    actual === null ||
    actual === undefined ||
    baseline === null ||
    baseline === undefined ||
    Number.isNaN(Number(actual)) ||
    Number.isNaN(Number(baseline))
  ) {
    return null;
  }
  return Number(actual) - Number(baseline);
}

function getEarningsPercentChange(actual, baseline) {
  if (
    actual === null ||
    actual === undefined ||
    baseline === null ||
    baseline === undefined ||
    Number.isNaN(Number(actual)) ||
    Number.isNaN(Number(baseline)) ||
    Number(baseline) === 0
  ) {
    return null;
  }
  return ((Number(actual) - Number(baseline)) / Math.abs(Number(baseline))) * 100;
}

function getEarningsChangeClass(changeValue) {
  if (changeValue === null || changeValue === undefined) {
    return "";
  }
  if (changeValue > 0) {
    return "earnings-change-positive";
  }
  if (changeValue < 0) {
    return "earnings-change-negative";
  }
  return "earnings-change-unchanged";
}

function formatEarningsAbsoluteChangeLabel(absoluteChange) {
  if (absoluteChange === null || absoluteChange === undefined) {
    return "—";
  }
  if (absoluteChange === 0) {
    return "0.00";
  }
  const prefix = absoluteChange > 0 ? "+" : "";
  return `${prefix}${formatEarningsSpacedNumber(absoluteChange, 2)}`;
}

function formatEarningsPercentChangeLabel(percentChange) {
  if (percentChange === null || percentChange === undefined) {
    return "—";
  }
  if (percentChange === 0) {
    return "0.00%";
  }
  const prefix = percentChange > 0 ? "+" : "";
  return `${prefix}${formatEarningsSpacedNumber(percentChange, 2)}%`;
}

function formatEarningsChangeParenthesisHtml(changeValue, label) {
  const changeClass = getEarningsChangeClass(changeValue);
  if (!changeClass) {
    return ` <span class="earnings-change">(${label})</span>`;
  }
  return ` <span class="earnings-change ${changeClass}">(${label})</span>`;
}

function formatEarningsEpsExpectedHtml(upcomingInformation, currentInformation) {
  if (
    !upcomingInformation ||
    upcomingInformation.eps_expected === null ||
    upcomingInformation.eps_expected === undefined
  ) {
    return "—";
  }
  const expectedText = formatEarningsSpacedNumber(upcomingInformation.eps_expected, 2);
  const absoluteChange = getEarningsAbsoluteChange(
    upcomingInformation.eps_expected,
    currentInformation ? currentInformation.eps : null,
  );
  return `${expectedText}${formatEarningsChangeParenthesisHtml(
    absoluteChange,
    formatEarningsAbsoluteChangeLabel(absoluteChange),
  )}`;
}

function formatEarningsRevenueExpectedHtml(upcomingInformation, currentInformation, currencySymbol) {
  if (
    !upcomingInformation ||
    upcomingInformation.revenue_expected === null ||
    upcomingInformation.revenue_expected === undefined
  ) {
    return "—";
  }
  const expectedText = formatEarningsAmount(
    upcomingInformation.revenue_expected,
    currencySymbol,
  );
  const percentChange = getEarningsPercentChange(
    upcomingInformation.revenue_expected,
    currentInformation ? currentInformation.revenue : null,
  );
  return `${expectedText}${formatEarningsChangeParenthesisHtml(
    percentChange,
    formatEarningsPercentChangeLabel(percentChange),
  )}`;
}

function formatEarningsActExpChangeHtml(
  actualText,
  expectedText,
  changeValue,
  changeLabel,
) {
  return `${actualText} / ${expectedText}${formatEarningsChangeParenthesisHtml(
    changeValue,
    changeLabel,
  )}`;
}

function formatEarningsEpsActExpHtml(actualInformation) {
  const actualValue = actualInformation ? actualInformation.eps : null;
  const expectedValue = actualInformation ? actualInformation.eps_expected : null;
  if (
    (actualValue === null || actualValue === undefined) &&
    (expectedValue === null || expectedValue === undefined)
  ) {
    return "—";
  }
  const actual =
    actualValue === null || actualValue === undefined
      ? "—"
      : formatEarningsSpacedNumber(actualValue, 2);
  const expected =
    expectedValue === null || expectedValue === undefined
      ? "—"
      : formatEarningsSpacedNumber(expectedValue, 2);
  const absoluteChange = getEarningsAbsoluteChange(actualValue, expectedValue);
  return formatEarningsActExpChangeHtml(
    actual,
    expected,
    absoluteChange,
    formatEarningsAbsoluteChangeLabel(absoluteChange),
  );
}

function formatEarningsRevenueActExpChangeHtml(actualInformation, currencySymbol) {
  const actualValue = actualInformation ? actualInformation.revenue : null;
  const expectedValue = actualInformation ? actualInformation.revenue_expected : null;
  if (
    (actualValue === null || actualValue === undefined) &&
    (expectedValue === null || expectedValue === undefined)
  ) {
    return "—";
  }
  const percentChange = getEarningsPercentChange(actualValue, expectedValue);
  return formatEarningsActExpChangeHtml(
    formatEarningsAmount(actualValue, currencySymbol),
    formatEarningsAmount(expectedValue, currencySymbol),
    percentChange,
    formatEarningsPercentChangeLabel(percentChange),
  );
}

function formatEarningsAmountActChangeHtml(actual, prior, currencySymbol) {
  const percentChange = getEarningsPercentChange(actual, prior);
  return `${formatEarningsAmount(actual, currencySymbol)}${formatEarningsChangeParenthesisHtml(
    percentChange,
    formatEarningsPercentChangeLabel(percentChange),
  )}`;
}

function getEarningsSortValue(company, columnKey) {
  const upcomingInformation = getEarningsUpcomingInformation(company);
  const currentInformation = getEarningsCurrentInformation(company);
  const previousInformation = getEarningsPreviousInformation(company);
  switch (columnKey) {
  case "company":
    return company.company || "";
  case "weight_pct":
    return company.weight_pct;
  case "next_call":
    return upcomingInformation.announcement_datetime || "";
  case "next_eps_expected":
    return upcomingInformation.eps_expected;
  case "next_revenue_expected":
    return upcomingInformation.revenue_expected;
  case "past_period":
    return (
      currentInformation.reporting_period_end ||
      previousInformation.reporting_period_end ||
      ""
    );
  case "past_eps":
    return currentInformation.eps != null
      ? currentInformation.eps
      : currentInformation.eps_expected;
  case "past_revenue":
    return currentInformation.revenue;
  case "past_operating_income":
    return currentInformation.operating_income;
  case "past_gross_profit":
    return currentInformation.gross_profit;
  case "past_ebitda":
    return currentInformation.ebitda;
  default:
    return null;
  }
}

function compareEarningsSortValues(leftValue, rightValue, columnType, direction) {
  const leftMissing = leftValue === null || leftValue === undefined || leftValue === "";
  const rightMissing =
    rightValue === null || rightValue === undefined || rightValue === "";
  if (leftMissing && rightMissing) {
    return 0;
  }
  if (leftMissing) {
    return 1;
  }
  if (rightMissing) {
    return -1;
  }
  let comparison = 0;
  if (columnType === "number") {
    comparison = Number(leftValue) - Number(rightValue);
  } else if (columnType === "date") {
    comparison = String(leftValue).localeCompare(String(rightValue));
  } else {
    comparison = String(leftValue).localeCompare(String(rightValue), undefined, {
      sensitivity: "base",
    });
  }
  return direction === "desc" ? -comparison : comparison;
}

function sortEarningsCompanies(companies, columnKey, direction) {
  const column = EARNINGS_TABLE_COLUMNS.find((entry) => entry.key === columnKey);
  const columnType = column ? column.type : "string";
  return [...companies].sort((leftCompany, rightCompany) =>
    compareEarningsSortValues(
      getEarningsSortValue(leftCompany, columnKey),
      getEarningsSortValue(rightCompany, columnKey),
      columnType,
      direction,
    ),
  );
}

function renderEarningsTableBody(tbody, companies, currencySymbol) {
  tbody.replaceChildren();
  companies.forEach((company) => {
    const upcomingInformation = getEarningsUpcomingInformation(company);
    const currentInformation = getEarningsCurrentInformation(company);
    const previousInformation = getEarningsPreviousInformation(company);
    const row = document.createElement("tr");
    const cells = [
      { html: company.company, className: "", isHtml: false },
      { html: formatEarningsWeight(company.weight_pct), className: "", isHtml: false },
      {
        html: formatEarningsAnnouncement(upcomingInformation.announcement_datetime),
        className: "sector-analysis-earnings-group-start",
        isHtml: false,
      },
      {
        html: formatEarningsEpsExpectedHtml(upcomingInformation, currentInformation),
        className: "",
        isHtml: true,
      },
      {
        html: formatEarningsRevenueExpectedHtml(
          upcomingInformation,
          currentInformation,
          currencySymbol,
        ),
        className: "",
        isHtml: true,
      },
      {
        html: formatEarningsPeriodWindow(
          previousInformation.reporting_period_end,
          currentInformation.reporting_period_end,
        ),
        className: "sector-analysis-earnings-group-start",
        isHtml: false,
      },
      {
        html: formatEarningsEpsActExpHtml(currentInformation),
        className: "",
        isHtml: true,
      },
      {
        html: formatEarningsRevenueActExpChangeHtml(currentInformation, currencySymbol),
        className: "",
        isHtml: true,
      },
      {
        html: formatEarningsAmountActChangeHtml(
          currentInformation.operating_income,
          previousInformation.operating_income,
          currencySymbol,
        ),
        className: "",
        isHtml: true,
      },
      {
        html: formatEarningsAmountActChangeHtml(
          currentInformation.gross_profit,
          previousInformation.gross_profit,
          currencySymbol,
        ),
        className: "",
        isHtml: true,
      },
      {
        html: formatEarningsAmountActChangeHtml(
          currentInformation.ebitda,
          previousInformation.ebitda,
          currencySymbol,
        ),
        className: "",
        isHtml: true,
      },
    ];
    cells.forEach((cell) => {
      const tableCell = document.createElement("td");
      if (cell.className) {
        tableCell.className = cell.className;
      }
      if (cell.isHtml) {
        tableCell.innerHTML = cell.html;
      } else {
        tableCell.textContent = cell.html;
      }
      row.appendChild(tableCell);
    });
    tbody.appendChild(row);
  });
}

function updateEarningsSortHeaders(headerCells, sortKey, sortDirection) {
  headerCells.forEach((headerCell) => {
    const columnKey = headerCell.dataset.sortKey;
    headerCell.classList.remove("is-sorted-asc", "is-sorted-desc");
    headerCell.setAttribute("aria-sort", "none");
    if (columnKey !== sortKey) {
      return;
    }
    headerCell.classList.add(
      sortDirection === "asc" ? "is-sorted-asc" : "is-sorted-desc",
    );
    headerCell.setAttribute(
      "aria-sort",
      sortDirection === "asc" ? "ascending" : "descending",
    );
  });
}

function createEarningsSortableHeader(column, onSort, extraClassName = "") {
  const headerCell = document.createElement("th");
  headerCell.dataset.sortKey = column.key;
  headerCell.scope = "col";
  headerCell.tabIndex = 0;
  headerCell.className = ["sector-analysis-earnings-sortable", extraClassName]
    .filter(Boolean)
    .join(" ");
  headerCell.innerHTML = `<span>${column.label}</span><span class="sector-analysis-earnings-sort-indicator" aria-hidden="true"></span>`;
  headerCell.addEventListener("click", () => onSort(column.key));
  headerCell.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " ") {
      return;
    }
    event.preventDefault();
    headerCell.click();
  });
  return headerCell;
}

function getEarningsVisibleCompanies(companies, isExpanded) {
  if (isExpanded || companies.length <= EARNINGS_COLLAPSED_VISIBLE_COUNT) {
    return companies;
  }
  return companies.slice(0, EARNINGS_COLLAPSED_VISIBLE_COUNT);
}

function createEarningsCard(pageData) {
  const card = document.createElement("article");
  card.className = "sector-analysis-card sector-analysis-earnings-card";
  const heading = document.createElement("h2");
  heading.textContent = "Earnings Table";
  card.appendChild(heading);
  const note = document.createElement("p");
  note.className = "sector-analysis-earnings-note";
  note.textContent =
    "Independent of Target Date — As of / date selection above does not change this earnings view. " +
    "In Past cells, the number after “/” is the expectation and the number in parentheses is the change.";
  card.appendChild(note);

  const companies = pageData.earnings_card || [];
  if (companies.length === 0) {
    const empty = document.createElement("p");
    empty.className = "sector-analysis-empty";
    empty.textContent =
      "No earnings watchlist rows yet. Run earnings ingest or refresh.";
    card.appendChild(empty);
    return card;
  }

  const currencySymbol = EARNINGS_CURRENCY_BY_LOCATION[pageData.location] || "$";
  let sortKey = "next_call";
  let sortDirection = "asc";
  let isExpanded = false;
  let sortedCompanies = sortEarningsCompanies(companies, sortKey, sortDirection);

  const tableWrap = document.createElement("div");
  tableWrap.className = "sector-analysis-earnings-table-wrap";
  const table = document.createElement("table");
  table.className = "sector-analysis-earnings-table";
  const thead = document.createElement("thead");

  const groupRow = document.createElement("tr");
  const identityGroup = document.createElement("th");
  identityGroup.colSpan = EARNINGS_IDENTITY_COLUMNS.length;
  identityGroup.scope = "colgroup";
  identityGroup.className =
    "sector-analysis-earnings-group-header sector-analysis-earnings-group-company";
  identityGroup.textContent = "Company";
  const upcomingGroup = document.createElement("th");
  upcomingGroup.colSpan = EARNINGS_UPCOMING_COLUMNS.length;
  upcomingGroup.scope = "colgroup";
  upcomingGroup.className =
    "sector-analysis-earnings-group-header sector-analysis-earnings-group-upcoming sector-analysis-earnings-group-start";
  upcomingGroup.textContent = "Upcoming";
  const pastGroup = document.createElement("th");
  pastGroup.colSpan = EARNINGS_PAST_COLUMNS.length;
  pastGroup.scope = "colgroup";
  pastGroup.className =
    "sector-analysis-earnings-group-header sector-analysis-earnings-group-past sector-analysis-earnings-group-start";
  pastGroup.textContent = "Past";
  groupRow.appendChild(identityGroup);
  groupRow.appendChild(upcomingGroup);
  groupRow.appendChild(pastGroup);

  const headerRow = document.createElement("tr");
  const headerCells = [];
  const tbody = document.createElement("tbody");
  const refreshEarningsTableBody = () => {
    renderEarningsTableBody(
      tbody,
      getEarningsVisibleCompanies(sortedCompanies, isExpanded),
      currencySymbol,
    );
    card.setAttribute(
      "aria-expanded",
      sortedCompanies.length <= EARNINGS_COLLAPSED_VISIBLE_COUNT || isExpanded
        ? "true"
        : "false",
    );
  };
  const onSort = (columnKey) => {
    if (sortKey === columnKey) {
      sortDirection = sortDirection === "asc" ? "desc" : "asc";
    } else {
      sortKey = columnKey;
      sortDirection = "asc";
    }
    sortedCompanies = sortEarningsCompanies(companies, sortKey, sortDirection);
    updateEarningsSortHeaders(headerCells, sortKey, sortDirection);
    refreshEarningsTableBody();
  };
  const appendSortableColumns = (columns, groupStartKey) => {
    columns.forEach((column) => {
      const extraClassName =
        column.key === groupStartKey ? "sector-analysis-earnings-group-start" : "";
      const headerCell = createEarningsSortableHeader(
        column,
        onSort,
        extraClassName,
      );
      headerCells.push(headerCell);
      headerRow.appendChild(headerCell);
    });
  };
  appendSortableColumns(EARNINGS_IDENTITY_COLUMNS, "");
  appendSortableColumns(EARNINGS_UPCOMING_COLUMNS, "next_call");
  appendSortableColumns(EARNINGS_PAST_COLUMNS, "past_period");

  thead.appendChild(groupRow);
  thead.appendChild(headerRow);
  table.appendChild(thead);
  table.appendChild(tbody);
  tableWrap.appendChild(table);
  card.appendChild(tableWrap);

  // Same pattern as daily recap: click anywhere on the card toggles expand,
  // except sortable column headers (and only when there are rows to reveal).
  card.addEventListener("click", (event) => {
    if (sortedCompanies.length <= EARNINGS_COLLAPSED_VISIBLE_COUNT) {
      return;
    }
    if (event.target.closest(".sector-analysis-earnings-sortable")) {
      return;
    }
    isExpanded = !isExpanded;
    refreshEarningsTableBody();
  });

  updateEarningsSortHeaders(headerCells, sortKey, sortDirection);
  refreshEarningsTableBody();
  return card;
}
