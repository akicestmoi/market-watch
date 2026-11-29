
function getCompositionLocationData(panel, locationCode) {
  const byLocation = panel.by_location || {};
  return byLocation[locationCode] || null;
}

function getCompositionState(panel) {
  const panelId = panel.panel_id;
  const existingState = compositionStateByPanel[panelId];
  if (existingState) {
    return existingState;
  }
  const availableLocations = Array.isArray(panel.available_locations)
    ? panel.available_locations
    : [];
  const defaultLocation =
    typeof panel.default_location === "string" &&
    panel.by_location &&
    panel.by_location[panel.default_location]
      ? panel.default_location
      : availableLocations.length > 0
        ? availableLocations[0].code
        : "";
  const locationData = getCompositionLocationData(panel, defaultLocation);
  const defaultMode =
    locationData && typeof locationData.default_breakdown_mode === "string"
      ? locationData.default_breakdown_mode
      : "Share";
  const defaultSeriesLabels =
    locationData && Array.isArray(locationData.default_selected_series_labels)
      ? [...locationData.default_selected_series_labels]
      : [];
  const defaultPieGranularity =
    locationData && typeof locationData.default_pie_granularity === "string"
      ? locationData.default_pie_granularity
      : "quarter";
  compositionStateByPanel[panelId] = {
    locationCode: defaultLocation,
    breakdownMode: defaultMode,
    selectedSeriesLabels: defaultSeriesLabels,
    pieGranularity: defaultPieGranularity,
    piePeriod: "",
  };
  return compositionStateByPanel[panelId];
}

function filterCompositionLineData(lineData, selectedSeriesLabels) {
  const selectedSeriesLabelSet = new Set(selectedSeriesLabels);
  return (lineData || []).filter((point) =>
    selectedSeriesLabelSet.has(point.indicator_name)
  );
}

function renderCompositionLineChart(
  panel,
  canvas,
  locationData,
  selectedSeriesLabels,
  breakdownMode
) {
  const lineDataByMode = locationData.line_data_by_mode || {};
  const lineData = lineDataByMode[breakdownMode] || [];
  const axisLabelByMode = locationData.value_axis_label_by_mode || {};
  const chartData = createEconomicChart(
    panel.category,
    panel.title,
    filterCompositionLineData(lineData, selectedSeriesLabels)
  );
  const slotKey = `composition-line-${panel.panel_id}`;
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
          display: true,
          position: "top",
        },
        tooltip: getLineChartTooltipOptions(),
      },
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: {
          title: {
            display: true,
            text: "Period",
          },
        },
        y: {
          title: {
            display: true,
            text: axisLabelByMode[breakdownMode] || "Share (%)",
          },
        },
      },
    },
  });
}

function formatCompositionSharePercent(share) {
  if (typeof share !== "number") {
    return String(share);
  }
  return `${share.toLocaleString(undefined, { maximumFractionDigits: 1 })}%`;
}

const compositionPieSliceLabelsPlugin = {
  id: "compositionPieSliceLabels",
  afterDatasetsDraw(chart) {
    const dataset = chart.data.datasets[0];
    if (!dataset || !Array.isArray(dataset.data)) {
      return;
    }
    const total = dataset.data.reduce(
      (sum, value) => sum + (typeof value === "number" ? value : 0),
      0
    );
    if (total <= 0) {
      return;
    }
    const meta = chart.getDatasetMeta(0);
    if (!meta || !Array.isArray(meta.data)) {
      return;
    }
    const { ctx } = chart;
    ctx.save();
    ctx.font = "bold 12px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#f1f5f9";
    // Soft dark edge so pale slices still show the white percent.
    ctx.strokeStyle = "rgba(15, 23, 42, 0.45)";
    ctx.lineWidth = 3;
    ctx.lineJoin = "round";
    meta.data.forEach((arc, index) => {
      if (!arc || arc.hidden) {
        return;
      }
      const value = dataset.data[index];
      if (typeof value !== "number" || value <= 0) {
        return;
      }
      const shareOfPie = value / total;
      // Skip labels on tiny slices so text stays readable.
      if (shareOfPie < 0.04) {
        return;
      }
      const angle = (arc.startAngle + arc.endAngle) / 2;
      const innerRadius =
        typeof arc.innerRadius === "number" ? arc.innerRadius : 0;
      const outerRadius =
        typeof arc.outerRadius === "number" ? arc.outerRadius : 0;
      if (!(outerRadius > 0)) {
        return;
      }
      // Pull labels toward the outer rim (further from the pie center).
      const radius = innerRadius + (outerRadius - innerRadius) * 0.62;
      const labelX = arc.x + Math.cos(angle) * radius;
      const labelY = arc.y + Math.sin(angle) * radius;
      const label = formatCompositionSharePercent(value);
      ctx.strokeText(label, labelX, labelY);
      ctx.fillText(label, labelX, labelY);
    });
    ctx.restore();
  },
};

function getCompositionPieSlices(locationData, pieGranularity, periodLabel) {
  const pieByGranularity = locationData.pie_by_period_by_granularity || {};
  const pieByPeriod = pieByGranularity[pieGranularity] || {};
  return pieByPeriod[periodLabel] || [];
}

function renderCompositionPieChart(
  panel,
  canvas,
  locationData,
  pieGranularity,
  periodLabel
) {
  const slices = getCompositionPieSlices(
    locationData,
    pieGranularity,
    periodLabel
  );
  const slotKey = `composition-pie-${panel.panel_id}`;
  if (chartInstances[slotKey]) {
    chartInstances[slotKey].destroy();
  }
  const labels = slices.map((slice) => slice.name);
  const values = slices.map((slice) => slice.share);
  const colors = labels.map((_label, index) => getChartSeriesColor(index));
  chartInstances[slotKey] = new Chart(canvas.getContext("2d"), {
    type: "pie",
    data: {
      labels,
      datasets: [
        {
          data: values,
          backgroundColor: colors,
          borderColor: "#ffffff",
          borderWidth: 1,
        },
      ],
    },
    options: {
      plugins: {
        legend: {
          display: true,
          position: "right",
        },
        tooltip: {
          callbacks: {
            label(context) {
              const value = context.parsed;
              return `${context.label}: ${formatCompositionSharePercent(value)}`;
            },
          },
        },
      },
      responsive: true,
      maintainAspectRatio: false,
    },
    plugins: [compositionPieSliceLabelsPlugin],
  });
}

function buildCompositionSelectionDropdown(panel, state, chartCard, onApply) {
  const selectionContainer = document.createElement("div");
  selectionContainer.className = "indicator-selection-container";
  selectionContainer.id = `composition-${panel.panel_id}-indicator-selection`;

  const dropdownWrapper = document.createElement("div");
  dropdownWrapper.className = "multiselect-dropdown-wrapper";

  const dropdownButton = document.createElement("button");
  dropdownButton.className = "multiselect-dropdown-button";
  dropdownButton.type = "button";

  const dropdownContent = document.createElement("div");
  dropdownContent.className = "multiselect-dropdown-content";
  dropdownContent.style.display = "none";

  const actionButtons = document.createElement("div");
  actionButtons.className = "multiselect-action-buttons";
  const selectAllBtn = document.createElement("button");
  selectAllBtn.className = "multiselect-action-btn";
  selectAllBtn.type = "button";
  selectAllBtn.textContent = "Select All";
  const unselectAllBtn = document.createElement("button");
  unselectAllBtn.className = "multiselect-action-btn";
  unselectAllBtn.type = "button";
  unselectAllBtn.textContent = "Unselect All";
  actionButtons.appendChild(selectAllBtn);
  actionButtons.appendChild(unselectAllBtn);
  dropdownContent.appendChild(actionButtons);

  const checkboxList = document.createElement("div");
  checkboxList.className = "multiselect-checkbox-list";
  dropdownContent.appendChild(checkboxList);

  const validationButtons = document.createElement("div");
  validationButtons.className = "multiselect-validation-buttons";
  const applyBtn = document.createElement("button");
  applyBtn.className = "multiselect-apply-btn";
  applyBtn.type = "button";
  applyBtn.textContent = "Apply";
  const cancelBtn = document.createElement("button");
  cancelBtn.className = "multiselect-cancel-btn";
  cancelBtn.type = "button";
  cancelBtn.textContent = "Cancel";
  validationButtons.appendChild(applyBtn);
  validationButtons.appendChild(cancelBtn);
  dropdownContent.appendChild(validationButtons);

  function syncCheckboxState() {
    const selectedCount = state.selectedSeriesLabels.length;
    dropdownButton.textContent =
      selectedCount > 0
        ? `${selectedCount} indicator${selectedCount > 1 ? "s" : ""} selected`
        : "-- Select Indicators --";
    checkboxList.querySelectorAll("input[type='checkbox']").forEach((checkbox) => {
      checkbox.checked = state.selectedSeriesLabels.includes(checkbox.value);
    });
  }

  function rebuildInfoButton(locationData) {
    const existing = chartCard.querySelector(".chart-info-wrapper");
    if (existing) {
      existing.remove();
    }
    const descriptionBySeriesLabel = {};
    (locationData.multiselect_indicators || []).forEach((indicator) => {
      descriptionBySeriesLabel[indicator.series_label] = indicator.description || "";
    });
    attachChartInfoButton(
      chartCard,
      state.selectedSeriesLabels.map((seriesLabel) => ({
        name: seriesLabel,
        description: descriptionBySeriesLabel[seriesLabel] || "",
      })),
      state.selectedSeriesLabels
    );
  }

  function rebuildCheckboxList(locationData) {
    checkboxList.innerHTML = "";
    (locationData.multiselect_indicators || []).forEach((indicator) => {
      const checkboxItem = document.createElement("div");
      checkboxItem.className = "multiselect-checkbox-item";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.value = indicator.series_label;
      checkbox.id = `composition-${panel.panel_id}-${getSeriesDomId(indicator.series_label)}`;
      const label = document.createElement("label");
      label.htmlFor = checkbox.id;
      label.textContent = indicator.name;
      label.onclick = (event) => event.stopPropagation();
      checkboxItem.appendChild(checkbox);
      checkboxItem.appendChild(label);
      checkboxList.appendChild(checkboxItem);
    });
    syncCheckboxState();
    rebuildInfoButton(locationData);
  }

  dropdownButton.onclick = () => {
    const isOpen = dropdownContent.style.display === "block";
    dropdownContent.style.display = isOpen ? "none" : "block";
    dropdownButton.classList.toggle("active", !isOpen);
    if (!isOpen) {
      syncCheckboxState();
    }
  };

  selectAllBtn.onclick = (event) => {
    event.stopPropagation();
    checkboxList.querySelectorAll("input[type='checkbox']").forEach((checkbox) => {
      checkbox.checked = true;
    });
  };
  unselectAllBtn.onclick = (event) => {
    event.stopPropagation();
    checkboxList.querySelectorAll("input[type='checkbox']").forEach((checkbox) => {
      checkbox.checked = false;
    });
  };
  applyBtn.onclick = (event) => {
    event.stopPropagation();
    const selectedSeriesLabels = [];
    checkboxList.querySelectorAll("input[type='checkbox']").forEach((checkbox) => {
      if (checkbox.checked) {
        selectedSeriesLabels.push(checkbox.value);
      }
    });
    state.selectedSeriesLabels = selectedSeriesLabels;
    syncCheckboxState();
    onApply();
    dropdownContent.style.display = "none";
    dropdownButton.classList.remove("active");
  };
  cancelBtn.onclick = (event) => {
    event.stopPropagation();
    syncCheckboxState();
    dropdownContent.style.display = "none";
    dropdownButton.classList.remove("active");
  };

  document.addEventListener("click", (event) => {
    if (!dropdownWrapper.contains(event.target)) {
      dropdownContent.style.display = "none";
      dropdownButton.classList.remove("active");
    }
  });

  dropdownWrapper.appendChild(dropdownButton);
  dropdownWrapper.appendChild(dropdownContent);
  selectionContainer.appendChild(dropdownWrapper);
  return {
    selectionContainer,
    rebuildCheckboxList,
    rebuildInfoButton,
  };
}

function renderCompositionCard(panel, sectionGrid) {
  const state = getCompositionState(panel);
  const card = document.createElement("div");
  card.className = "chart-card composition-card";

  const header = document.createElement("div");
  header.className = "chart-header";
  const cardTitle = document.createElement("h3");
  cardTitle.textContent = panel.title;
  header.appendChild(cardTitle);
  card.appendChild(header);

  const sharedControls = document.createElement("div");
  sharedControls.className = "composition-card-controls";
  const availableLocations = Array.isArray(panel.available_locations)
    ? panel.available_locations
    : [];
  let locationSelect = null;
  if (availableLocations.length > 1) {
    const locationLabel = document.createElement("label");
    locationLabel.className = "composition-control-label";
    locationLabel.textContent = "Country:";
    locationLabel.setAttribute("for", `composition-location-${panel.panel_id}`);
    locationSelect = document.createElement("select");
    locationSelect.id = `composition-location-${panel.panel_id}`;
    locationSelect.className = "chart-select";
    availableLocations.forEach((locationOption) => {
      const option = document.createElement("option");
      option.value = locationOption.code;
      option.textContent = locationOption.label;
      locationSelect.appendChild(option);
    });
    locationSelect.value = state.locationCode;
    sharedControls.appendChild(locationLabel);
    sharedControls.appendChild(locationSelect);
    card.appendChild(sharedControls);
  }

  const modeLabel = document.createElement("label");
  modeLabel.className = "composition-control-label";
  modeLabel.textContent = "Mode:";
  modeLabel.setAttribute("for", `composition-mode-${panel.panel_id}`);
  const modeSelect = document.createElement("select");
  modeSelect.id = `composition-mode-${panel.panel_id}`;
  modeSelect.className = "chart-select";

  const chartsRow = document.createElement("div");
  chartsRow.className = "composition-charts-row";

  const linePanel = document.createElement("div");
  linePanel.className = "composition-chart-panel";
  const lineHeader = document.createElement("div");
  lineHeader.className = "composition-chart-header";
  const lineTitle = document.createElement("h4");
  lineTitle.textContent = panel.trend_title || "Trend";
  lineHeader.appendChild(lineTitle);
  const trendModeControls = document.createElement("div");
  trendModeControls.className = "composition-trend-mode-controls";
  trendModeControls.appendChild(modeLabel);
  trendModeControls.appendChild(modeSelect);
  lineHeader.appendChild(trendModeControls);
  linePanel.appendChild(lineHeader);
  const lineWrapper = document.createElement("div");
  lineWrapper.className = "chart-wrapper composition-line-wrapper";
  const lineCanvas = document.createElement("canvas");
  lineCanvas.id = `composition-line-${panel.panel_id}`;
  lineWrapper.appendChild(lineCanvas);
  linePanel.appendChild(lineWrapper);
  chartsRow.appendChild(linePanel);

  const piePanel = document.createElement("div");
  piePanel.className = "composition-chart-panel";
  const pieHeader = document.createElement("div");
  pieHeader.className = "composition-chart-header";
  const pieTitle = document.createElement("h4");
  pieTitle.textContent = panel.pie_title || "Share";
  pieHeader.appendChild(pieTitle);
  const periodControls = document.createElement("div");
  periodControls.className = "composition-period-controls";
  const granularityLabel = document.createElement("label");
  granularityLabel.className = "composition-period-label";
  granularityLabel.textContent = "By:";
  granularityLabel.setAttribute(
    "for",
    `composition-granularity-${panel.panel_id}`
  );
  const granularitySelect = document.createElement("select");
  granularitySelect.id = `composition-granularity-${panel.panel_id}`;
  granularitySelect.className = "chart-select composition-period-select";
  const periodLabel = document.createElement("label");
  periodLabel.className = "composition-period-label";
  periodLabel.setAttribute("for", `composition-period-${panel.panel_id}`);
  const periodSelect = document.createElement("select");
  periodSelect.id = `composition-period-${panel.panel_id}`;
  periodSelect.className = "chart-select composition-period-select";
  periodControls.appendChild(granularityLabel);
  periodControls.appendChild(granularitySelect);
  periodControls.appendChild(periodLabel);
  periodControls.appendChild(periodSelect);
  pieHeader.appendChild(periodControls);
  piePanel.appendChild(pieHeader);
  const pieWrapper = document.createElement("div");
  pieWrapper.className = "chart-wrapper composition-pie-wrapper";
  const pieCanvas = document.createElement("canvas");
  pieCanvas.id = `composition-pie-${panel.panel_id}`;
  pieWrapper.appendChild(pieCanvas);
  piePanel.appendChild(pieWrapper);
  chartsRow.appendChild(piePanel);

  card.appendChild(chartsRow);
  sectionGrid.appendChild(card);

  const selectionDropdown = buildCompositionSelectionDropdown(
    panel,
    state,
    card,
    () => {
      refreshCompositionCard();
    }
  );
  selectionDropdown.selectionContainer.classList.add(
    "composition-trend-indicator-selection"
  );
  linePanel.appendChild(selectionDropdown.selectionContainer);

  function syncModePlacement(locationData) {
    const modeInTrend = Boolean(locationData.mode_in_trend_panel);
    trendModeControls.style.display = modeInTrend ? "flex" : "none";
    if (!modeInTrend) {
      if (!sharedControls.parentElement) {
        card.insertBefore(sharedControls, chartsRow);
      }
      if (!sharedControls.contains(modeLabel)) {
        sharedControls.appendChild(modeLabel);
        sharedControls.appendChild(modeSelect);
      }
      sharedControls.style.display = "flex";
    } else if (availableLocations.length <= 1) {
      sharedControls.style.display = "none";
    }
  }

  function syncModeOptions(locationData) {
    const modes = Array.isArray(locationData.available_breakdown_modes)
      ? locationData.available_breakdown_modes
      : ["Share"];
    modeSelect.innerHTML = "";
    modes.forEach((mode) => {
      const option = document.createElement("option");
      option.value = mode;
      option.textContent = mode;
      modeSelect.appendChild(option);
    });
    if (!modes.includes(state.breakdownMode)) {
      state.breakdownMode = locationData.default_breakdown_mode || modes[0];
    }
    modeSelect.value = state.breakdownMode;
  }

  function syncGranularityOptions(locationData) {
    const granularities = Array.isArray(locationData.available_pie_granularities)
      ? locationData.available_pie_granularities
      : ["quarter"];
    granularitySelect.innerHTML = "";
    granularities.forEach((granularity) => {
      const option = document.createElement("option");
      option.value = granularity;
      option.textContent = granularity === "year" ? "Year" : "Quarter";
      granularitySelect.appendChild(option);
    });
    granularitySelect.style.display = granularities.length > 1 ? "" : "none";
    granularityLabel.style.display = granularities.length > 1 ? "" : "none";
    if (!granularities.includes(state.pieGranularity)) {
      state.pieGranularity =
        locationData.default_pie_granularity || granularities[0];
    }
    granularitySelect.value = state.pieGranularity;
  }

  function syncPeriodOptions(locationData) {
    const periodsByGranularity = locationData.periods_by_granularity || {};
    const periods = Array.isArray(periodsByGranularity[state.pieGranularity])
      ? periodsByGranularity[state.pieGranularity]
      : [];
    periodLabel.textContent =
      state.pieGranularity === "year" ? "Year:" : "Quarter:";
    periodSelect.innerHTML = "";
    periods.forEach((period) => {
      const option = document.createElement("option");
      option.value = period;
      option.textContent = period;
      periodSelect.appendChild(option);
    });
    // Periods are newest-first, so index 0 is the latest share snapshot.
    if (!periods.includes(state.piePeriod)) {
      state.piePeriod = periods.length > 0 ? periods[0] : "";
    }
    if (state.piePeriod) {
      periodSelect.value = state.piePeriod;
    }
  }

  function refreshCompositionCard() {
    const locationData = getCompositionLocationData(panel, state.locationCode);
    if (!locationData) {
      return;
    }
    syncModePlacement(locationData);
    syncModeOptions(locationData);
    syncGranularityOptions(locationData);
    syncPeriodOptions(locationData);
    selectionDropdown.rebuildCheckboxList(locationData);
    if (state.selectedSeriesLabels.length > 0) {
      renderCompositionLineChart(
        panel,
        lineCanvas,
        locationData,
        state.selectedSeriesLabels,
        state.breakdownMode
      );
    }
    if (state.piePeriod) {
      renderCompositionPieChart(
        panel,
        pieCanvas,
        locationData,
        state.pieGranularity,
        state.piePeriod
      );
    }
  }

  if (locationSelect) {
    locationSelect.addEventListener("change", () => {
      state.locationCode = locationSelect.value;
      const locationData = getCompositionLocationData(panel, state.locationCode);
      state.breakdownMode =
        (locationData && locationData.default_breakdown_mode) || "Share";
      state.selectedSeriesLabels =
        locationData && Array.isArray(locationData.default_selected_series_labels)
          ? [...locationData.default_selected_series_labels]
          : [];
      state.pieGranularity =
        (locationData && locationData.default_pie_granularity) || "quarter";
      state.piePeriod = "";
      refreshCompositionCard();
    });
  }
  modeSelect.addEventListener("change", () => {
    state.breakdownMode = modeSelect.value;
    refreshCompositionCard();
  });
  granularitySelect.addEventListener("change", () => {
    state.pieGranularity = granularitySelect.value;
    state.piePeriod = "";
    refreshCompositionCard();
  });
  periodSelect.addEventListener("change", () => {
    state.piePeriod = periodSelect.value;
    const locationData = getCompositionLocationData(panel, state.locationCode);
    if (locationData && state.piePeriod) {
      renderCompositionPieChart(
        panel,
        pieCanvas,
        locationData,
        state.pieGranularity,
        state.piePeriod
      );
    }
  });

  refreshCompositionCard();
}

const industryProfitabilityStateByPanel = {};
