function getCsrfToken() {
  const input = document.querySelector("[name=csrfmiddlewaretoken]");
  if (input && input.value) {
    return input.value;
  }
  const match = document.cookie.match(/(?:^|; )csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

function getCellClass(value) {
  if (value > 2.5) {
    return "table-change-positive";
  } else if (value > 0) {
    return "table-change-slightly-positive";
  } else if (value < -2.5) {
    return "table-change-negative";
  } else if (value < 0) {
    return "table-change-slightly-negative";
  }
  return "";
}

function getFxMetricsCellClass(value) {
  if (value > -0.15 && value < 0.15) {
    return "";
  } else if (value >= 0.75) {
    return "table-change-positive";
  } else if (value >= 0.15) {
    return "table-change-slightly-positive";
  } else if (value <= -0.75) {
    return "table-change-negative";
  } else if (value <= -0.15) {
    return "table-change-slightly-negative";
  }
  return "";
}

function getFxCurrencyMetrics() {
  const metricsElement = document.getElementById("fx-currency-metrics-data");
  if (!metricsElement) {
    return null;
  }
  try {
    return JSON.parse(metricsElement.textContent);
  } catch (error) {
    return null;
  }
}

function formatFxMetricValue(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "—";
  }
  return Number(value).toFixed(2);
}

function renderFxCurrencyMetrics() {
  const metrics = getFxCurrencyMetrics();
  const header = document.getElementById("fxMetricsHeader");
  const body = document.getElementById("fxMetricsBody");
  if (!metrics || !Array.isArray(metrics) || !header || !body) {
    return false;
  }

  const headerRow = document.createElement("tr");
  ["", "Strength", "RMS", "Dispersion", "Coherence"].forEach(label => {
    const th = document.createElement("th");
    th.textContent = label;
    headerRow.appendChild(th);
  });
  header.appendChild(headerRow);

  metrics.forEach(metricRow => {
    const row = document.createElement("tr");
    const currencyHeader = document.createElement("th");
    currencyHeader.textContent = metricRow.currency;
    row.appendChild(currencyHeader);

    const metricsColumns = [
      { key: "signed_strength" },
      { key: "rms_log" },
      { key: "dispersion" },
      { key: "directional_coherence" },
    ];
    metricsColumns.forEach(column => {
      const cell = document.createElement("td");
      const value = metricRow[column.key];
      cell.textContent = formatFxMetricValue(value);
      if (value !== null && value !== undefined && !Number.isNaN(Number(value))) {
        cell.className = getFxMetricsCellClass(Number(value));
      }
      row.appendChild(cell);
    });
    body.appendChild(row);
  });
  return true;
}

function renderFxMatrix() {
  const container = document.getElementById("fxMatrixContainer");
  const header = document.getElementById("fxMatrixHeader");
  const body = document.getElementById("fxMatrixBody");
  if (!container) {
    return;
  }

  let renderedHeatmap = false;
  if (window.fxMatrix && window.fxMatrixOrder && header && body) {
    const headerRow = document.createElement("tr");
    const emptyHeader = document.createElement("th");
    headerRow.appendChild(emptyHeader);

    window.fxMatrixOrder.forEach(currency => {
      const th = document.createElement("th");
      th.textContent = currency;
      headerRow.appendChild(th);
    });
    header.appendChild(headerRow);

    const matrixMap = {};
    window.fxMatrix.forEach(row => {
      matrixMap[row.currency] = row;
    });

    window.fxMatrixOrder.forEach(baseCurrency => {
      const row = document.createElement("tr");
      const currencyHeader = document.createElement("th");
      currencyHeader.textContent = baseCurrency;
      row.appendChild(currencyHeader);

      window.fxMatrixOrder.forEach(quoteCurrency => {
        const cell = document.createElement("td");
        const value =
          baseCurrency === quoteCurrency
            ? 0
            : matrixMap[baseCurrency]?.[quoteCurrency] || 0;
        cell.textContent = value.toFixed(2);
        cell.className = getCellClass(value);
        row.appendChild(cell);
      });

      body.appendChild(row);
    });
    renderedHeatmap = true;
  }

  const renderedMetrics = renderFxCurrencyMetrics();
  if (renderedHeatmap || renderedMetrics) {
    container.style.display = "block";
  }
}

function escapeHtml(text) {
  return String(text)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function getRecapChangeClass(value, unit) {
  const normalized = String(unit || "").toLowerCase();
  const strong = normalized === "bps" ? 5 : 2.5;
  if (value > strong) {
    return "daily-recap-change-positive";
  }
  if (value > 0) {
    return "daily-recap-change-slightly-positive";
  }
  if (value < -strong) {
    return "daily-recap-change-negative";
  }
  if (value < 0) {
    return "daily-recap-change-slightly-negative";
  }
  return "";
}

function colorizeChanges(html) {
  const withNumericChanges = html.replace(
    /\(([+-]?\d+(?:\.\d+)?)\s*(%|bps|pts)((?:\s+[^)]*)?)\)/gi,
    (match, number, unit, suffix) => {
      const value = Number(number);
      if (Number.isNaN(value)) {
        return match;
      }
      const className = getRecapChangeClass(value, unit);
      if (!className) {
        return match;
      }
      const colored = `<span class="daily-recap-change ${className}">${number}${unit}</span>`;
      return `(${colored}${suffix || ""})`;
    }
  );
  // Unchanged levels in summary prose — same visual role as +/- coloring.
  return withNumericChanges.replace(
    /\(unch\)/gi,
    "<span class=\"daily-recap-change daily-recap-change-unchanged\">(unch)</span>"
  );
}

function formatBulletLine(line) {
  const bullet = line.replace(/^[-*]\s+/, "");
  const bolded = bullet.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const withLinks = bolded.replace(
    /\[(.+?)\]\((https?:\/\/[^\s)]+)\)/g,
    "<a href=\"$2\" target=\"_blank\" rel=\"noopener noreferrer\">$1</a>"
  );
  const subtitleMatch = withLinks.match(/^([^:<]{1,80}):\s*(.*)$/);
  if (subtitleMatch) {
    const subtitle = subtitleMatch[1].replace(/<\/?strong>/g, "");
    return `<li><strong>${subtitle}:</strong> ${subtitleMatch[2]}</li>`;
  }
  return `<li>${withLinks}</li>`;
}

function simpleMarkdownToHtml(markdown) {
  const escaped = escapeHtml(markdown || "");
  const lines = escaped.split("\n");
  const parts = [];
  let inList = false;

  const closeList = () => {
    if (inList) {
      parts.push("</ul>");
      inList = false;
    }
  };

  lines.forEach((line) => {
    const trimmed = line.trim();
    if (/^[-*]\s+/.test(trimmed)) {
      if (!inList) {
        parts.push("<ul>");
        inList = true;
      }
      parts.push(formatBulletLine(trimmed));
      return;
    }
    closeList();
    if (!trimmed) {
      return;
    }
    let html = trimmed
      .replace(/^### (.+)$/, "<h4>$1</h4>")
      .replace(/^## (.+)$/, "<h3>$1</h3>")
      .replace(/^# (.+)$/, "<h2>$1</h2>")
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(
        /\[(.+?)\]\((https?:\/\/[^\s)]+)\)/g,
        "<a href=\"$2\" target=\"_blank\" rel=\"noopener noreferrer\">$1</a>"
      );
    if (!/^<h[2-4]>/.test(html)) {
      html = `<p>${html}</p>`;
    }
    parts.push(html);
  });
  closeList();
  return colorizeChanges(parts.join(""));
}

function buildRecapSection(title, content) {
  if (!content || !String(content).trim()) {
    return "";
  }
  return (
    "<section class=\"daily-recap-section\">" +
    `<h3 class="daily-recap-section-title">${escapeHtml(title)}</h3>` +
    `<div class="daily-recap-section-body">${simpleMarkdownToHtml(content)}</div>` +
    "</section>"
  );
}

function sourceLabelFromUrl(url) {
  try {
    const host = new URL(url).hostname.replace(/^www\./, "");
    const label = host.split(".")[0] || "Source";
    return label.charAt(0).toUpperCase() + label.slice(1);
  } catch (err) {
    return "Source";
  }
}

const ARTICLE_SOURCE_REGION_ORDER = ["GLOBAL", "US", "EU", "FR", "JP"];
const ARTICLE_SOURCE_REGION_LABELS = {
  GLOBAL: "Global",
  US: "US",
  EU: "EU",
  FR: "FR",
  JP: "JP",
};

function buildArticleSourcesSection(sourceUrls) {
  const entries = (Array.isArray(sourceUrls) ? sourceUrls : [])
    .map((item) => {
      if (typeof item === "string") {
        return { url: item, regions: [], label: sourceLabelFromUrl(item) };
      }
      if (!item || !item.url) {
        return null;
      }
      const regions = Array.isArray(item.regions)
        ? item.regions.map((region) => String(region || "").toUpperCase())
        : item.region
          ? [String(item.region).toUpperCase()]
          : [];
      return {
        url: item.url,
        regions,
        label: item.label || sourceLabelFromUrl(item.url),
      };
    })
    .filter(Boolean);
  if (!entries.length) {
    return "";
  }

  const grouped = {};
  ARTICLE_SOURCE_REGION_ORDER.forEach((region) => {
    grouped[region] = [];
  });
  const ungrouped = [];
  entries.forEach((entry) => {
    const matchedRegions = entry.regions.filter((region) => grouped[region]);
    if (!matchedRegions.length) {
      ungrouped.push(entry);
      return;
    }
    matchedRegions.forEach((region) => {
      grouped[region].push(entry);
    });
  });

  const renderItems = (items) =>
    items
      .map((entry) => {
        const name = escapeHtml(entry.label);
        const href = escapeHtml(entry.url);
        return (
          `<li><strong>${name}:</strong> ` +
          `<a href="${href}" target="_blank" rel="noopener noreferrer">${href}</a></li>`
        );
      })
      .join("");

  const subsections = ARTICLE_SOURCE_REGION_ORDER.filter(
    (region) => grouped[region].length > 0
  )
    .map((region) => {
      const heading = escapeHtml(ARTICLE_SOURCE_REGION_LABELS[region] || region);
      return (
        `<h4 class="daily-recap-article-region-title">${heading}</h4>` +
        `<ul>${renderItems(grouped[region])}</ul>`
      );
    })
    .join("");
  const leftover = ungrouped.length ? `<ul>${renderItems(ungrouped)}</ul>` : "";

  return (
    "<section class=\"daily-recap-section daily-recap-article-sources\">" +
    "<h3 class=\"daily-recap-section-title\">Article URL</h3>" +
    `<div class="daily-recap-section-body">${subsections}${leftover}</div>` +
    "</section>"
  );
}

function setRecapExpanded(expanded) {
  const card = document.getElementById("dailyRecapCard");
  const toggle = document.getElementById("dailyRecapToggle");
  const detailEl = getDailyRecapDetailEl();
  const eventsEl = getDailyRecapEventsEl();
  if (!card || !toggle) {
    return;
  }
  card.classList.toggle("is-expanded", expanded);
  toggle.setAttribute("aria-expanded", expanded ? "true" : "false");
  if (detailEl) {
    detailEl.hidden = !expanded;
  }
  if (eventsEl) {
    eventsEl.hidden = !expanded;
  }
}

function renderDailyRecap(data) {
  const card = document.getElementById("dailyRecapCard");
  const titleEl = document.getElementById("dailyRecapTitle");
  const contentEl = getDailyRecapContentEl();
  if (!contentEl) {
    return;
  }

  if (card) {
    card.classList.remove("is-unavailable");
  }
  contentEl.classList.remove("error", "unavailable");
  setDailyRecapActionsEnabled(true);
  if (titleEl) {
    titleEl.textContent = "Daily Market Recap";
  }

  const headline = data.title
    ? `<p class="daily-recap-headline">${escapeHtml(data.title)}</p>`
    : "";
  const summarySection = buildRecapSection("Summary", data.main_summary || "");
  const articleSourcesSection = buildArticleSourcesSection(data.source_urls || []);
  const detailEl = getDailyRecapDetailEl();

  contentEl.innerHTML = headline + summarySection;
  if (detailEl) {
    detailEl.innerHTML =
      buildRecapSection("United States", data.us_summary || "") +
      buildRecapSection("Europe", data.eur_summary || "") +
      buildRecapSection("Japan", data.jp_summary || "") +
      buildRecapSection("Additional", data.additional_summary || "") +
      articleSourcesSection;
  }
  setRecapExpanded(false);
}

function renderDailyRecapError(message) {
  const card = document.getElementById("dailyRecapCard");
  const titleEl = document.getElementById("dailyRecapTitle");
  const contentEl = getDailyRecapContentEl();
  if (card) {
    card.classList.remove("is-unavailable");
  }
  if (titleEl) {
    titleEl.textContent = "Daily Market Recap";
  }
  if (contentEl) {
    contentEl.classList.remove("unavailable");
    contentEl.classList.add("error");
    contentEl.textContent = message;
  }
  const detailEl = getDailyRecapDetailEl();
  if (detailEl) {
    detailEl.innerHTML = "";
  }
  setRecapExpanded(false);
}

async function loadDailyRecap() {
  const contentEl = getDailyRecapContentEl();
  if (!contentEl) {
    return;
  }

  if (!isDayComparisonActive()) {
    renderDailyRecapUnavailableForComparison();
    return;
  }

  const card = document.getElementById("dailyRecapCard");
  if (card) {
    card.classList.remove("is-unavailable");
  }
  contentEl.classList.remove("error", "unavailable");
  setDailyRecapActionsEnabled(true);
  contentEl.textContent = "Loading daily recap…";

  const reportingDate = getReportingDate();
  const params = new URLSearchParams();
  if (reportingDate) {
    params.set("reporting_date", reportingDate);
  }

  try {
    const response = await fetch(`/analysis/daily-recap?${params.toString()}`, {
      headers: { Accept: "application/json" },
    });
    const data = await response.json();
    if (response.status === 404) {
      if (document.getElementById("dailyRecapTitle")) {
        document.getElementById("dailyRecapTitle").textContent = "Daily Market Recap";
      }
      contentEl.classList.remove("error");
      contentEl.style.whiteSpace = "pre-wrap";
      contentEl.textContent =
        "No daily recap for this date yet.\nUse “Generate new recap” to create one.";
      const detailEl = getDailyRecapDetailEl();
      if (detailEl) {
        detailEl.innerHTML = "";
      }
      return;
    }
    if (!response.ok) {
      throw new Error(data.message || data.error || `HTTP ${response.status}`);
    }
    renderDailyRecap(data);
    if (new URLSearchParams(window.location.search).get("open") === "daily") {
      setRecapExpanded(true);
    }
  } catch (err) {
    renderDailyRecapError(`Could not load daily recap: ${err.message}`);
  }
}

function showLoadingModal(message) {
  if (typeof window.showInPageLoader === "function") {
    window.showInPageLoader(message || "Processing request…");
    return;
  }
  const modal = document.getElementById("loading-modal-overlay");
  const textEl = document.getElementById("loading-modal-text");
  if (textEl && message) {
    textEl.textContent = message;
  }
  if (modal) {
    modal.classList.add("active");
  }
}

function hideLoadingModal() {
  if (typeof window.hideInPageLoader === "function") {
    window.hideInPageLoader();
  }
  const modal = document.getElementById("loading-modal-overlay");
  if (modal) {
    modal.classList.remove("active");
  }
}

function openGenerateRecapConfirm() {
  if (!isDayComparisonActive()) {
    renderDailyRecapUnavailableForComparison();
    return;
  }
  const reportingDate = getReportingDate();
  if (!reportingDate) {
    renderDailyRecapError("Select a Target Date before generating a recap.");
    return;
  }
  const messageEl = document.getElementById("generateRecapConfirmMessage");
  if (messageEl) {
    messageEl.textContent =
      `Generate a new daily market recap for ${reportingDate}? ` +
      "This will run in the background and may take a while. You can keep using the site. " +
      "A notice will appear when the recap is ready.";
  }
  const modal = document.getElementById("generate-recap-confirm-overlay");
  if (modal) {
    modal.classList.add("active");
  }
}

function closeGenerateRecapConfirm() {
  const modal = document.getElementById("generate-recap-confirm-overlay");
  if (modal) {
    modal.classList.remove("active");
  }
}

function buildDailyRecapJobHref(reportingDate) {
  const href = new URL("/market-recap/", window.location.origin);
  href.searchParams.set("reference_date", reportingDate);
  const previousDate = document.getElementById("previous_date");
  if (previousDate && previousDate.value) {
    href.searchParams.set("previous_date", previousDate.value);
  }
  href.searchParams.set("open", "daily");
  return `${href.pathname}${href.search}`;
}

async function generateDailyRecap() {
  const reportingDate = getReportingDate();
  if (!reportingDate) {
    renderDailyRecapError("Select a Target Date before generating a recap.");
    return;
  }

  closeGenerateRecapConfirm();
  try {
    const response = await fetch("/analysis/daily-recap/generate", {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
        "X-CSRFToken": getCsrfToken(),
      },
      body: JSON.stringify({
        reporting_date: reportingDate,
        force: true,
      }),
    });
    const data = await response.json();
    if (!response.ok || !data.request_id) {
      throw new Error(data.message || data.error || `HTTP ${response.status}`);
    }
    window.trackLlmAnalysisJob({
      requestId: data.request_id,
      label: `Daily recap for ${reportingDate}`,
      runningMessage: "Generating daily recap…",
      href: buildDailyRecapJobHref(reportingDate),
    });
    if (data.already_running && typeof window.notifyLlmJobAlreadyRunning === "function") {
      window.notifyLlmJobAlreadyRunning({
        title: "Already running",
        requestId: data.request_id,
        message:
          "This daily recap is already being generated. Request id: " +
          data.request_id,
      });
    }
  } catch (err) {
    renderDailyRecapError(`Could not queue the daily recap: ${err.message}`);
  }
}

const PROPOSAL_FIELD_LABELS = {
  title: "Title",
  main_summary: "Summary",
  us_summary: "Summary for US region",
  eur_summary: "Summary for EU region",
  jp_summary: "Summary for Japan region",
  additional_summary: "Additional summary",
};
