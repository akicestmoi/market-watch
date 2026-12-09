
function renderEmptyPage(root, pageData) {
  const emptyCard = document.createElement("article");
  emptyCard.className = "sector-analysis-card sector-analysis-empty-card";
  const heading = document.createElement("h2");
  heading.textContent = "Sector move";
  const empty = document.createElement("p");
  empty.className = "sector-analysis-empty";
  empty.textContent =
    "No sector moves stored for this date. Run ingestion or pick another date.";
  emptyCard.appendChild(heading);
  emptyCard.appendChild(empty);
  root.appendChild(createEarningsCard(pageData));
  root.appendChild(emptyCard);
}

function renderPage(pageData) {
  const root = document.getElementById("sector-analysis-root");
  root.replaceChildren();
  chartInstances.length = 0;
  performersHistoryChart = null;
  performersBarChart = null;
  lineChart = null;
  strategyLineChart = null;
  sectorPieChart = null;
  subsectorPieChart = null;
  strategyPieChart = null;
  topMoversChart = null;
  subsectorPieTitle = null;
  topMoversTitle = null;
  performersBarCanvas = null;
  performersHistoryCanvas = null;
  historicalLineCanvas = null;
  strategyHistoricalLineCanvas = null;
  lineMultiselectRoot = null;
  strategyLineMultiselectRoot = null;
  selectedSectorName = pageData.selected_sector;
  selectedSubsectorName = pageData.selected_subsector;
  selectedStrategyName = pageData.selected_strategy;
  lineHistoryPoints = pageData.sector_history || [];
  strategyLineHistoryPoints = pageData.strategy_history || [];
  pageAsOfDate = pageData.as_of;
  fullSectorDay = pageData.sector_day || [];
  pageSubsectorDay = pageData.subsector_day || [];
  sectorDayByName = Object.fromEntries(
    fullSectorDay.map((slice) => [slice.name, slice]),
  );
  performersHistoryMode = "best";
  performersBarPeriod = PERFORMERS_PERIOD_YTD;
  performersBarCustomStart = null;
  performersHistoryPeriod = PERFORMERS_PERIOD_YTD;
  performersHistoryCustomStart = null;
  historicalLinePeriod = PERFORMERS_PERIOD_YTD;
  historicalLineCustomStart = null;
  strategyHistoricalLinePeriod = PERFORMERS_PERIOD_YTD;
  strategyHistoricalLineCustomStart = null;
  const availableSectorNames = listSectorNames(lineHistoryPoints);
  const availableStrategyNames = listSeriesNames(strategyLineHistoryPoints);
  selectedLineSectorNames =
    selectedSectorName && availableSectorNames.includes(selectedSectorName)
      ? [selectedSectorName]
      : availableSectorNames.slice(0, 1);
  pendingLineSectorNames = [...selectedLineSectorNames];
  selectedLineStrategyNames =
    selectedStrategyName && availableStrategyNames.includes(selectedStrategyName)
      ? [selectedStrategyName]
      : [...availableStrategyNames];
  pendingLineStrategyNames = [...selectedLineStrategyNames];

  if (!pageData.sector_day || pageData.sector_day.length === 0) {
    renderEmptyPage(root, pageData);
    return;
  }

  const cards = document.createElement("div");
  cards.className = "sector-analysis-cards";
  const sectorPie = createChartCard("Sector Daily Move", "sector-pie");
  const subsectorPie = createChartCard(
    getSubsectorPieTitle(selectedSectorName),
    "subsector-pie",
  );
  const topMovers = createChartCard(
    getTopMoversTitle(selectedSubsectorName),
    "top-movers-bar",
  );
  const performersBar = createPerformersBarCard();
  const performersHistory = createPerformersHistoryCard();
  const line = createLineChartCard(
    "Historical Sector Performance",
    "sector-line",
    availableSectorNames,
    selectedLineSectorNames,
  );
  const strategyPie = createChartCard(
    "Sector Strategy Daily Move",
    "strategy-pie",
  );
  const strategyLine = createStrategyLineChartCard(
    "Historical Sector Strategy Performance",
    "strategy-line",
    availableStrategyNames,
    selectedLineStrategyNames,
  );
  subsectorPieTitle = subsectorPie.heading;
  topMoversTitle = topMovers.heading;
  performersBarCanvas = performersBar.canvas;
  performersHistoryCanvas = performersHistory.canvas;
  historicalLineCanvas = line.canvas;
  strategyHistoricalLineCanvas = strategyLine.canvas;

  // Row 1: sector | subsector
  // Row 2: top equities | historical sector performance
  // Row 3: strategy day | historical strategy performance
  // Row 4: best/worst bars | best/worst index
  cards.appendChild(sectorPie.card);
  cards.appendChild(subsectorPie.card);
  cards.appendChild(topMovers.card);
  cards.appendChild(line.card);
  cards.appendChild(strategyPie.card);
  cards.appendChild(strategyLine.card);
  cards.appendChild(performersBar.card);
  cards.appendChild(performersHistory.card);
  root.appendChild(createEarningsCard(pageData));
  root.appendChild(cards);

  sectorPieChart = renderWeightReturnPie(
    sectorPie.canvas,
    fullSectorDay,
    (sectorName) => {
      updateSubsectorPie(pageSubsectorDay, sectorName, topMovers.canvas);
      selectLineChartSector(sectorName);
    },
    selectedSectorName,
  );
  subsectorPieChart = renderWeightReturnPie(
    subsectorPie.canvas,
    listSubsectorSlicesForSector(pageSubsectorDay, selectedSectorName),
    (subsectorName) => {
      updateTopMoversCard(pageSubsectorDay, subsectorName, topMovers.canvas);
    },
    selectedSubsectorName,
  );
  strategyPieChart = renderWeightReturnPie(
    strategyPie.canvas,
    pageData.strategy_day || [],
    (strategyName) => {
      focusStrategyCharts(strategyName);
    },
    selectedStrategyName,
  );
  updateTopMoversCard(pageSubsectorDay, selectedSubsectorName, topMovers.canvas);
  refreshPerformersBarChart();
  refreshPerformersHistoryChart();
  refreshHistoricalLineChart();
  refreshStrategyHistoricalLineChart();
}

function initializeRegionButtons() {
  document.querySelectorAll(".region-btn").forEach((button) => {
    button.addEventListener("click", function onRegionClick() {
      const region = this.getAttribute("data-region");
      const params = new URLSearchParams(window.location.search);
      params.set("region", region);
      if (typeof window.setLocationSearch === "function") {
        window.setLocationSearch(params.toString());
      } else {
        window.location.search = params.toString();
      }
    });
  });
}

function submitSectorAnalysisDateForm() {
  const form = document.getElementById("sector-analysis-date-form");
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
  lastBtn.addEventListener("click", function onLastClick() {
    const referenceDateInput = document.getElementById("reference_date");
    if (referenceDateInput) {
      referenceDateInput.value = window.defaultReferenceDate;
      submitSectorAnalysisDateForm();
    }
  });
}

function initializeDateAutoSubmit() {
  const referenceDateInput = document.getElementById("reference_date");
  if (!referenceDateInput) {
    return;
  }
  referenceDateInput.addEventListener("change", () => {
    if (!referenceDateInput.value) {
      return;
    }
    submitSectorAnalysisDateForm();
  });
}

initializeRegionButtons();
initializeLastButton();
initializeDateAutoSubmit();
renderPage(SECTOR_ANALYSIS_DATA);
