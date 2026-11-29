// ==========================================
// Multi-Select Dropdown Management
// ==========================================

const pendingSelections = {};

function applyCrossRegionSingleIndicatorSelection(
  category,
  subcategory,
  seriesLabel,
  mode
) {
  const regionValue = getRegionValue(currentRegion);
  const key = `${regionValue}_${getSafeName(category)}_${getSafeName(subcategory)}_indicator`;
  const params = new URLSearchParams(window.location.search);
  const fixedMode = getFixedChartModeForSeriesLabel(seriesLabel);
  const selectedMode = fixedMode || normalizeMode(mode);
  params.set(key, encodeIndicatorEntry(seriesLabel, selectedMode));
  navigatePreservingScroll(params);
}

function updateCrossRegionIndicatorSelection(
  category,
  subcategory,
  selectionContainer
) {
  const slotKey = getChartSlotKey(category, subcategory);
  const indicatorSelectionContainer =
    selectionContainer ||
    document.getElementById(`${slotKey}-indicator-selection`);
  if (!indicatorSelectionContainer) return;

  const availableIndicators = indicatorsByChartSlotMap[slotKey] || [];
  const selectedIndicators = getSelectedIndicatorsForChart(category, subcategory);
  const defaultIndicator = getDefaultIndicatorForChart(category, subcategory);
  const activeRaw =
    selectedIndicators[0] || defaultIndicator || availableIndicators[0] || "";
  const activeParsed = parseIndicatorEntry(activeRaw);
  const activeSeriesLabel = activeParsed ? activeParsed.seriesLabel : "";
  const activeMode = activeParsed
    ? activeParsed.mode
    : getDefaultModeForSeriesKey(activeSeriesLabel);

  indicatorSelectionContainer.innerHTML = "";
  indicatorSelectionContainer.className =
    "indicator-selection-container cross-region-indicator-selection";

  const typeLabel = document.createElement("label");
  typeLabel.className = "cross-region-select-label";
  typeLabel.textContent = "Indicator";
  typeLabel.htmlFor = `${slotKey}-cross-region-type`;

  const typeSelect = document.createElement("select");
  typeSelect.id = `${slotKey}-cross-region-type`;
  typeSelect.className = "chart-select cross-region-type-select";
  availableIndicators.forEach((seriesLabel) => {
    const option = document.createElement("option");
    option.value = seriesLabel;
    option.textContent =
      displayNameBySeriesLabel[seriesLabel] || seriesLabel;
    typeSelect.appendChild(option);
  });
  if (activeSeriesLabel) {
    typeSelect.value = activeSeriesLabel;
  }

  const modeSelect = document.createElement("select");
  modeSelect.id = `${slotKey}-cross-region-mode`;
  modeSelect.className = "chart-select cross-region-mode-select";
  modeSelect.setAttribute("aria-label", "Display mode");

  function refreshModeOptions() {
    const selectedSeriesLabel = typeSelect.value;
    const fixedMode = getFixedChartModeForSeriesLabel(selectedSeriesLabel);
    modeSelect.innerHTML = "";
    if (fixedMode !== null) {
      const option = document.createElement("option");
      option.value = fixedMode;
      option.textContent = CHART_SERIES_MODE_LABELS[fixedMode] || fixedMode;
      modeSelect.appendChild(option);
      modeSelect.value = fixedMode;
      modeSelect.disabled = true;
      return;
    }
    modeSelect.disabled = false;
    listModeOptionsForSeries(selectedSeriesLabel).forEach((mode) => {
      const option = document.createElement("option");
      option.value = mode;
      option.textContent = CHART_SERIES_MODE_LABELS[mode] || mode;
      modeSelect.appendChild(option);
    });
    const preferredMode =
      selectedSeriesLabel === activeSeriesLabel
        ? activeMode
        : getDefaultModeForSeriesKey(selectedSeriesLabel);
    modeSelect.value = preferredMode;
  }

  refreshModeOptions();
  typeSelect.onchange = () => {
    refreshModeOptions();
    applyCrossRegionSingleIndicatorSelection(
      category,
      subcategory,
      typeSelect.value,
      modeSelect.value
    );
  };
  modeSelect.onchange = () => {
    applyCrossRegionSingleIndicatorSelection(
      category,
      subcategory,
      typeSelect.value,
      modeSelect.value
    );
  };

  const controlsRow = document.createElement("div");
  controlsRow.className = "cross-region-indicator-controls";
  controlsRow.appendChild(typeLabel);
  controlsRow.appendChild(typeSelect);
  controlsRow.appendChild(modeSelect);
  indicatorSelectionContainer.appendChild(controlsRow);
}

function updateIndicatorSelection(category, subcategory, selectionContainer) {
  if (currentRegion === "Cross-Region") {
    updateCrossRegionIndicatorSelection(category, subcategory, selectionContainer);
    return;
  }

  const slotKey = getChartSlotKey(category, subcategory);
  const indicatorSelectionContainer =
    selectionContainer ||
    document.getElementById(`${slotKey}-indicator-selection`);
  if (!indicatorSelectionContainer) return;

  const availableIndicators = indicatorsByChartSlotMap[slotKey] || [];
  const availableIndicatorsFormatted = availableIndicators.map((seriesLabel) => ({
    series_label: seriesLabel,
    name: displayNameBySeriesLabel[seriesLabel] || seriesLabel,
  }));

  const selectedIndicators = getSelectedIndicatorsForChart(category, subcategory);
  const defaultIndicator = getDefaultIndicatorForChart(category, subcategory);

  const indicatorsToCheck =
    selectedIndicators.length > 0
      ? selectedIndicators
      : defaultIndicator
        ? [defaultIndicator]
        : [];
  const seriesLabelsToCheck = indicatorsToCheck
    .map(parseIndicatorEntry)
    .filter(Boolean)
    .map((entry) => entry.seriesLabel);

  pendingSelections[slotKey] = [...indicatorsToCheck];
  indicatorSelectionContainer.innerHTML = "";
  indicatorSelectionContainer.className = "indicator-selection-container";

  const dropdownWrapper = document.createElement("div");
  dropdownWrapper.className = "multiselect-dropdown-wrapper";

  const dropdownButton = document.createElement("button");
  dropdownButton.className = "multiselect-dropdown-button";
  dropdownButton.type = "button";
  const selectedCount = indicatorsToCheck.length;
  dropdownButton.textContent =
    selectedCount > 0
      ? `${selectedCount} indicator${selectedCount > 1 ? "s" : ""} selected`
      : "-- Select Indicators --";
  dropdownButton.onclick = () => toggleDropdown(category, subcategory);

  const dropdownContent = document.createElement("div");
  dropdownContent.id = `${slotKey}-dropdown-content`;
  dropdownContent.className = "multiselect-dropdown-content";
  dropdownContent.style.display = "none";

  const actionButtons = document.createElement("div");
  actionButtons.className = "multiselect-action-buttons";

  const selectAllBtn = document.createElement("button");
  selectAllBtn.className = "multiselect-action-btn";
  selectAllBtn.textContent = "Select All";
  selectAllBtn.onclick = (e) => {
    e.stopPropagation();
    selectAllInDropdown(category, subcategory);
  };

  const unselectAllBtn = document.createElement("button");
  unselectAllBtn.className = "multiselect-action-btn";
  unselectAllBtn.textContent = "Unselect All";
  unselectAllBtn.onclick = (e) => {
    e.stopPropagation();
    unselectAllInDropdown(category, subcategory);
  };

  actionButtons.appendChild(selectAllBtn);
  actionButtons.appendChild(unselectAllBtn);
  dropdownContent.appendChild(actionButtons);

  const checkboxList = document.createElement("div");
  checkboxList.className = "multiselect-checkbox-list";

  availableIndicatorsFormatted.forEach((indicator) => {
    const seriesDomId = getSeriesDomId(indicator.series_label);
    const checkboxItem = document.createElement("div");
    checkboxItem.className = "multiselect-checkbox-item";

    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.id = `${slotKey}-indicator-${seriesDomId}`;
    checkbox.value = indicator.series_label;
    checkbox.checked = seriesLabelsToCheck.includes(indicator.series_label);
    checkbox.onchange = () => updatePendingSelection(category, subcategory);

    const label = document.createElement("label");
    label.htmlFor = checkbox.id;
    label.textContent = indicator.name;
    label.onclick = (e) => e.stopPropagation();

    checkboxItem.appendChild(checkbox);
    checkboxItem.appendChild(label);
    // Fixed-mode series — no mode control.
    if (getFixedChartModeForSeriesLabel(indicator.series_label) === null) {
      const modeSelect = document.createElement("select");
      modeSelect.className = "multiselect-mode-select";
      modeSelect.id = `${slotKey}-mode-${seriesDomId}`;
      modeSelect.setAttribute("aria-label", `Mode for ${indicator.name}`);
      listModeOptionsForSeries(indicator.series_label).forEach((mode) => {
        const option = document.createElement("option");
        option.value = mode;
        option.textContent = CHART_SERIES_MODE_LABELS[mode] || mode;
        modeSelect.appendChild(option);
      });
      modeSelect.value = getModeForSeriesLabel(
        category,
        subcategory,
        indicator.series_label
      );
      modeSelect.onclick = (e) => e.stopPropagation();
      modeSelect.onchange = (e) => {
        e.stopPropagation();
        updatePendingSelection(category, subcategory);
      };
      checkboxItem.appendChild(modeSelect);
    }
    checkboxList.appendChild(checkboxItem);
  });

  dropdownContent.appendChild(checkboxList);

  const validationButtons = document.createElement("div");
  validationButtons.className = "multiselect-validation-buttons";

  const applyBtn = document.createElement("button");
  applyBtn.className = "multiselect-apply-btn";
  applyBtn.textContent = "Apply";
  applyBtn.onclick = (e) => {
    e.stopPropagation();
    applyIndicatorSelection(category, subcategory);
  };

  const cancelBtn = document.createElement("button");
  cancelBtn.className = "multiselect-cancel-btn";
  cancelBtn.textContent = "Cancel";
  cancelBtn.onclick = (e) => {
    e.stopPropagation();
    cancelIndicatorSelection(category, subcategory);
  };

  validationButtons.appendChild(applyBtn);
  validationButtons.appendChild(cancelBtn);
  dropdownContent.appendChild(validationButtons);

  dropdownWrapper.appendChild(dropdownButton);
  dropdownWrapper.appendChild(dropdownContent);
  indicatorSelectionContainer.appendChild(dropdownWrapper);

  document.addEventListener("click", (e) => {
    if (!dropdownWrapper.contains(e.target)) {
      dropdownContent.style.display = "none";
      dropdownButton.classList.remove("active");
    }
  });
}

function toggleDropdown(category, subcategory) {
  const slotKey = getChartSlotKey(category, subcategory);
  const dropdownContent = document.getElementById(`${slotKey}-dropdown-content`);
  const dropdownButton = document.querySelector(
    `#${slotKey}-indicator-selection .multiselect-dropdown-button`
  );

  if (dropdownContent && dropdownButton) {
    const isOpen = dropdownContent.style.display === "block";
    dropdownContent.style.display = isOpen ? "none" : "block";
    dropdownButton.classList.toggle("active", !isOpen);
  }
}

function selectAllInDropdown(category, subcategory) {
  const slotKey = getChartSlotKey(category, subcategory);
  const availableIndicators = indicatorsByChartSlotMap[slotKey] || [];

  availableIndicators.forEach((seriesLabel) => {
    const checkbox = document.getElementById(
      `${slotKey}-indicator-${getSeriesDomId(seriesLabel)}`
    );
    if (checkbox) {
      checkbox.checked = true;
    }
  });

  updatePendingSelection(category, subcategory);
}

function unselectAllInDropdown(category, subcategory) {
  const slotKey = getChartSlotKey(category, subcategory);
  const availableIndicators = indicatorsByChartSlotMap[slotKey] || [];

  availableIndicators.forEach((seriesLabel) => {
    const checkbox = document.getElementById(
      `${slotKey}-indicator-${getSeriesDomId(seriesLabel)}`
    );
    if (checkbox) {
      checkbox.checked = false;
    }
  });

  updatePendingSelection(category, subcategory);
}

function updatePendingSelection(category, subcategory) {
  const slotKey = getChartSlotKey(category, subcategory);
  const availableIndicators = indicatorsByChartSlotMap[slotKey] || [];

  const selected = [];
  availableIndicators.forEach((seriesLabel) => {
    const seriesDomId = getSeriesDomId(seriesLabel);
    const checkbox = document.getElementById(`${slotKey}-indicator-${seriesDomId}`);
    const modeSelect = document.getElementById(`${slotKey}-mode-${seriesDomId}`);
    if (checkbox && checkbox.checked) {
      const fixedMode = getFixedChartModeForSeriesLabel(seriesLabel);
      const mode = fixedMode
        ? fixedMode
        : modeSelect
          ? modeSelect.value
          : getDefaultModeForSeriesKey(seriesLabel);
      selected.push(encodeIndicatorEntry(seriesLabel, mode));
    }
  });

  pendingSelections[slotKey] = selected;
}

function applyIndicatorSelection(category, subcategory) {
  const regionValue = getRegionValue(currentRegion);
  const key = `${regionValue}_${getSafeName(category)}_${getSafeName(subcategory)}_indicator`;
  const slotKey = getChartSlotKey(category, subcategory);

  const params = new URLSearchParams(window.location.search);
  const selectedIndicators = pendingSelections[slotKey] || [];

  if (selectedIndicators.length === 0) {
    params.set(key, "");
  } else {
    params.set(key, selectedIndicators.join(","));
  }

  navigatePreservingScroll(params);
}

function cancelIndicatorSelection(category, subcategory) {
  const slotKey = getChartSlotKey(category, subcategory);
  const selectedIndicators = getSelectedIndicatorsForChart(category, subcategory);
  const defaultIndicator = getDefaultIndicatorForChart(category, subcategory);

  const indicatorsToCheck =
    selectedIndicators.length > 0
      ? selectedIndicators
      : defaultIndicator
        ? [defaultIndicator]
        : [];

  pendingSelections[slotKey] = [...indicatorsToCheck];
  const parsed = indicatorsToCheck.map(parseIndicatorEntry).filter(Boolean);
  const seriesLabelsToCheck = parsed.map((entry) => entry.seriesLabel);
  const modeBySeriesLabel = {};
  parsed.forEach((entry) => {
    modeBySeriesLabel[entry.seriesLabel] = entry.mode;
  });

  const availableIndicators = indicatorsByChartSlotMap[slotKey] || [];
  availableIndicators.forEach((seriesLabel) => {
    const seriesDomId = getSeriesDomId(seriesLabel);
    const checkbox = document.getElementById(`${slotKey}-indicator-${seriesDomId}`);
    const modeSelect = document.getElementById(`${slotKey}-mode-${seriesDomId}`);
    if (checkbox) {
      checkbox.checked = seriesLabelsToCheck.includes(seriesLabel);
    }
    if (modeSelect) {
      modeSelect.value =
        modeBySeriesLabel[seriesLabel] || getDefaultModeForSeriesKey(seriesLabel);
    }
  });

  toggleDropdown(category, subcategory);
}

