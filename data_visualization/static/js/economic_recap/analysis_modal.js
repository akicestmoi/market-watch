function getEconomicAnalysisCsrfToken() {
  const input = document.querySelector("[name=csrfmiddlewaretoken]");
  if (input && input.value) {
    return input.value;
  }
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function getEconomicAnalysisOptions() {
  return window.economicAnalysisJSON || {
    locations: ["US", "FR", "JP"],
    today_year: new Date().getFullYear(),
    today_quarter: Math.floor(new Date().getMonth() / 3) + 1,
  };
}

function getSelectedEconomicRegion() {
  const active = document.querySelector(".region-btn.active");
  return active ? active.getAttribute("data-region") : "US";
}

function getQuarterBefore(year, quarter, quartersBack) {
  const index = year * 4 + (quarter - 1) - quartersBack;
  return {
    year: Math.floor(index / 4),
    quarter: ((index % 4) + 4) % 4 + 1,
  };
}

function getAnalysisCoverage(horizon) {
  const options = getEconomicAnalysisOptions();
  const todayYear = options.today_year;
  const todayQuarter = options.today_quarter;
  const asOf = typeof economicRecapAsOfState === "undefined"
    ? {}
    : economicRecapAsOfState;
  const laggedQuarter = getQuarterBefore(todayYear, todayQuarter, 2);
  const previousQuarter = getQuarterBefore(todayYear, todayQuarter, 1);
  const laggedYearlyYear = todayQuarter === 1 ? todayYear - 2 : todayYear - 1;
  const isLatest = asOf.year == null;
  const isPreviousQuarter =
    asOf.month == null &&
    asOf.quarter != null &&
    asOf.year === previousQuarter.year &&
    asOf.quarter === previousQuarter.quarter;

  if (isLatest || isPreviousQuarter) {
    if (horizon === "yearly") {
      return { year: laggedYearlyYear, quarter: null };
    }
    return { year: laggedQuarter.year, quarter: laggedQuarter.quarter };
  }
  if (asOf.month != null) {
    const quarter = Math.floor((asOf.month - 1) / 3) + 1;
    return horizon === "yearly"
      ? { year: asOf.year, quarter: null }
      : { year: asOf.year, quarter: quarter };
  }
  if (asOf.quarter != null) {
    return horizon === "yearly"
      ? { year: asOf.year, quarter: null }
      : { year: asOf.year, quarter: asOf.quarter };
  }
  return horizon === "yearly"
    ? { year: asOf.year, quarter: null }
    : { year: asOf.year, quarter: 1 };
}

function formatAnalysisCoverage(horizon, coverage) {
  if (horizon === "yearly") {
    return String(coverage.year);
  }
  return coverage.year + " Q" + coverage.quarter;
}

function appendAnalysisSection(body, titleText, blocks) {
  const section = document.createElement("section");
  section.className = "economic-analysis-section";
  const title = document.createElement("h3");
  title.className = "economic-analysis-section-title";
  title.textContent = titleText;
  section.append(title);
  blocks.forEach(function (block) {
    section.append(block);
  });
  body.append(section);
}

function isEconomicAnalysisBlock(block) {
  return Boolean(
    block &&
      typeof block.subtitle === "string" &&
      typeof block.summary === "string" &&
      Array.isArray(block.themes)
  );
}

function renderPillarBlocks(pillar) {
  const subtitle = document.createElement("h4");
  subtitle.className = "economic-analysis-block-subtitle";
  subtitle.textContent = (pillar && pillar.subtitle) || "";
  const summary = document.createElement("p");
  summary.className = "economic-analysis-prose";
  summary.textContent = (pillar && pillar.summary) || "";
  const list = document.createElement("ul");
  list.className = "economic-analysis-themes";
  ((pillar && pillar.themes) || []).forEach(function (theme) {
    const item = document.createElement("li");
    const themeTitle = document.createElement("strong");
    themeTitle.textContent = (theme.subtitle || "") + ": ";
    item.append(themeTitle, document.createTextNode(theme.content || ""));
    list.append(item);
  });
  return [subtitle, summary, list];
}

function isEconomicAnalysisReport(analysis) {
  return Boolean(
    analysis &&
      isEconomicAnalysisBlock(analysis.overview) &&
      isEconomicAnalysisBlock(analysis.macro) &&
      isEconomicAnalysisBlock(analysis.households) &&
      isEconomicAnalysisBlock(analysis.businesses) &&
      isEconomicAnalysisBlock(analysis.government) &&
      isEconomicAnalysisBlock(analysis.risks)
  );
}

function renderEconomicAnalysisReport(analysis) {
  const body = document.getElementById("economic-analysis-body");
  body.replaceChildren();
  if (!analysis) {
    return;
  }
  appendAnalysisSection(body, "Overview", renderPillarBlocks(analysis.overview));
  const pillars = [
    ["Macroeconomics", analysis.macro],
    ["Households", analysis.households],
    ["Businesses", analysis.businesses],
    ["Government", analysis.government],
  ];
  pillars.forEach(function (pillar) {
    appendAnalysisSection(body, pillar[0], renderPillarBlocks(pillar[1]));
  });
  appendAnalysisSection(body, "Risks", renderPillarBlocks(analysis.risks));
}

function setEconomicAnalysisStatus(message) {
  document.getElementById("economic-analysis-status").textContent = message;
}

async function loadEconomicAnalysis(horizon, coverage) {
  const region = getSelectedEconomicRegion();
  const options = getEconomicAnalysisOptions();
  if (options.locations.indexOf(region) === -1) {
    setEconomicAnalysisStatus("There is no economic analysis for " + region + ".");
    document.getElementById("economic-analysis-body").replaceChildren();
    return;
  }
  const params = new URLSearchParams({
    location: region,
    horizon: horizon,
    year: String(coverage.year),
  });
  if (horizon === "quarterly") {
    params.set("quarter", String(coverage.quarter));
  }
  setEconomicAnalysisStatus("Loading recap…");
  const response = await fetch("/analysis/economic-recap?" + params.toString());
  if (response.status === 404) {
    setEconomicAnalysisStatus("No recap has been generated for this period.");
    document.getElementById("economic-analysis-body").replaceChildren();
    return;
  }
  if (!response.ok) {
    setEconomicAnalysisStatus("Could not load the recap.");
    return;
  }
  const payload = await response.json();
  if (!isEconomicAnalysisReport(payload.analysis)) {
    setEconomicAnalysisStatus(
      "This recap uses an outdated shape. Generate it again to refresh."
    );
    document.getElementById("economic-analysis-body").replaceChildren();
    return;
  }
  setEconomicAnalysisStatus("");
  renderEconomicAnalysisReport(payload.analysis);
}

let pendingEconomicAnalysis = null;

function openEconomicAnalysisConfirm(horizon, coverage) {
  const region = getSelectedEconomicRegion();
  const label = formatAnalysisCoverage(horizon, coverage);
  const horizonLabel = horizon === "yearly" ? "yearly" : "quarterly";
  document.getElementById("economic-analysis-confirm-message").textContent =
    "Generate the " + horizonLabel + " recap for " + region + " " + label +
    "? This will run in the background and may take a while. You can keep using the site. " +
    "A notice will appear when the recap is ready.";
  pendingEconomicAnalysis = { horizon: horizon, coverage: coverage };
  document.getElementById("economic-analysis-confirm").hidden = false;
}

function closeEconomicAnalysisConfirm() {
  pendingEconomicAnalysis = null;
  document.getElementById("economic-analysis-confirm").hidden = true;
}

function buildEconomicRecapJobHref(region, horizon, coverage) {
  const href = new URL("/economic-recap/", window.location.origin);
  href.searchParams.set("region", region);
  href.searchParams.set("as_of_year", String(coverage.year));
  if (horizon === "quarterly" && coverage.quarter != null) {
    href.searchParams.set("as_of_quarter", String(coverage.quarter));
  }
  href.searchParams.set("open_analysis", horizon);
  return `${href.pathname}${href.search}`;
}

async function generateEconomicAnalysis(horizon, coverage) {
  const region = getSelectedEconomicRegion();
  setEconomicAnalysisStatus("Queued. This runs in the background.");
  const body = { location: region, horizon: horizon, year: coverage.year };
  if (horizon === "quarterly") {
    body.quarter = coverage.quarter;
  }
  try {
    const response = await fetch("/analysis/economic-recap/generate", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": getEconomicAnalysisCsrfToken(),
      },
      body: JSON.stringify(body),
    });
    const payload = await response.json();
    if (!response.ok || !payload.request_id) {
      setEconomicAnalysisStatus("Could not queue the recap.");
      return false;
    }
    const label = horizon === "yearly"
      ? region + " yearly recap " + coverage.year
      : region + " quarterly recap " + coverage.year + " Q" + coverage.quarter;
    window.trackLlmAnalysisJob({
      requestId: payload.request_id,
      label: label,
      runningMessage: "Generating economic recap…",
      href: buildEconomicRecapJobHref(region, horizon, coverage),
    });
    if (payload.already_running && typeof window.notifyLlmJobAlreadyRunning === "function") {
      window.notifyLlmJobAlreadyRunning({
        title: "Already running",
        requestId: payload.request_id,
        message:
          "This economic recap is already being generated. Request id: " +
          payload.request_id,
      });
      setEconomicAnalysisStatus(
        "Already running. Request id: " + payload.request_id + "."
      );
      return true;
    }
    setEconomicAnalysisStatus("Queued. A notice will appear when the recap is ready.");
    return true;
  } catch (_error) {
    setEconomicAnalysisStatus("Could not queue the recap.");
    return false;
  }
}

function openEconomicAnalysisModal(horizon) {
  const modal = document.getElementById("economic-analysis-modal");
  const region = getSelectedEconomicRegion();
  const coverage = getAnalysisCoverage(horizon);
  modal.dataset.horizon = horizon;
  const horizonLabel = horizon === "yearly" ? "Annual" : "Quarterly";
  const coverageLabel = formatAnalysisCoverage(horizon, coverage);
  document.getElementById("economic-analysis-title").textContent =
    horizonLabel + " Economic Analysis (" + region + " - " + coverageLabel + ")";
  modal.hidden = false;
  loadEconomicAnalysis(horizon, coverage);
}

document.querySelectorAll(".analysis-open-btn").forEach(function (button) {
  button.addEventListener("click", function () {
    openEconomicAnalysisModal(button.dataset.horizon);
  });
});

document.getElementById("economic-analysis-close").addEventListener("click", function () {
  document.getElementById("economic-analysis-modal").hidden = true;
});

document.getElementById("economic-analysis-modal").addEventListener("click", function (event) {
  if (event.target === event.currentTarget) {
    event.currentTarget.hidden = true;
  }
});

document.getElementById("economic-analysis-generate").addEventListener("click", function () {
  const horizon = document.getElementById("economic-analysis-modal").dataset.horizon;
  openEconomicAnalysisConfirm(horizon, getAnalysisCoverage(horizon));
});

document.getElementById("economic-analysis-confirm-ok").addEventListener("click", async function () {
  if (!pendingEconomicAnalysis) {
    return;
  }
  const horizon = pendingEconomicAnalysis.horizon;
  const coverage = pendingEconomicAnalysis.coverage;
  closeEconomicAnalysisConfirm();
  const queued = await generateEconomicAnalysis(horizon, coverage);
  if (queued) {
    document.getElementById("economic-analysis-modal").hidden = true;
  }
});

document.getElementById("economic-analysis-confirm-cancel").addEventListener("click", closeEconomicAnalysisConfirm);
document.getElementById("economic-analysis-confirm-close").addEventListener("click", closeEconomicAnalysisConfirm);
document.getElementById("economic-analysis-confirm").addEventListener("click", function (event) {
  if (event.target === event.currentTarget) {
    closeEconomicAnalysisConfirm();
  }
});

const openAnalysis = new URLSearchParams(window.location.search).get("open_analysis");
if (openAnalysis === "quarterly" || openAnalysis === "yearly") {
  openEconomicAnalysisModal(openAnalysis);
}
