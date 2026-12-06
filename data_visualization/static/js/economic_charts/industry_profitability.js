
function getIndustryProfitabilityState(panel) {
  const panelId = panel.panel_id;
  const existingState = industryProfitabilityStateByPanel[panelId];
  if (
    existingState &&
    Object.prototype.hasOwnProperty.call(existingState, "asOfYear") &&
    Object.prototype.hasOwnProperty.call(existingState, "rankBy")
  ) {
    return existingState;
  }
  const availableYears = Array.isArray(panel.available_years)
    ? panel.available_years
    : [];
  // Available years are newest-first, so index 0 is the latest as-of year.
  const defaultYear =
    typeof panel.as_of_year === "number"
      ? panel.as_of_year
      : availableYears.length > 0
        ? availableYears[0]
        : null;
  const defaultRankBy =
    typeof panel.rank_by === "string" && panel.rank_by
      ? panel.rank_by
      : "turnover";
  industryProfitabilityStateByPanel[panelId] = {
    asOfYear: defaultYear,
    rankBy: defaultRankBy,
    lineTopN:
      typeof panel.line_top_n === "number" && panel.line_top_n > 0
        ? panel.line_top_n
        : 5,
    barTopN:
      typeof panel.bar_top_n === "number" && panel.bar_top_n > 0
        ? panel.bar_top_n
        : 20,
  };
  return industryProfitabilityStateByPanel[panelId];
}

function getIndustryValueAxisLabel(panel, rankBy) {
  if (rankBy === "margin") {
    return "%";
  }
  return panel.value_axis_label || "m";
}

function getIndustryMetricLabel(rankBy) {
  if (rankBy === "gva") {
    return "GVA";
  }
  if (rankBy === "margin") {
    return "Margin";
  }
  if (rankBy === "operating_profit") {
    return "Operating Profit";
  }
  return "Turnover";
}

function getIndustryChartTitles(rankBy) {
  const metricLabel = getIndustryMetricLabel(rankBy);
  return {
    cardTitle: `Industry ${metricLabel}`,
    lineTitle: "Trend",
    barTitle: "Ranking",
  };
}

function getIndustryObservationsForRankBy(panel, rankBy) {
  if (
    rankBy === "gva" &&
    Array.isArray(panel.contribution_observations) &&
    panel.contribution_observations.length > 0
  ) {
    return panel.contribution_observations;
  }
  return Array.isArray(panel.observations) ? panel.observations : [];
}

function getIndustryMetricValue(observation, rankBy) {
  const metricValue = observation[rankBy];
  return typeof metricValue === "number" ? metricValue : null;
}

function listRankedIndustryLabelsForYear(observations, asOfYear, rankBy) {
  const ranked = [];
  observations.forEach((observation) => {
    if (observation.year !== asOfYear) {
      return;
    }
    const metricValue = getIndustryMetricValue(observation, rankBy);
    if (metricValue === null) {
      return;
    }
    ranked.push({
      metricValue,
      industryLabel: observation.industry_label,
    });
  });
  ranked.sort((left, right) => right.metricValue - left.metricValue);
  return ranked.map((entry) => entry.industryLabel);
}

function listTopIndustryLabelsForYear(observations, asOfYear, topN, rankBy) {
  return listRankedIndustryLabelsForYear(observations, asOfYear, rankBy).slice(
    0,
    topN
  );
}

function getIndustryLatestYear(panel) {
  const availableYears = Array.isArray(panel.available_years)
    ? panel.available_years
    : [];
  // Available years are newest-first, so index 0 is the latest year.
  if (availableYears.length > 0) {
    return availableYears[0];
  }
  return typeof panel.as_of_year === "number" ? panel.as_of_year : null;
}

function listIndustryColorRankLabels(panel, state) {
  const observations = getIndustryObservationsForRankBy(panel, state.rankBy);
  const latestYear = getIndustryLatestYear(panel);
  // Ranking as-of year is canonical for colours; append trend-only labels after.
  const barRankedLabels = listRankedIndustryLabelsForYear(
    observations,
    state.asOfYear,
    state.rankBy
  );
  const lineRankedLabels =
    latestYear === null
      ? []
      : listRankedIndustryLabelsForYear(observations, latestYear, state.rankBy);
  const mergedLabels = [...barRankedLabels];
  lineRankedLabels.forEach((industryLabel) => {
    if (!mergedLabels.includes(industryLabel)) {
      mergedLabels.push(industryLabel);
    }
  });
  return mergedLabels;
}

function buildIndustryColorByLabel(panel, state) {
  return buildColorByRankedLabel(listIndustryColorRankLabels(panel, state));
}

function listDisplayedIndustryLabels(panel, state) {
  const observations = getIndustryObservationsForRankBy(panel, state.rankBy);
  const latestYear = getIndustryLatestYear(panel);
  const lineLabels =
    latestYear === null
      ? []
      : listTopIndustryLabelsForYear(
        observations,
        latestYear,
        state.lineTopN,
        state.rankBy
      );
  const barLabels = listTopIndustryLabelsForYear(
    observations,
    state.asOfYear,
    state.barTopN,
    state.rankBy
  );
  const displayedLabelSet = new Set([...lineLabels, ...barLabels]);
  return listIndustryColorRankLabels(panel, state).filter((industryLabel) =>
    displayedLabelSet.has(industryLabel)
  );
}

const INDUSTRY_LINE_HISTORY_YEARS_BY_PERIOD_WINDOW = {
  "1Y": 1,
  "3Y": 3,
  "5Y": 5,
  "10Y": 10,
  Max: null,
};

function getIndustryLineHistoryStartYear(latestYear) {
  const periodWindow = selectedValues.period_window || "10Y";
  const historyYears = Object.prototype.hasOwnProperty.call(
    INDUSTRY_LINE_HISTORY_YEARS_BY_PERIOD_WINDOW,
    periodWindow
  )
    ? INDUSTRY_LINE_HISTORY_YEARS_BY_PERIOD_WINDOW[periodWindow]
    : 10;
  if (historyYears === null) {
    return null;
  }
  // Same cutoff rule as economic chart period windows: keep years >= latest - N.
  return latestYear - historyYears;
}

function buildIndustryProfitabilityLineData(panel, lineTopN, rankBy) {
  const observations = getIndustryObservationsForRankBy(panel, rankBy);
  const latestYear = getIndustryLatestYear(panel);
  if (latestYear === null) {
    return [];
  }
  // Trend always ranks and ends on the latest available year (as-of is ranking-only).
  const topLabels = listTopIndustryLabelsForYear(
    observations,
    latestYear,
    lineTopN,
    rankBy
  );
  if (topLabels.length === 0) {
    return [];
  }
  const topLabelSet = new Set(topLabels);
  const historyStartYear = getIndustryLineHistoryStartYear(latestYear);
  const unitLabel = getIndustryValueAxisLabel(panel, rankBy);
  const lineData = [];
  observations.forEach((observation) => {
    if (!topLabelSet.has(observation.industry_label)) {
      return;
    }
    if (observation.year > latestYear) {
      return;
    }
    if (historyStartYear !== null && observation.year < historyStartYear) {
      return;
    }
    const metricValue = getIndustryMetricValue(observation, rankBy);
    if (metricValue === null) {
      return;
    }
    lineData.push({
      period: String(observation.year),
      data_value: metricValue,
      indicator_name: observation.industry_label,
      unit_label: unitLabel,
    });
  });
  lineData.sort((left, right) => {
    if (left.period === right.period) {
      return right.indicator_name.localeCompare(left.indicator_name);
    }
    return right.period.localeCompare(left.period);
  });
  return lineData;
}

function buildIndustryProfitabilityBarData(panel, asOfYear, barTopN, rankBy) {
  const observations = getIndustryObservationsForRankBy(panel, rankBy);
  const topLabels = listTopIndustryLabelsForYear(
    observations,
    asOfYear,
    barTopN,
    rankBy
  );
  const metricByLabel = {};
  observations.forEach((observation) => {
    if (observation.year !== asOfYear) {
      return;
    }
    if (!topLabels.includes(observation.industry_label)) {
      return;
    }
    const metricValue = getIndustryMetricValue(observation, rankBy);
    if (metricValue === null) {
      return;
    }
    metricByLabel[observation.industry_label] = metricValue;
  });
  const unitLabel = getIndustryValueAxisLabel(panel, rankBy);
  return topLabels
    .filter((industryLabel) => metricByLabel[industryLabel] !== undefined)
    .map((industryLabel) => ({
      period: String(asOfYear),
      data_value: metricByLabel[industryLabel],
      indicator_name: industryLabel,
      unit_label: unitLabel,
    }));
}

function formatIndustryChartValue(value, unitLabel) {
  if (typeof value !== "number") {
    return String(value);
  }
  const formatted = value.toLocaleString(undefined, {
    maximumFractionDigits: 1,
  });
  return unitLabel ? `${formatted} ${unitLabel}` : formatted;
}

function renderIndustryProfitabilityLineChart(
  panel,
  canvas,
  lineData,
  rankBy,
  colorByLabel
) {
  const valueAxisLabel = getIndustryValueAxisLabel(panel, rankBy);
  const titles = getIndustryChartTitles(rankBy);
  const chartData = createEconomicChart(
    panel.category,
    titles.lineTitle,
    lineData,
    colorByLabel
  );
  const slotKey = `industry-line-${panel.panel_id}`;
  if (chartInstances[slotKey]) {
    chartInstances[slotKey].destroy();
  }
  chartInstances[slotKey] = new Chart(canvas.getContext("2d"), {
    type: "line",
    data: chartData,
    options: {
      interaction: { ...NEAREST_POINT_HOVER },
      plugins: {
        legend: {
          display: false,
        },
        tooltip: getLineChartTooltipOptions(),
      },
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: {
          title: {
            display: true,
            text: "Year",
          },
        },
        y: {
          title: {
            display: true,
            text: valueAxisLabel,
          },
        },
      },
    },
  });
}

function truncateIndustryBarLabel(label, maxChars = 28) {
  const text = String(label || "");
  if (text.length <= maxChars) {
    return text;
  }
  return `${text.slice(0, Math.max(1, maxChars - 1))}…`;
}

function renderIndustryProfitabilityBarChart(
  panel,
  canvas,
  barData,
  rankBy,
  colorByLabel
) {
  const slotKey = `industry-bar-${panel.panel_id}`;
  if (chartInstances[slotKey]) {
    chartInstances[slotKey].destroy();
  }
  const valueAxisLabel = getIndustryValueAxisLabel(panel, rankBy);
  const titles = getIndustryChartTitles(rankBy);
  const fullLabels = barData.map((point) => point.indicator_name);
  const labels = fullLabels.map((label) => truncateIndustryBarLabel(label));
  const values = barData.map((point) => point.data_value);
  const colors = fullLabels.map(
    (industryLabel, index) =>
      (colorByLabel && colorByLabel[industryLabel]) || getChartSeriesColor(index)
  );
  chartInstances[slotKey] = new Chart(canvas.getContext("2d"), {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: titles.barTitle,
          data: values,
          backgroundColor: colors,
          borderColor: colors,
          borderWidth: 1,
        },
      ],
    },
    options: {
      indexAxis: "y",
      plugins: {
        legend: {
          display: false,
        },
        tooltip: {
          callbacks: {
            title(tooltipItems) {
              if (!tooltipItems.length) {
                return "";
              }
              const dataIndex = tooltipItems[0].dataIndex;
              return fullLabels[dataIndex] || "";
            },
            label(context) {
              return formatIndustryChartValue(context.parsed.x, valueAxisLabel);
            },
          },
        },
      },
      responsive: true,
      maintainAspectRatio: false,
      layout: {
        padding: {
          left: 4,
          right: 8,
          top: 4,
          bottom: 4,
        },
      },
      scales: {
        x: {
          title: {
            display: true,
            text: valueAxisLabel,
          },
        },
        y: {
          ticks: {
            autoSkip: false,
            callback(_value, index) {
              return labels[index] || "";
            },
          },
        },
      },
    },
  });
}

function parsePositiveIntegerInput(rawValue, fallback) {
  const parsed = Number.parseInt(String(rawValue), 10);
  if (!Number.isFinite(parsed) || parsed < 1) {
    return fallback;
  }
  return parsed;
}

function buildIndustrySharedControls(panel, state) {
  const controls = document.createElement("div");
  controls.className = "industry-profitability-card-controls";

  const rankLabel = document.createElement("label");
  rankLabel.className = "industry-profitability-control-label";
  rankLabel.textContent = "By:";
  rankLabel.setAttribute("for", `industry-rank-${panel.panel_id}`);
  const rankSelect = document.createElement("select");
  rankSelect.id = `industry-rank-${panel.panel_id}`;
  rankSelect.className = "chart-select industry-profitability-rank-select";
  const rankByOptions = Array.isArray(panel.rank_by_options)
    ? panel.rank_by_options
    : [
      { value: "turnover", label: "Turnover" },
      { value: "operating_profit", label: "Operating Profit" },
      { value: "margin", label: "Margin" },
      { value: "gva", label: "GVA" },
    ];
  rankByOptions.forEach((rankOption) => {
    const option = document.createElement("option");
    option.value = String(rankOption.value);
    option.textContent = String(rankOption.label);
    rankSelect.appendChild(option);
  });
  rankSelect.value = String(state.rankBy);

  const yearLabel = document.createElement("label");
  yearLabel.className = "industry-profitability-control-label";
  yearLabel.textContent = "Ranking as-of:";
  yearLabel.setAttribute("for", `industry-as-of-${panel.panel_id}`);
  const yearSelect = document.createElement("select");
  yearSelect.id = `industry-as-of-${panel.panel_id}`;
  yearSelect.className = "chart-select industry-profitability-year-select";
  (panel.available_years || []).forEach((year) => {
    const option = document.createElement("option");
    option.value = String(year);
    option.textContent = String(year);
    yearSelect.appendChild(option);
  });
  if (state.asOfYear !== null) {
    yearSelect.value = String(state.asOfYear);
  }

  controls.appendChild(rankLabel);
  controls.appendChild(rankSelect);
  controls.appendChild(yearLabel);
  controls.appendChild(yearSelect);
  return { controls, rankSelect, yearSelect };
}

function buildIndustryTopControl(panelId, chartKey, topN) {
  const controls = document.createElement("div");
  controls.className = "industry-profitability-chart-controls";
  const topInputId = `industry-${chartKey}-topn-${panelId}`;
  const topLabel = document.createElement("label");
  topLabel.className = "industry-profitability-control-label";
  topLabel.textContent = "Top:";
  topLabel.setAttribute("for", topInputId);
  const topInput = document.createElement("input");
  topInput.type = "number";
  topInput.min = "1";
  topInput.step = "1";
  topInput.id = topInputId;
  topInput.className = "industry-profitability-topn-input";
  topInput.value = String(topN);
  controls.appendChild(topLabel);
  controls.appendChild(topInput);
  return { controls, topInput };
}

function renderIndustryLegendSubcard(legendHost, displayedLabels, colorByLabel) {
  legendHost.innerHTML = "";
  const legendTitle = document.createElement("div");
  legendTitle.className = "industry-profitability-legend-title";
  legendTitle.textContent = "Legend";
  legendHost.appendChild(legendTitle);
  const legendItems = document.createElement("div");
  legendItems.className = "industry-profitability-legend-items";
  displayedLabels.forEach((industryLabel) => {
    const item = document.createElement("div");
    item.className = "industry-profitability-legend-item";
    const swatch = document.createElement("span");
    swatch.className = "industry-profitability-legend-swatch";
    swatch.style.backgroundColor =
      colorByLabel[industryLabel] || getChartSeriesColor(0);
    const label = document.createElement("span");
    label.className = "industry-profitability-legend-label";
    label.textContent = industryLabel;
    item.appendChild(swatch);
    item.appendChild(label);
    legendItems.appendChild(item);
  });
  legendHost.appendChild(legendItems);
}

function attachIndustryProfitabilityInfoButton(chartCard, panel, chartTitle) {
  const descriptions = [
    {
      name: chartTitle,
      description: panel.description || "",
    },
  ];
  attachChartInfoButton(chartCard, descriptions, [chartTitle]);
  const warningText = (panel.comparability_warning || "").trim();
  if (!warningText) {
    return;
  }
  let infoWrapper = chartCard.querySelector(".chart-info-wrapper");
  if (!infoWrapper) {
    infoWrapper = document.createElement("div");
    infoWrapper.className = "chart-info-wrapper";
    chartCard.appendChild(infoWrapper);
  }
  const warningButton = document.createElement("button");
  warningButton.type = "button";
  warningButton.className = "chart-comparability-warning";
  warningButton.setAttribute("aria-label", "Industry classification warning");
  warningButton.textContent = "!";
  const tooltip = document.createElement("div");
  tooltip.className = "chart-comparability-warning-tooltip";
  tooltip.textContent = warningText;
  warningButton.appendChild(tooltip);
  // Keep the warning before the info button when both are present.
  infoWrapper.insertBefore(warningButton, infoWrapper.firstChild);
}

function renderIndustryProfitabilityCards(panel, sectionGrid) {
  const state = getIndustryProfitabilityState(panel);
  const initialTitles = getIndustryChartTitles(state.rankBy);

  const card = document.createElement("div");
  card.className = "chart-card industry-profitability-card";

  const header = document.createElement("div");
  header.className = "chart-header";
  const cardTitle = document.createElement("h3");
  cardTitle.textContent = initialTitles.cardTitle;
  header.appendChild(cardTitle);
  card.appendChild(header);

  const sharedControls = buildIndustrySharedControls(panel, state);
  card.appendChild(sharedControls.controls);

  const chartsRow = document.createElement("div");
  chartsRow.className = "industry-profitability-charts-row";

  const linePanel = document.createElement("div");
  linePanel.className = "industry-profitability-chart-panel";
  const lineHeader = document.createElement("div");
  lineHeader.className = "industry-profitability-chart-header";
  const lineTitle = document.createElement("h4");
  lineTitle.textContent = initialTitles.lineTitle;
  lineHeader.appendChild(lineTitle);
  const lineTop = buildIndustryTopControl(
    panel.panel_id,
    "line",
    state.lineTopN
  );
  lineHeader.appendChild(lineTop.controls);
  linePanel.appendChild(lineHeader);
  const lineWrapper = document.createElement("div");
  lineWrapper.className = "chart-wrapper industry-profitability-line-wrapper";
  const lineCanvas = document.createElement("canvas");
  lineCanvas.id = `industry-line-${panel.panel_id}`;
  lineWrapper.appendChild(lineCanvas);
  linePanel.appendChild(lineWrapper);
  chartsRow.appendChild(linePanel);

  const barPanel = document.createElement("div");
  barPanel.className = "industry-profitability-chart-panel";
  const barHeader = document.createElement("div");
  barHeader.className = "industry-profitability-chart-header";
  const barTitle = document.createElement("h4");
  barTitle.textContent = initialTitles.barTitle;
  barHeader.appendChild(barTitle);
  const barTop = buildIndustryTopControl(panel.panel_id, "bar", state.barTopN);
  barHeader.appendChild(barTop.controls);
  barPanel.appendChild(barHeader);
  const barWrapper = document.createElement("div");
  barWrapper.className = "chart-wrapper industry-profitability-bar-wrapper";
  const barCanvas = document.createElement("canvas");
  barCanvas.id = `industry-bar-${panel.panel_id}`;
  barWrapper.appendChild(barCanvas);
  barPanel.appendChild(barWrapper);
  chartsRow.appendChild(barPanel);

  card.appendChild(chartsRow);

  const legendSubcard = document.createElement("div");
  legendSubcard.className = "industry-profitability-legend-subcard";
  card.appendChild(legendSubcard);

  attachIndustryProfitabilityInfoButton(card, panel, initialTitles.cardTitle);
  sectionGrid.appendChild(card);

  function refreshIndustryCharts() {
    const titles = getIndustryChartTitles(state.rankBy);
    cardTitle.textContent = titles.cardTitle;
    lineTitle.textContent = titles.lineTitle;
    barTitle.textContent = titles.barTitle;
    const colorByLabel = buildIndustryColorByLabel(panel, state);
    const lineData = buildIndustryProfitabilityLineData(
      panel,
      state.lineTopN,
      state.rankBy
    );
    if (lineData.length > 0) {
      renderIndustryProfitabilityLineChart(
        panel,
        lineCanvas,
        lineData,
        state.rankBy,
        colorByLabel
      );
    }
    const barData = buildIndustryProfitabilityBarData(
      panel,
      state.asOfYear,
      state.barTopN,
      state.rankBy
    );
    if (barData.length > 0) {
      renderIndustryProfitabilityBarChart(
        panel,
        barCanvas,
        barData,
        state.rankBy,
        colorByLabel
      );
    }
    renderIndustryLegendSubcard(
      legendSubcard,
      listDisplayedIndustryLabels(panel, state),
      colorByLabel
    );
  }

  sharedControls.rankSelect.addEventListener("change", () => {
    state.rankBy = sharedControls.rankSelect.value || "turnover";
    refreshIndustryCharts();
  });
  sharedControls.yearSelect.addEventListener("change", () => {
    const parsedYear = Number.parseInt(sharedControls.yearSelect.value, 10);
    if (Number.isFinite(parsedYear)) {
      state.asOfYear = parsedYear;
      refreshIndustryCharts();
    }
  });
  lineTop.topInput.addEventListener("change", () => {
    state.lineTopN = parsePositiveIntegerInput(
      lineTop.topInput.value,
      state.lineTopN
    );
    lineTop.topInput.value = String(state.lineTopN);
    refreshIndustryCharts();
  });
  barTop.topInput.addEventListener("change", () => {
    state.barTopN = parsePositiveIntegerInput(
      barTop.topInput.value,
      state.barTopN
    );
    barTop.topInput.value = String(state.barTopN);
    refreshIndustryCharts();
  });

  refreshIndustryCharts();
}
