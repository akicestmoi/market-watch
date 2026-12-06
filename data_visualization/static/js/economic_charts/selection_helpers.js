// ==========================================
// Helper Functions
// ==========================================

function getSelectedIndicatorsForChart(category, subcategory) {
  const regionValue = getRegionValue(currentRegion);
  const key = `${regionValue}_${getSafeName(category)}_${getSafeName(subcategory)}_indicator`;
  const indicators = selectedValues[key] || [];
  return indicators.filter((ind) => ind && ind !== "");
}

function getModeForSeriesLabel(category, subcategory, seriesLabel) {
  const entry = getSelectedIndicatorsForChart(category, subcategory)
    .map(parseIndicatorEntry)
    .find((item) => item && item.seriesLabel === seriesLabel);
  return entry ? entry.mode : getDefaultModeForSeriesKey(seriesLabel);
}

function getDefaultIndicatorForChart(category, subcategory) {
  const indicators = getSelectedIndicatorsForChart(category, subcategory);
  return indicators.length > 0 ? indicators[0] : "";
}

function initializePeriodWindowSelect() {
  const select = document.getElementById("period-window");
  if (!select) return;
  select.addEventListener("change", () => {
    const params = new URLSearchParams(window.location.search);
    params.set("period_window", select.value);
    navigatePreservingScroll(params);
  });
}

function syncCountriesDropdownButton() {
  const dropdownButton = document.getElementById("countries-dropdown-button");
  if (!dropdownButton) {
    return;
  }
  const selectedCount = pendingCountries.length;
  dropdownButton.textContent =
    selectedCount > 0
      ? `${selectedCount} countr${selectedCount > 1 ? "ies" : "y"} selected`
      : "-- Select Countries --";
}

function initializeCountriesMultiselect() {
  const countriesSection = document.getElementById("countries-section");
  const dropdownWrapper = document.getElementById("countries-multiselect");
  const dropdownButton = document.getElementById("countries-dropdown-button");
  const dropdownContent = document.getElementById("countries-dropdown-content");
  const checkboxList = document.getElementById("countries-checkbox-list");
  const selectAllBtn = document.getElementById("countries-select-all");
  const unselectAllBtn = document.getElementById("countries-unselect-all");
  const applyBtn = document.getElementById("countries-apply");
  const cancelBtn = document.getElementById("countries-cancel");
  if (
    !countriesSection ||
    !dropdownWrapper ||
    !dropdownButton ||
    !dropdownContent ||
    !checkboxList ||
    !selectAllBtn ||
    !unselectAllBtn ||
    !applyBtn ||
    !cancelBtn
  ) {
    return;
  }

  const isCrossRegion = currentRegion === "Cross-Region";
  countriesSection.hidden = !isCrossRegion;
  renderCrossRegionCountryLegend();
  if (!isCrossRegion) {
    return;
  }

  checkboxList.innerHTML = "";
  availableCrossRegionCountries.forEach((country) => {
    const checkboxItem = document.createElement("div");
    checkboxItem.className = "multiselect-checkbox-item";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.id = `country-${country.code}`;
    checkbox.value = country.code;
    checkbox.checked = pendingCountries.includes(country.code);
    checkbox.addEventListener("change", () => {
      pendingCountries = Array.from(
        checkboxList.querySelectorAll("input[type='checkbox']:checked")
      ).map((input) => input.value);
      syncCountriesDropdownButton();
      renderCrossRegionCountryLegend();
    });
    const label = document.createElement("label");
    label.htmlFor = checkbox.id;
    label.textContent = country.label;
    checkboxItem.appendChild(checkbox);
    checkboxItem.appendChild(label);
    checkboxList.appendChild(checkboxItem);
  });
  syncCountriesDropdownButton();

  dropdownButton.addEventListener("click", (event) => {
    event.stopPropagation();
    const isOpen = dropdownContent.style.display === "block";
    dropdownContent.style.display = isOpen ? "none" : "block";
    dropdownButton.classList.toggle("active", !isOpen);
  });
  selectAllBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    checkboxList
      .querySelectorAll("input[type='checkbox']")
      .forEach((checkbox) => {
        checkbox.checked = true;
      });
    pendingCountries = availableCrossRegionCountries.map(
      (country) => country.code
    );
    syncCountriesDropdownButton();
    renderCrossRegionCountryLegend();
  });
  unselectAllBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    checkboxList
      .querySelectorAll("input[type='checkbox']")
      .forEach((checkbox) => {
        checkbox.checked = false;
      });
    pendingCountries = [];
    syncCountriesDropdownButton();
    renderCrossRegionCountryLegend();
  });
  applyBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    if (pendingCountries.length === 0) {
      pendingCountries = availableCrossRegionCountries.map(
        (country) => country.code
      );
    }
    const params = new URLSearchParams(window.location.search);
    params.set("countries", pendingCountries.join(","));
    navigatePreservingScroll(params);
  });
  cancelBtn.addEventListener("click", (event) => {
    event.stopPropagation();
    pendingCountries = [...selectedCountriesRaw];
    checkboxList
      .querySelectorAll("input[type='checkbox']")
      .forEach((checkbox) => {
        checkbox.checked = pendingCountries.includes(checkbox.value);
      });
    syncCountriesDropdownButton();
    renderCrossRegionCountryLegend();
    dropdownContent.style.display = "none";
    dropdownButton.classList.remove("active");
  });
  document.addEventListener("click", (event) => {
    if (!dropdownWrapper.contains(event.target)) {
      dropdownContent.style.display = "none";
      dropdownButton.classList.remove("active");
    }
  });
}

