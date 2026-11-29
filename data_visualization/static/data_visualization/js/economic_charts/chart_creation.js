// ==========================================
// Chart Creation
// ==========================================

function createEconomicChart(category, subcategory, data, colorByLabel) {
  const allPeriods = new Set();
  data.forEach((item) => {
    allPeriods.add(item.period);
  });
  const sortedPeriods = Array.from(allPeriods).sort((a, b) =>
    a.localeCompare(b)
  );

  const uniqueIndicatorNames = [...new Set(data.map((item) => item.indicator_name))];
  const datasets = [];

  uniqueIndicatorNames.forEach((indicatorName, index) => {
    const indicatorData = data.filter((item) => item.indicator_name === indicatorName);
    const dataMap = {};
    let unitLabel = "";
    indicatorData.forEach((d) => {
      dataMap[d.period] = d.data_value;
      if (!unitLabel && d.unit_label) {
        unitLabel = d.unit_label;
      }
    });
    const values = sortedPeriods.map((period) => {
      return dataMap[period] !== undefined ? dataMap[period] : null;
    });

    const seriesColor =
      colorByLabel &&
      Object.prototype.hasOwnProperty.call(colorByLabel, indicatorName)
        ? colorByLabel[indicatorName]
        : getSeriesColor(category, subcategory, index, indicatorName);
    datasets.push({
      label: indicatorName,
      data: values,
      unitLabel,
      borderColor: seriesColor,
      backgroundColor: seriesColor.replace("rgb(", "rgba(").replace(")", ", 0.1)"),
      tension: 0.3,
      fill: false,
      pointRadius: 3,
      spanGaps: false,
    });
  });

  return {
    labels: sortedPeriods,
    datasets: datasets,
  };
}

function renderCrossRegionCountryLegend() {
  const legendHost = document.getElementById("cross-region-country-legend");
  if (!legendHost) {
    return;
  }
  const isCrossRegion = currentRegion === "Cross-Region";
  legendHost.hidden = !isCrossRegion;
  legendHost.innerHTML = "";
  if (!isCrossRegion) {
    return;
  }
  const selectedCountryCodes = new Set(
    pendingCountries.length > 0 ? pendingCountries : selectedCountriesRaw
  );
  const countriesToShow = availableCrossRegionCountries.filter((country) =>
    selectedCountryCodes.has(country.code)
  );
  countriesToShow.forEach((country) => {
    const legendItem = document.createElement("div");
    legendItem.className = "cross-region-country-legend-item";
    const swatch = document.createElement("span");
    swatch.className = "cross-region-country-legend-swatch";
    swatch.style.backgroundColor =
      CROSS_REGION_COUNTRY_COLORS[country.label] ||
      CHART_SERIES_COLORS[0];
    const label = document.createElement("span");
    label.className = "cross-region-country-legend-label";
    label.textContent = country.label;
    legendItem.appendChild(swatch);
    legendItem.appendChild(label);
    legendHost.appendChild(legendItem);
  });
}

// Multi-series line hover: only the nearest curve point, not every series at that date.
const NEAREST_POINT_HOVER = {
  mode: "nearest",
  intersect: false,
  axis: "xy",
};

function getLineChartTooltipCallbacks() {
  return {
    label(context) {
      const value = context.parsed.y;
      if (value === null || value === undefined) {
        return context.dataset.label || "";
      }
      const unitLabel = context.dataset.unitLabel || "";
      const formattedValue =
        typeof value === "number" ? value.toLocaleString(undefined, {
          maximumFractionDigits: 2,
        }) : value;
      if (!unitLabel) {
        return `${context.dataset.label}: ${formattedValue}`;
      }
      return `${context.dataset.label}: ${formattedValue} ${unitLabel}`;
    },
  };
}

function getLineChartTooltipOptions() {
  return {
    ...NEAREST_POINT_HOVER,
    callbacks: getLineChartTooltipCallbacks(),
  };
}

function buildSelectedSeriesDescriptions(selectedEntries) {
  const descriptions = [];
  const seenSeriesLabels = new Set();
  selectedEntries.forEach((rawEntry) => {
    const parsed = parseIndicatorEntry(rawEntry);
    if (!parsed || !parsed.seriesLabel || seenSeriesLabels.has(parsed.seriesLabel)) {
      return;
    }
    seenSeriesLabels.add(parsed.seriesLabel);
    const displayName = displayNameBySeriesLabel[parsed.seriesLabel] || parsed.seriesLabel;
    const description = descriptionBySeriesKey[parsed.seriesLabel] || "";
    descriptions.push({
      name: displayName,
      description: description.trim(),
    });
  });
  return descriptions;
}

function buildCrossRegionChartTitle(subcategory, selectedEntries) {
  // Title carries the series label and mode so the legend can stay country-only.
  const indicatorParts = [];
  const seenKeys = new Set();
  selectedEntries.forEach((rawEntry) => {
    const parsed = parseIndicatorEntry(rawEntry);
    if (!parsed || !parsed.seriesLabel) {
      return;
    }
    const dedupeKey = `${parsed.seriesLabel}|${parsed.mode}`;
    if (seenKeys.has(dedupeKey)) {
      return;
    }
    seenKeys.add(dedupeKey);
    const seriesDisplayLabel =
      displayNameBySeriesLabel[parsed.seriesLabel] ||
      String(parsed.seriesLabel).split("|").pop();
    if (parsed.mode === "Raw") {
      indicatorParts.push(seriesDisplayLabel);
      return;
    }
    const modeLabel = CHART_SERIES_MODE_LABELS[parsed.mode] || parsed.mode;
    indicatorParts.push(`${seriesDisplayLabel} (${modeLabel})`);
  });
  if (indicatorParts.length === 0) {
    return subcategory;
  }
  return `${subcategory}: ${indicatorParts.join(", ")}`;
}

function positionChartInfoPanel(infoPanel, infoButton) {
  const viewportPadding = 8;
  const maxWidth = Math.min(352, window.innerWidth - viewportPadding * 2);
  infoPanel.style.position = "fixed";
  infoPanel.style.width = `${maxWidth}px`;
  infoPanel.style.maxWidth = `${maxWidth}px`;
  infoPanel.style.left = "0px";
  infoPanel.style.top = "0px";
  infoPanel.style.right = "auto";
  infoPanel.style.bottom = "auto";

  const buttonRect = infoButton.getBoundingClientRect();
  const panelRect = infoPanel.getBoundingClientRect();
  let left = buttonRect.right - panelRect.width;
  let top = buttonRect.bottom + 6;
  if (left < viewportPadding) {
    left = viewportPadding;
  }
  if (left + panelRect.width > window.innerWidth - viewportPadding) {
    left = Math.max(
      viewportPadding,
      window.innerWidth - viewportPadding - panelRect.width
    );
  }
  if (top + panelRect.height > window.innerHeight - viewportPadding) {
    top = Math.max(
      viewportPadding,
      buttonRect.top - panelRect.height - 6
    );
  }
  infoPanel.style.left = `${left}px`;
  infoPanel.style.top = `${top}px`;
}

function collectComparabilityWarnings(selectedEntries) {
  /** Unique non-empty Cross-Region comparability notes for the selection. */
  const warnings = [];
  const seenWarnings = new Set();
  (selectedEntries || []).forEach((rawEntry) => {
    const parsed = parseIndicatorEntry(rawEntry);
    if (!parsed || !parsed.seriesLabel) {
      return;
    }
    const seriesLabel = parsed.seriesLabel;
    const warning = (comparabilityWarningBySeriesKey[seriesLabel] || "").trim();
    if (!warning || seenWarnings.has(warning)) {
      return;
    }
    seenWarnings.add(warning);
    warnings.push({ name: seriesLabel, warning });
  });
  return warnings;
}

function attachChartInfoButton(chartCard, descriptions, selectedEntries) {
  const warnings = collectComparabilityWarnings(selectedEntries);
  if ((!descriptions || descriptions.length === 0) && warnings.length === 0) {
    return;
  }

  const infoWrapper = document.createElement("div");
  infoWrapper.className = "chart-info-wrapper";

  if (warnings.length > 0) {
    const warningButton = document.createElement("button");
    warningButton.type = "button";
    warningButton.className = "chart-comparability-warning";
    warningButton.setAttribute(
      "aria-label",
      "Cross-region comparability warning"
    );
    warningButton.textContent = "!";
    const tooltip = document.createElement("div");
    tooltip.className = "chart-comparability-warning-tooltip";
    tooltip.textContent = warnings
      .map((entry) => `${entry.name}: ${entry.warning}`)
      .join("\n\n");
    warningButton.appendChild(tooltip);
    infoWrapper.appendChild(warningButton);
  }

  if (descriptions && descriptions.length > 0) {
    const infoButton = document.createElement("button");
    infoButton.type = "button";
    infoButton.className = "chart-info-button";
    infoButton.setAttribute("aria-label", "Show selected series descriptions");
    infoButton.textContent = "i";

    const infoPanel = document.createElement("div");
    infoPanel.className = "chart-info-panel";
    infoPanel.hidden = true;

    descriptions.forEach((entry) => {
      const block = document.createElement("div");
      block.className = "chart-info-entry";
      const title = document.createElement("div");
      title.className = "chart-info-entry-title";
      title.textContent = entry.name;
      block.appendChild(title);
      const body = document.createElement("div");
      body.className = "chart-info-entry-body";
      body.textContent = entry.description || "No description available.";
      block.appendChild(body);
      infoPanel.appendChild(block);
    });

    infoButton.addEventListener("click", (event) => {
      event.stopPropagation();
      const willOpen = infoPanel.hidden;
      document.querySelectorAll(".chart-info-panel").forEach((panel) => {
        panel.hidden = true;
      });
      if (willOpen) {
        infoPanel.hidden = false;
        positionChartInfoPanel(infoPanel, infoButton);
      }
    });

    document.addEventListener("click", (event) => {
      if (!infoWrapper.contains(event.target)) {
        infoPanel.hidden = true;
      }
    });

    infoWrapper.appendChild(infoButton);
    infoWrapper.appendChild(infoPanel);
  }

  const chartHeader = chartCard.querySelector(".chart-header");
  if (chartHeader) {
    chartHeader.appendChild(infoWrapper);
  } else {
    chartCard.appendChild(infoWrapper);
  }
}

