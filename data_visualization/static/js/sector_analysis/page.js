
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
  sectorPieChart = null;
  subsectorPieChart = null;
  topMoversChart = null;
  subsectorPieTitle = null;
  topMoversTitle = null;
  performersBarCanvas = null;
  performersHistoryCanvas = null;
  historicalLineCanvas = null;
  selectedSectorName = pageData.selected_sector;
  selectedSubsectorName = pageData.selected_subsector;
  lineHistoryPoints = pageData.sector_history || [];
  pageAsOfDate = pageData.as_of;
  sectorDayByName = Object.fromEntries(
    (pageData.sector_day || []).map((slice) => [slice.name, slice]),
  );
  performersHistoryMode = "best";
  performersBarPeriod = PERFORMERS_PERIOD_YTD;
  performersBarCustomStart = null;
  performersHistoryPeriod = PERFORMERS_PERIOD_YTD;
  performersHistoryCustomStart = null;
  historicalLinePeriod = PERFORMERS_PERIOD_YTD;
  historicalLineCustomStart = null;
  const availableSectorNames = listSectorNames(lineHistoryPoints);
  selectedLineSectorNames =
    selectedSectorName && availableSectorNames.includes(selectedSectorName)
      ? [selectedSectorName]
      : availableSectorNames.slice(0, 1);
  pendingLineSectorNames = [...selectedLineSectorNames];

  if (!pageData.sector_day || pageData.sector_day.length === 0) {
    renderEmptyPage(root, pageData);
    return;
  }

  const cards = document.createElement("div");
  cards.className = "sector-analysis-cards";
  const sectorPie = createChartCard("Sector Day Move", "sector-pie");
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
  subsectorPieTitle = subsectorPie.heading;
  topMoversTitle = topMovers.heading;
  performersBarCanvas = performersBar.canvas;
  performersHistoryCanvas = performersHistory.canvas;
  historicalLineCanvas = line.canvas;

  // Row 1: sector | subsector
  // Row 2: top equities | historical sector performance
  // Row 3: best/worst bars | best/worst index
  cards.appendChild(sectorPie.card);
  cards.appendChild(subsectorPie.card);
  cards.appendChild(topMovers.card);
  cards.appendChild(line.card);
  cards.appendChild(performersBar.card);
  cards.appendChild(performersHistory.card);
  root.appendChild(createEarningsCard(pageData));
  root.appendChild(cards);

  const initialSubsectorSlices = listSubsectorSlicesForSector(
    pageData.subsector_day,
    selectedSectorName,
  );
  sectorPieChart = renderWeightReturnPie(
    sectorPie.canvas,
    pageData.sector_day,
    (sectorName) => {
      updateSubsectorPie(pageData.subsector_day, sectorName, topMovers.canvas);
      selectLineChartSector(sectorName);
    },
    selectedSectorName,
  );
  subsectorPieChart = renderWeightReturnPie(
    subsectorPie.canvas,
    initialSubsectorSlices,
    (subsectorName) => {
      updateTopMoversCard(pageData.subsector_day, subsectorName, topMovers.canvas);
    },
    selectedSubsectorName,
  );
  updateTopMoversCard(pageData.subsector_day, selectedSubsectorName, topMovers.canvas);
  refreshPerformersBarChart();
  refreshPerformersHistoryChart();
  refreshHistoricalLineChart();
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
