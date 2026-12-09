function clearTopMoversEmptyMessage(canvas) {
  const wrap = canvas.parentElement;
  if (!wrap) {
    return;
  }
  wrap.querySelectorAll(".sector-analysis-empty").forEach((node) => node.remove());
  canvas.hidden = false;
}

function showChartEmptyMessage(canvas, message) {
  const wrap = canvas.parentElement;
  if (!wrap) {
    return;
  }
  clearTopMoversEmptyMessage(canvas);
  canvas.hidden = true;
  const empty = document.createElement("p");
  empty.className = "sector-analysis-empty";
  empty.textContent = message;
  wrap.appendChild(empty);
}

function showTopMoversEmptyMessage(canvas) {
  showChartEmptyMessage(canvas, "No equity movers stored for this subsector.");
}

function destroyChartRef(chartRefName) {
  const chart = {
    topMoversChart,
    performersBarChart,
    performersHistoryChart,
    lineChart,
    strategyLineChart,
  }[chartRefName];
  if (!chart) {
    return;
  }
  const chartIndex = chartInstances.indexOf(chart);
  if (chartIndex >= 0) {
    chartInstances.splice(chartIndex, 1);
  }
  chart.destroy();
  if (chartRefName === "topMoversChart") {
    topMoversChart = null;
  } else if (chartRefName === "performersBarChart") {
    performersBarChart = null;
  } else if (chartRefName === "performersHistoryChart") {
    performersHistoryChart = null;
  } else if (chartRefName === "lineChart") {
    lineChart = null;
  } else if (chartRefName === "strategyLineChart") {
    strategyLineChart = null;
  }
}

function renderTopMoversBarChart(canvas, topMovers) {
  destroyChartRef("topMoversChart");
  if (!topMovers || topMovers.length === 0) {
    showTopMoversEmptyMessage(canvas);
    return;
  }
  clearTopMoversEmptyMessage(canvas);
  const labels = topMovers.map((mover) => mover.company);
  // Magnitude only so bars always grow left → right; tooltip keeps the signed pp.
  const contributionMagnitudes = topMovers.map((mover) =>
    Math.abs(mover.contribution),
  );
  topMoversChart = new Chart(canvas.getContext("2d"), {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Contribution (pp)",
          data: contributionMagnitudes,
          backgroundColor: topMovers.map((mover) => getReturnColor(mover.daily_return)),
          borderColor: topMovers.map((mover) => getReturnColor(mover.daily_return)),
          borderWidth: 1,
          barPercentage: 0.85,
          categoryPercentage: 0.75,
        },
      ],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      resizeDelay: 50,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label(context) {
              const mover = topMovers[context.dataIndex];
              return [
                `Contribution: ${mover.contribution.toFixed(2)} pp`,
                `Weight: ${mover.weight.toFixed(2)}%`,
                `Return: ${mover.daily_return.toFixed(2)}%`,
              ];
            },
          },
        },
      },
      scales: {
        x: {
          beginAtZero: true,
          title: { display: true, text: "Contribution (pp)" },
        },
        y: {
          ticks: { autoSkip: false },
        },
      },
    },
    plugins: [topMoversBarLabelsPlugin],
  });
  topMoversChart._sectorAnalysisTopMovers = topMovers;
  chartInstances.push(topMoversChart);
}

function renderSectorPerformersBarChart(canvas, rows) {
  destroyChartRef("performersBarChart");
  if (!rows || rows.length === 0) {
    showChartEmptyMessage(
      canvas,
      "Not enough sector history for this performers window.",
    );
    return;
  }
  clearTopMoversEmptyMessage(canvas);
  performersBarChart = new Chart(canvas.getContext("2d"), {
    type: "bar",
    data: {
      labels: rows.map((row) => row.name),
      datasets: [
        {
          label: "Period return (%)",
          data: rows.map((row) => row.period_return),
          backgroundColor: rows.map((row) => getReturnColor(row.period_return)),
          borderColor: rows.map((row) => getReturnColor(row.period_return)),
          borderWidth: 1,
          barPercentage: 0.85,
          categoryPercentage: 0.75,
        },
      ],
    },
    options: {
      indexAxis: "y",
      responsive: true,
      maintainAspectRatio: false,
      resizeDelay: 50,
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label(context) {
              const row = rows[context.dataIndex];
              const lines = [
                `Period return: ${row.period_return.toFixed(2)}%`,
                `Period: ${row.start_date} / ${row.end_date}`,
              ];
              if (typeof row.weight === "number") {
                lines.push(`Weight: ${row.weight.toFixed(2)}%`);
              }
              return lines;
            },
          },
        },
      },
      scales: {
        x: {
          title: { display: true, text: "Period return (%)" },
        },
        y: {
          ticks: { autoSkip: false },
        },
      },
    },
    plugins: [performersBarLabelsPlugin],
  });
  performersBarChart._sectorAnalysisPerformers = rows;
  chartInstances.push(performersBarChart);
}

function updateTopMoversCard(subsectorDay, subsectorName, canvas) {
  selectedSubsectorName = subsectorName;
  if (topMoversTitle) {
    topMoversTitle.textContent = getTopMoversTitle(subsectorName);
  }
  const selectedSlice = subsectorDay.find((slice) => slice.name === subsectorName);
  renderTopMoversBarChart(canvas, selectedSlice ? selectedSlice.top_movers : []);
  updateSelectedSubsectorHighlight(subsectorName);
}

function updateSubsectorPieFromSlices(slices, sectorName, topMoversCanvas) {
  selectedSectorName = sectorName;
  if (subsectorPieTitle) {
    subsectorPieTitle.textContent = getSubsectorPieTitle(sectorName);
  }
  updateSelectedSectorHighlight(sectorName);
  if (!subsectorPieChart) {
    return;
  }
  subsectorPieChart.data.labels = slices.map((slice) => slice.name);
  subsectorPieChart.data.datasets[0].data = slices.map((slice) => slice.weight);
  subsectorPieChart.data.datasets[0].backgroundColor = slices.map((slice) =>
    getReturnColor(slice.daily_return),
  );
  subsectorPieChart._sectorAnalysisSlices = slices;
  const defaultSubsector = getSubsectorWithBiggestContribution(slices);
  selectedSubsectorName = defaultSubsector ? defaultSubsector.name : null;
  subsectorPieChart.data.datasets[0].borderWidth = getSectorPieBorderWidths(
    slices,
    selectedSubsectorName,
  );
  subsectorPieChart.data.datasets[0].borderColor =
    getSectorPieBorderColors(slices);
  syncPieFitLayout(
    subsectorPieChart,
    slices.map((slice) => slice.name),
  );
  subsectorPieChart.update();
  updateTopMoversCard(slices, selectedSubsectorName, topMoversCanvas);
}

function updateSubsectorPie(subsectorDay, sectorName, topMoversCanvas) {
  updateSubsectorPieFromSlices(
    listSubsectorSlicesForSector(subsectorDay, sectorName),
    sectorName,
    topMoversCanvas,
  );
}

function focusStrategyCharts(strategyName) {
  selectedStrategyName = strategyName;
  updateSelectedStrategyHighlight(strategyName);
  selectStrategyLineChart(strategyName);
}

function renderPerformersHistoryChart(canvas, windowPoints, sectorNames, startDate) {
  destroyChartRef("performersHistoryChart");
  performersHistoryChart = new Chart(canvas.getContext("2d"), {
    type: "line",
    data: {
      labels: getPerformersHistoryChartLabels(windowPoints, startDate),
      datasets: buildIndexedLineDatasets(
        windowPoints,
        sectorNames,
        startDate,
        PERFORMERS_HISTORY_PALETTE,
      ),
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      resizeDelay: 50,
      interaction: { ...NEAREST_POINT_HOVER },
      plugins: {
        legend: {
          display: true,
          position: "bottom",
          labels: { boxWidth: 10, font: { size: 10 } },
        },
        tooltip: { ...NEAREST_POINT_HOVER },
      },
      scales: {
        x: { ticks: { maxTicksLimit: 6 } },
        y: { title: { display: true, text: "Index (100 = window start)" } },
      },
    },
  });
  chartInstances.push(performersHistoryChart);
}

function refreshPerformersBarChart() {
  if (!performersBarCanvas) {
    return;
  }
  const bestSectors = listTopSectorsForPeriod(
    performersBarPeriod,
    performersBarCustomStart,
    false,
  );
  const worstSectors = listTopSectorsForPeriod(
    performersBarPeriod,
    performersBarCustomStart,
    true,
  );
  renderSectorPerformersBarChart(
    performersBarCanvas,
    listMergedPerformerRows(bestSectors, worstSectors),
  );
}

function refreshPerformersHistoryChart(mode) {
  performersHistoryMode = mode || performersHistoryMode;
  const bestSectors = listTopSectorsForPeriod(
    performersHistoryPeriod,
    performersHistoryCustomStart,
    false,
  );
  const worstSectors = listTopSectorsForPeriod(
    performersHistoryPeriod,
    performersHistoryCustomStart,
    true,
  );
  bestSectorNames = bestSectors.map((sector) => sector.name);
  worstSectorNames = worstSectors.map((sector) => sector.name);
  const sectorNames =
    performersHistoryMode === "worst" ? worstSectorNames : bestSectorNames;
  if (!performersHistoryCanvas) {
    return;
  }
  const { startDate, windowPoints } = getHistoryWindowForPeriod(
    performersHistoryPeriod,
    performersHistoryCustomStart,
  );
  if (!performersHistoryChart) {
    renderPerformersHistoryChart(
      performersHistoryCanvas,
      windowPoints,
      sectorNames,
      startDate,
    );
    return;
  }
  performersHistoryChart.data.labels = getPerformersHistoryChartLabels(
    windowPoints,
    startDate,
  );
  performersHistoryChart.data.datasets = buildIndexedLineDatasets(
    windowPoints,
    sectorNames,
    startDate,
    PERFORMERS_HISTORY_PALETTE,
  );
  performersHistoryChart.update();
}

function getStrategyHistoryWindowForPeriod(period, customStartIso) {
  const historyDates = listSortedHistoryDates(strategyLineHistoryPoints);
  const startDate = findPeriodStartDate(
    pageAsOfDate,
    period,
    historyDates,
    customStartIso,
  );
  return {
    startDate,
    windowPoints: filterHistoryPointsToPeriod(
      strategyLineHistoryPoints,
      startDate,
      pageAsOfDate,
    ),
  };
}

function refreshHistoricalLineChart(sectorNames) {
  if (sectorNames) {
    selectedLineSectorNames = [...sectorNames];
  }
  if (!historicalLineCanvas) {
    return;
  }
  const { startDate, windowPoints } = getHistoryWindowForPeriod(
    historicalLinePeriod,
    historicalLineCustomStart,
  );
  const labels = getPerformersHistoryChartLabels(windowPoints, startDate);
  const datasets = buildIndexedLineDatasets(
    windowPoints,
    selectedLineSectorNames,
    startDate,
    HISTORICAL_LINE_PALETTE,
  );
  if (!lineChart) {
    destroyChartRef("lineChart");
    lineChart = new Chart(historicalLineCanvas.getContext("2d"), {
      type: "line",
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        resizeDelay: 50,
        interaction: { ...POINT_INTERSECT_HOVER },
        plugins: {
          legend: {
            display: true,
            position: "bottom",
            labels: { boxWidth: 10, font: { size: 10 } },
          },
          tooltip: { ...POINT_INTERSECT_HOVER },
        },
        scales: {
          x: { ticks: { maxTicksLimit: 6 } },
          y: { title: { display: true, text: "Index (100 = window start)" } },
        },
      },
    });
    chartInstances.push(lineChart);
    return;
  }
  lineChart.data.labels = labels;
  lineChart.data.datasets = datasets;
  lineChart.update();
}

function refreshStrategyHistoricalLineChart(strategyNames) {
  if (strategyNames) {
    selectedLineStrategyNames = [...strategyNames];
  }
  if (!strategyHistoricalLineCanvas) {
    return;
  }
  const { startDate, windowPoints } = getStrategyHistoryWindowForPeriod(
    strategyHistoricalLinePeriod,
    strategyHistoricalLineCustomStart,
  );
  const labels = getPerformersHistoryChartLabels(windowPoints, startDate);
  const datasets = buildIndexedLineDatasets(
    windowPoints,
    selectedLineStrategyNames,
    startDate,
    HISTORICAL_LINE_PALETTE,
  );
  if (!strategyLineChart) {
    destroyChartRef("strategyLineChart");
    strategyLineChart = new Chart(strategyHistoricalLineCanvas.getContext("2d"), {
      type: "line",
      data: { labels, datasets },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        resizeDelay: 50,
        interaction: { ...POINT_INTERSECT_HOVER },
        plugins: {
          legend: {
            display: true,
            position: "bottom",
            labels: { boxWidth: 10, font: { size: 10 } },
          },
          tooltip: { ...POINT_INTERSECT_HOVER },
        },
        scales: {
          x: { ticks: { maxTicksLimit: 6 } },
          y: { title: { display: true, text: "Index (100 = window start)" } },
        },
      },
    });
    chartInstances.push(strategyLineChart);
    return;
  }
  strategyLineChart.data.labels = labels;
  strategyLineChart.data.datasets = datasets;
  strategyLineChart.update();
}

function defaultPeriodStartDateValue() {
  if (!pageAsOfDate) {
    return "";
  }
  const asOfDate = parseIsoDate(pageAsOfDate);
  if (!asOfDate) {
    return "";
  }
  return formatIsoDate(shiftUtcMonths(asOfDate, -1));
}

function resolveDisplayedPeriodStart(period, customStartIso) {
  if (period === PERFORMERS_PERIOD_CUSTOM) {
    return customStartIso || defaultPeriodStartDateValue();
  }
  const startDate = findPeriodStartDate(
    pageAsOfDate,
    period,
    listSortedHistoryDates(lineHistoryPoints),
    null,
  );
  return startDate || "";
}

function createLabeledControl(labelText, controlNode) {
  // Use a div — not <label> — so nested checkbox labels / buttons in the
  // sectors multiselect keep working.
  const wrap = document.createElement("div");
  wrap.className = "sector-analysis-control-field";
  const label = document.createElement("span");
  label.className = "sector-analysis-control-label";
  label.textContent = labelText;
  wrap.appendChild(label);
  wrap.appendChild(controlNode);
  return wrap;
}

function createPeriodControls(activePeriod, customStart, onChange, options = {}) {
  const alwaysShowDate = Boolean(options.alwaysShowDate);
  const controls = document.createElement("div");
  controls.className = "sector-analysis-period-controls";

  const select = document.createElement("select");
  select.className = "sector-analysis-chart-select";
  select.setAttribute("aria-label", "Chart Period");
  PERFORMERS_PERIOD_OPTIONS.forEach((option) => {
    const optionNode = document.createElement("option");
    optionNode.value = option.value;
    optionNode.textContent = option.label;
    select.appendChild(optionNode);
  });
  select.value = activePeriod;

  const dateInput = document.createElement("input");
  dateInput.type = "date";
  dateInput.className = "sector-analysis-chart-select";
  dateInput.setAttribute("aria-label", "Custom start date");
  if (pageAsOfDate) {
    dateInput.max = pageAsOfDate;
  }
  // Mirror the active preset window (YTD/Week/Month) in the date field.
  dateInput.value = resolveDisplayedPeriodStart(activePeriod, customStart);
  dateInput.hidden = !alwaysShowDate && activePeriod !== PERFORMERS_PERIOD_CUSTOM;

  const emitChange = () => {
    onChange({
      period: select.value,
      customStart:
        select.value === PERFORMERS_PERIOD_CUSTOM && dateInput.value
          ? dateInput.value
          : null,
    });
  };

  select.addEventListener("change", () => {
    if (!alwaysShowDate) {
      dateInput.hidden = select.value !== PERFORMERS_PERIOD_CUSTOM;
    }
    dateInput.value = resolveDisplayedPeriodStart(select.value, dateInput.value);
    emitChange();
  });
  dateInput.addEventListener("change", () => {
    // Picking a start date selects the free Custom window.
    if (select.value !== PERFORMERS_PERIOD_CUSTOM) {
      select.value = PERFORMERS_PERIOD_CUSTOM;
    }
    if (!alwaysShowDate) {
      dateInput.hidden = false;
    }
    emitChange();
  });

  controls.appendChild(select);
  controls.appendChild(dateInput);
  return {
    controls: createLabeledControl("Chart Period", controls),
    select,
    dateInput,
  };
}

