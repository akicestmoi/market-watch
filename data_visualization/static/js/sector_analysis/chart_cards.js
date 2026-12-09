function renderWeightReturnPie(canvas, slices, onSliceClick, highlightName) {
  const chart = new Chart(canvas.getContext("2d"), {
    type: "doughnut",
    data: {
      labels: slices.map((slice) => slice.name),
      datasets: [
        {
          data: slices.map((slice) => slice.weight),
          backgroundColor: slices.map((slice) => getReturnColor(slice.daily_return)),
          borderWidth: highlightName
            ? getSectorPieBorderWidths(slices, highlightName)
            : 1,
          borderColor: highlightName
            ? getSectorPieBorderColors(slices)
            : "#0f172a",
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      resizeDelay: 50,
      // Padding sized from full names so callouts stay on-canvas.
      radius: "100%",
      layout: {
        padding: computePieCalloutPadding(
          canvas.getContext("2d"),
          slices.map((slice) => slice.name),
        ),
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label(context) {
              const slice = chart._sectorAnalysisSlices[context.dataIndex];
              if (!slice) {
                return context.label || "";
              }
              return [
                `${slice.name}`,
                `Weight: ${slice.weight.toFixed(2)}%`,
                `Return: ${slice.daily_return.toFixed(2)}%`,
                `Contribution: ${slice.contribution.toFixed(2)} pp`,
              ];
            },
          },
        },
      },
      onHover(event, elements) {
        const target = event.native && event.native.target;
        if (target) {
          target.style.cursor = elements.length ? "pointer" : "default";
        }
      },
      onClick(_event, elements) {
        if (!onSliceClick || elements.length === 0) {
          return;
        }
        // Chart.js reports the clicked slice index in elements[0].
        const slice = chart._sectorAnalysisSlices[elements[0].index];
        if (slice) {
          onSliceClick(slice.name);
        }
      },
    },
    plugins: [sectorPieSliceLabelsPlugin],
  });
  chart._sectorAnalysisSlices = slices;
  chartInstances.push(chart);
  return chart;
}

function createChartCard(title, canvasId) {
  const card = document.createElement("article");
  card.className = "sector-analysis-card";
  const header = document.createElement("div");
  header.className = "sector-analysis-chart-header";
  const heading = document.createElement("h2");
  heading.textContent = title;
  header.appendChild(heading);
  const wrap = document.createElement("div");
  wrap.className = "sector-analysis-chart-wrap";
  const canvas = document.createElement("canvas");
  canvas.id = canvasId;
  wrap.appendChild(canvas);
  card.appendChild(header);
  card.appendChild(wrap);
  return { card, canvas, heading, wrap, header };
}

function formatLineMultiselectButtonLabel(seriesNames, emptyLabel, pluralNoun) {
  if (seriesNames.length === 0) {
    return emptyLabel;
  }
  if (seriesNames.length === 1) {
    return seriesNames[0];
  }
  return `${seriesNames.length} ${pluralNoun} selected`;
}

function formatSectorLineMultiselectButtonLabel(sectorNames) {
  return formatLineMultiselectButtonLabel(
    sectorNames,
    "Select sectors…",
    "sectors",
  );
}

function formatStrategyLineMultiselectButtonLabel(strategyNames) {
  return formatLineMultiselectButtonLabel(
    strategyNames,
    "Select strategies…",
    "strategies",
  );
}

function syncLineMultiselectCheckboxes(root, seriesNames) {
  const selected = new Set(seriesNames);
  root.querySelectorAll(".multiselect-checkbox-item input").forEach((checkbox) => {
    checkbox.checked = selected.has(checkbox.value);
  });
}

function syncLineMultiselectUi(root, seriesNames, formatLabel) {
  if (!root) {
    return;
  }
  const button = root.querySelector(".multiselect-dropdown-button");
  if (button) {
    button.textContent = formatLabel(seriesNames);
  }
  syncLineMultiselectCheckboxes(root, seriesNames);
}

function selectLineChartSector(sectorName) {
  pendingLineSectorNames = [sectorName];
  refreshHistoricalLineChart([sectorName]);
  syncLineMultiselectUi(
    lineMultiselectRoot,
    [sectorName],
    formatSectorLineMultiselectButtonLabel,
  );
}

function selectStrategyLineChart(strategyName) {
  pendingLineStrategyNames = [strategyName];
  refreshStrategyHistoricalLineChart([strategyName]);
  syncLineMultiselectUi(
    strategyLineMultiselectRoot,
    [strategyName],
    formatStrategyLineMultiselectButtonLabel,
  );
}

function createLineSeriesMultiselect({
  seriesNames,
  defaultSelectedNames,
  checkboxIdPrefix,
  getSelectedNames,
  setPendingNames,
  getPendingNames,
  onApply,
  formatLabel,
}) {
  // Same markup / classes as economic_charts multiselect controls.
  const wrapper = document.createElement("div");
  wrapper.className = "multiselect-dropdown-wrapper";

  const button = document.createElement("button");
  button.type = "button";
  button.className = "multiselect-dropdown-button";
  button.textContent = formatLabel(defaultSelectedNames);

  const dropdown = document.createElement("div");
  dropdown.className = "multiselect-dropdown-content";
  dropdown.style.display = "none";

  const actions = document.createElement("div");
  actions.className = "multiselect-action-buttons";
  const selectAllBtn = document.createElement("button");
  selectAllBtn.type = "button";
  selectAllBtn.className = "multiselect-action-btn";
  selectAllBtn.textContent = "Select All";
  const unselectAllBtn = document.createElement("button");
  unselectAllBtn.type = "button";
  unselectAllBtn.className = "multiselect-action-btn";
  unselectAllBtn.textContent = "Unselect All";
  actions.appendChild(selectAllBtn);
  actions.appendChild(unselectAllBtn);
  dropdown.appendChild(actions);

  const options = document.createElement("div");
  options.className = "multiselect-checkbox-list";
  seriesNames.forEach((seriesName, index) => {
    const option = document.createElement("div");
    option.className = "multiselect-checkbox-item";
    const checkboxId = `${checkboxIdPrefix}-${index}`;
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.id = checkboxId;
    checkbox.value = seriesName;
    checkbox.checked = defaultSelectedNames.includes(seriesName);
    const label = document.createElement("label");
    label.htmlFor = checkboxId;
    label.textContent = seriesName;
    option.appendChild(checkbox);
    option.appendChild(label);
    options.appendChild(option);
  });
  dropdown.appendChild(options);

  const validation = document.createElement("div");
  validation.className = "multiselect-validation-buttons";
  const applyBtn = document.createElement("button");
  applyBtn.type = "button";
  applyBtn.className = "multiselect-apply-btn";
  applyBtn.textContent = "Apply";
  const cancelBtn = document.createElement("button");
  cancelBtn.type = "button";
  cancelBtn.className = "multiselect-cancel-btn";
  cancelBtn.textContent = "Cancel";
  validation.appendChild(applyBtn);
  validation.appendChild(cancelBtn);
  dropdown.appendChild(validation);

  function closeDropdown() {
    dropdown.style.display = "none";
    button.classList.remove("active");
  }

  function openDropdown() {
    setPendingNames([...getSelectedNames()]);
    syncLineMultiselectCheckboxes(wrapper, getPendingNames());
    dropdown.style.display = "block";
    button.classList.add("active");
  }

  button.addEventListener("click", (event) => {
    event.stopPropagation();
    if (dropdown.style.display === "block") {
      closeDropdown();
    } else {
      openDropdown();
    }
  });

  selectAllBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    setPendingNames([...seriesNames]);
    syncLineMultiselectCheckboxes(wrapper, getPendingNames());
  });

  unselectAllBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    setPendingNames([]);
    syncLineMultiselectCheckboxes(wrapper, getPendingNames());
  });

  options.addEventListener("change", () => {
    setPendingNames(
      Array.from(options.querySelectorAll("input:checked")).map(
        (checkbox) => checkbox.value,
      ),
    );
  });

  applyBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    onApply(getPendingNames());
    button.textContent = formatLabel(getSelectedNames());
    closeDropdown();
  });

  cancelBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    closeDropdown();
  });

  document.addEventListener("click", (event) => {
    if (!wrapper.contains(event.target)) {
      closeDropdown();
    }
  });

  wrapper.appendChild(button);
  wrapper.appendChild(dropdown);
  return wrapper;
}

function createLineSectorMultiselect(sectorNames, defaultSelectedNames) {
  return createLineSeriesMultiselect({
    seriesNames: sectorNames,
    defaultSelectedNames,
    checkboxIdPrefix: "sector-line-multiselect",
    getSelectedNames: () => selectedLineSectorNames,
    setPendingNames: (names) => {
      pendingLineSectorNames = names;
    },
    getPendingNames: () => pendingLineSectorNames,
    onApply: (names) => {
      refreshHistoricalLineChart(names);
    },
    formatLabel: formatSectorLineMultiselectButtonLabel,
  });
}

function createLineStrategyMultiselect(strategyNames, defaultSelectedNames) {
  return createLineSeriesMultiselect({
    seriesNames: strategyNames,
    defaultSelectedNames,
    checkboxIdPrefix: "strategy-line-multiselect",
    getSelectedNames: () => selectedLineStrategyNames,
    setPendingNames: (names) => {
      pendingLineStrategyNames = names;
    },
    getPendingNames: () => pendingLineStrategyNames,
    onApply: (names) => {
      refreshStrategyHistoricalLineChart(names);
    },
    formatLabel: formatStrategyLineMultiselectButtonLabel,
  });
}

function createHeaderControlsRow(...children) {
  const row = document.createElement("div");
  row.className = "sector-analysis-header-controls";
  children.forEach((child) => {
    if (child) {
      row.appendChild(child);
    }
  });
  return row;
}

function createLineChartCard(title, canvasId, sectorNames, defaultSelectedNames) {
  const cardParts = createChartCard(title, canvasId);
  const multiselect = createLineSectorMultiselect(sectorNames, defaultSelectedNames);
  lineMultiselectRoot = multiselect;
  const periodControls = createPeriodControls(
    historicalLinePeriod,
    historicalLineCustomStart,
    ({ period, customStart }) => {
      historicalLinePeriod = period;
      historicalLineCustomStart = customStart;
      refreshHistoricalLineChart();
    },
  );
  cardParts.header.appendChild(
    createHeaderControlsRow(
      createLabeledControl("Sectors", multiselect),
      periodControls.controls,
    ),
  );
  return { ...cardParts, multiselect, periodControls };
}

function createStrategyLineChartCard(
  title,
  canvasId,
  strategyNames,
  defaultSelectedNames,
) {
  const cardParts = createChartCard(title, canvasId);
  const multiselect = createLineStrategyMultiselect(
    strategyNames,
    defaultSelectedNames,
  );
  strategyLineMultiselectRoot = multiselect;
  const periodControls = createPeriodControls(
    strategyHistoricalLinePeriod,
    strategyHistoricalLineCustomStart,
    ({ period, customStart }) => {
      strategyHistoricalLinePeriod = period;
      strategyHistoricalLineCustomStart = customStart;
      refreshStrategyHistoricalLineChart();
    },
  );
  cardParts.header.appendChild(
    createHeaderControlsRow(
      createLabeledControl("Strategies", multiselect),
      periodControls.controls,
    ),
  );
  return { ...cardParts, multiselect, periodControls };
}

function createPerformersBarCard() {
  const cardParts = createChartCard(
    "Top 3 Best / Worst Sectors",
    "performers-bar",
  );
  const periodControls = createPeriodControls(
    performersBarPeriod,
    performersBarCustomStart,
    ({ period, customStart }) => {
      performersBarPeriod = period;
      performersBarCustomStart = customStart;
      refreshPerformersBarChart();
    },
  );
  cardParts.header.appendChild(createHeaderControlsRow(periodControls.controls));
  return { ...cardParts, periodControls };
}

function createPerformersHistoryCard() {
  const cardParts = createChartCard(
    "Best / Worst Performers Trend",
    "performers-history-line",
  );
  const modeSelect = document.createElement("select");
  modeSelect.className = "sector-analysis-chart-select";
  modeSelect.setAttribute("aria-label", "Mode");
  [
    { value: "best", label: "Best" },
    { value: "worst", label: "Worst" },
  ].forEach((option) => {
    const optionNode = document.createElement("option");
    optionNode.value = option.value;
    optionNode.textContent = option.label;
    modeSelect.appendChild(optionNode);
  });
  modeSelect.value = performersHistoryMode;
  modeSelect.addEventListener("change", () => {
    refreshPerformersHistoryChart(modeSelect.value);
  });
  const periodControls = createPeriodControls(
    performersHistoryPeriod,
    performersHistoryCustomStart,
    ({ period, customStart }) => {
      performersHistoryPeriod = period;
      performersHistoryCustomStart = customStart;
      refreshPerformersHistoryChart();
    },
  );
  cardParts.header.appendChild(
    createHeaderControlsRow(
      createLabeledControl("Mode", modeSelect),
      periodControls.controls,
    ),
  );
  return { ...cardParts, modeSelect, periodControls };
}

const EARNINGS_CURRENCY_BY_LOCATION = {
  US: "$",
  FR: "€",
  JP: "¥",
};

const EARNINGS_AMOUNT_MAGNITUDES = ["", "k", "m", "b", "t"];
const EARNINGS_COLLAPSED_VISIBLE_COUNT = 3;

const EARNINGS_IDENTITY_COLUMNS = [
  { key: "company", label: "Name", type: "string" },
  { key: "weight_pct", label: "Weight", type: "number" },
];

const EARNINGS_UPCOMING_COLUMNS = [
  { key: "next_call", label: "Next Call", type: "date" },
  { key: "next_eps_expected", label: "Exp. EPS", type: "number" },
  { key: "next_revenue_expected", label: "Exp. Revenue", type: "number" },
];

const EARNINGS_PAST_COLUMNS = [
  { key: "past_period", label: "Period", type: "date" },
  { key: "past_eps", label: "EPS", type: "number" },
  { key: "past_revenue", label: "Revenue", type: "number" },
  { key: "past_operating_income", label: "Op. Income", type: "number" },
  { key: "past_gross_profit", label: "Gross Profit", type: "number" },
  { key: "past_ebitda", label: "EBITDA", type: "number" },
];

const EARNINGS_TABLE_COLUMNS = [
  ...EARNINGS_IDENTITY_COLUMNS,
  ...EARNINGS_UPCOMING_COLUMNS,
  ...EARNINGS_PAST_COLUMNS,
];

