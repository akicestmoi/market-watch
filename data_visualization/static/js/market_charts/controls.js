// ==========================================
// Initialize Dropdowns
// ==========================================

// Main asset dropdowns
populateDropdown(
  "yieldCurveLocationSelect",
  dropdownValues.locations,
  selectedValues.yield_curve_location
);
populateDropdown("equityIndexSelect", dropdownValues.equity_index, selectedValues.equity_index_name);
populateDropdown("fxSelect", dropdownValues.fx, selectedValues.fx_name);
populateDropdown(
  "commoditySelect",
  dropdownValues.commodity,
  selectedValues.commodity_name
);
populateDropdown("cryptoSelect", dropdownValues.crypto, selectedValues.crypto_name);
populateDropdown("mainRateSelect", dropdownValues.rates, selectedValues.main_rate);
populateComparisonDropdown(
  "spreadRateSelect",
  dropdownValues.rates,
  selectedValues.spread_rate,
  selectedValues.main_rate,
  "-- Yield Spread --"
);

// Comparison dropdowns
populateComparisonDropdown(
  "equityIndexCompareSelect",
  dropdownValues.equity_index,
  selectedValues.equity_index_name_compare,
  selectedValues.equity_index_name
);
populateComparisonDropdown(
  "fxCompareSelect",
  dropdownValues.fx,
  selectedValues.fx_name_compare,
  selectedValues.fx_name
);
populateComparisonDropdown(
  "commodityCompareSelect",
  dropdownValues.commodity,
  selectedValues.commodity_name_compare,
  selectedValues.commodity_name
);
populateComparisonDropdown(
  "cryptoCompareSelect",
  dropdownValues.crypto,
  selectedValues.crypto_name_compare,
  selectedValues.crypto_name
);

// ==========================================
// Attach Event Handlers
// ==========================================

// Main dropdown handlers
// Special handler for yield curve location to update main_rate to 10Y for that location
const yieldCurveLocationSelect = document.getElementById("yieldCurveLocationSelect");
if (yieldCurveLocationSelect) {
  yieldCurveLocationSelect.addEventListener("change", (e) => {
    const selectedLocation = e.target.value;
    const params = new URLSearchParams(window.location.search);
    params.set("yield_curve_location", selectedLocation);
    // Update main_rate to 10Y for the selected location
    if (LOCATION_TO_10Y[selectedLocation]) {
      params.set("main_rate", LOCATION_TO_10Y[selectedLocation]);
    }
    // Clear spread_rate when location changes
    params.delete("spread_rate");
    if (typeof window.setLocationSearch === "function") {
      window.setLocationSearch(params.toString());
    } else {
      window.location.search = params.toString();
    }
  });
}
handleDropdownChange("equityIndexSelect", "equity_index_name");
handleDropdownChange("fxSelect", "fx_name");
handleDropdownChange("commoditySelect", "commodity_name");
handleDropdownChange("cryptoSelect", "crypto_name");
handleDropdownChange("mainRateSelect", "main_rate");
// Special handler for spreadRateSelect to also toggle remove button
const spreadRateSelect = document.getElementById("spreadRateSelect");
if (spreadRateSelect) {
  spreadRateSelect.addEventListener("change", (e) => {
    const selected = e.target.value;
    const params = new URLSearchParams(window.location.search);
    if (!selected) {
      params.delete("spread_rate");
    } else {
      params.set("spread_rate", selected);
    }
    // Update button visibility before reload
    toggleRemoveButton("spreadRemoveBtn", selected);
    if (typeof window.setLocationSearch === "function") {
      window.setLocationSearch(params.toString());
    } else {
      window.location.search = params.toString();
    }
  });
}

// Comparison dropdown handlers
handleDropdownChange("equityIndexCompareSelect", "equity_index_name_compare");
handleDropdownChange("fxCompareSelect", "fx_name_compare");
handleDropdownChange("commodityCompareSelect", "commodity_name_compare");
handleDropdownChange("cryptoCompareSelect", "crypto_name_compare");

// Remove button handlers
handleRemoveComparison("equityIndexRemoveBtn", "equity_index_name_compare");
handleRemoveComparison("fxRemoveBtn", "fx_name_compare");
handleRemoveComparison("commodityRemoveBtn", "commodity_name_compare");
handleRemoveComparison("cryptoRemoveBtn", "crypto_name_compare");
handleRemoveComparison("spreadRemoveBtn", "spread_rate");

// Toggle remove button visibility
toggleRemoveButton("equityIndexRemoveBtn", selectedValues.equity_index_name_compare);
// For spread_rate, check if it's not null/undefined/empty string
const hasSpreadRate = selectedValues.spread_rate && selectedValues.spread_rate !== "";
toggleRemoveButton("spreadRemoveBtn", hasSpreadRate);
toggleRemoveButton("fxRemoveBtn", selectedValues.fx_name_compare);
toggleRemoveButton("commodityRemoveBtn", selectedValues.commodity_name_compare);
toggleRemoveButton("cryptoRemoveBtn", selectedValues.crypto_name_compare);

// ==========================================
// Create and Render Charts
// ==========================================

createLineChart(
  "equityIndexChart",
  marketData.equity_index_prices,
  `Equity Index: ${labels.equity_index}`,
  labels.equity_index,
  "equityIndexHeader",
  "rgb(75, 192, 192)",
  marketData.equity_index_prices_compare,
  labels.equity_index_name_compare,
  "rgb(75, 192, 192)"
);

createLineChart(
  "fxChart",
  marketData.fx_prices,
  `FX: ${labels.fx}`,
  labels.fx,
  "fxHeader",
  "rgb(255,99,132)",
  marketData.fx_prices_compare,
  labels.fx_name_compare,
  "rgb(255,99,132)"
);

createYieldCurveChart(
  "yieldCurveChart",
  marketData.reference_yield_curve,
  marketData.previous_yield_curve,
  `Yield Curve: ${labels.yield_curve_location}`
);

createLineChart(
  "commodityChart",
  marketData.commodity_prices,
  `Commodity: ${labels.commodity}`,
  labels.commodity,
  "commodityHeader",
  "rgb(54,162,235)",
  marketData.commodity_prices_compare,
  labels.commodity_name_compare,
  "rgb(153, 102, 255)"
);

createLineChart(
  "cryptoChart",
  marketData.crypto_prices,
  `Crypto: ${labels.crypto}`,
  labels.crypto,
  "cryptoHeader",
  "rgb(255,206,86)",
  marketData.crypto_prices_compare,
  labels.crypto_name_compare,
  "rgb(255, 99, 132)"
);

createYieldSpreadChart(
  "yieldSpreadChart",
  marketData.spread_rates,
  labels.main_rate,
  labels.spread_rate || null,
  "spreadHeader",
  undefined, // color (use default)
  labels.main_rate_full_name
);

// ==========================================
// Yield Curve Previous Date Handler
// ==========================================

const previousCurveDateInput = document.getElementById("previousCurveDate");
if (previousCurveDateInput) {
  // Set initial value from backend
  if (selectedValues.previous_curve_date) {
    previousCurveDateInput.value = selectedValues.previous_curve_date;
  }

  // Handle date change
  previousCurveDateInput.addEventListener("change", function (e) {
    const previousCurveDate = e.target.value;
    if (!previousCurveDate) return;

    // Get current parameters from URL
    const params = new URLSearchParams(window.location.search);

    // Update the previous_curve_date parameter
    params.set("previous_curve_date", previousCurveDate);

    // Reload the page with new parameters
    if (typeof window.setLocationSearch === "function") {
      window.setLocationSearch(params.toString());
    } else {
      window.location.search = params.toString();
    }
  });
}

// ==========================================
// Duration Button Functionality
// ==========================================

/**
 * Initialize duration buttons for all charts (except yield curve)
 */
function initializeDurationButtons() {
  // Get all duration button containers
  const durationContainers = document.querySelectorAll(".duration-buttons");

  durationContainers.forEach(container => {
    const chartType = container.getAttribute("data-chart-type");
    const buttons = container.querySelectorAll(".duration-btn");

    // Set active button based on current chart duration from selectedValues
    const currentDuration = selectedValues[`${chartType}_chart_duration`];
    buttons.forEach(button => {
      if (button.getAttribute("data-duration") === currentDuration) {
        button.classList.add("active");
      } else {
        button.classList.remove("active");
      }
    });

    buttons.forEach(button => {
      button.addEventListener("click", function() {
        const duration = this.getAttribute("data-duration");

        // Remove active class from all buttons in this container
        buttons.forEach(btn => btn.classList.remove("active"));

        // Add active class to clicked button
        this.classList.add("active");

        // Update specific chart duration
        updateChartDuration(chartType, duration);
      });
    });
  });
}

/**
 * Update specific chart duration and reload data
 */
function updateChartDuration(chartType, duration) {
  // Get current parameters from URL
  const params = new URLSearchParams(window.location.search);

  // Update the specific chart duration parameter
  params.set(`${chartType}_chart_duration`, duration);

  // Reload the page with new parameters
  if (typeof window.setLocationSearch === "function") {
      window.setLocationSearch(params.toString());
    } else {
      window.location.search = params.toString();
    }
}

// ==========================================
// Initialize Duration Buttons
// ==========================================

// Initialize duration buttons when the page loads
initializeDurationButtons();

// ==========================================
// Region Button Functionality
// ==========================================

/**
 * Update region button highlighting based on current region
 */
function updateRegionButtonHighlighting() {
  const regionButtons = document.querySelectorAll(".region-btn");
  const params = new URLSearchParams(window.location.search);
  const currentRegion = params.get("region");

  // Remove active class from all region buttons
  regionButtons.forEach(btn => btn.classList.remove("active"));

  // Add active class to current region button (if not CUSTOM)
  if (currentRegion && currentRegion !== "CUSTOM") {
    const activeButton = document.querySelector(`[data-region="${currentRegion}"]`);
    if (activeButton) {
      activeButton.classList.add("active");
    }
  }
}

/**
 * Initialize region buttons
 */
function initializeRegionButtons() {
  const regionButtons = document.querySelectorAll(".region-btn");

  regionButtons.forEach(button => {
    button.addEventListener("click", function() {
      const region = this.getAttribute("data-region");

      // Update region and reload page
      updateRegion(region);
    });
  });

  // Set initial highlighting
  updateRegionButtonHighlighting();
}

// ==========================================
// Region Configuration
// ==========================================

// Region values mapping - defines default values for each region
const REGION_VALUES = {
  "US": {
    "equity_index_name": "SP500",
    "fx_name": "EURUSD",
    "crypto_name": "BTC",
    "commodity_name": "Gold",
    "main_rate": "UST10Y",
    "spread_rate": null,
    "yield_curve_location": "United States"
  },
  "FR": {
    "equity_index_name": "CAC40",
    "fx_name": "EURUSD",
    "crypto_name": "BTC",
    "commodity_name": "Gold",
    "main_rate": "OAT10Y",
    "spread_rate": null,
    "yield_curve_location": "France"
  },
  "JP": {
    "equity_index_name": "NIKKEI225",
    "fx_name": "USDJPY",
    "crypto_name": "BTC",
    "commodity_name": "Gold",
    "main_rate": "JGB10Y",
    "spread_rate": null,
    "yield_curve_location": "Japan"
  }
};

// Location to 10Y yield mapping
const LOCATION_TO_10Y = {
  "United States": "UST10Y",
  "France": "OAT10Y",
  "Germany": "BUND10Y",
  "Japan": "JGB10Y"
};

/**
 * Update region and reload page with region values
 */
function updateRegion(region) {
  // Get current parameters from URL
  const params = new URLSearchParams(window.location.search);

  // Set the region parameter
  params.set("region", region);

  // Apply region values to URL parameters
  const regionValues = REGION_VALUES[region];
  if (regionValues) {
    Object.keys(regionValues).forEach(field => {
      const value = regionValues[field];
      // Skip null/undefined values or delete them from params
      if (value === null || value === undefined) {
        params.delete(field);
      } else {
        params.set(field, value);
      }
    });
  }

  // Reload the page with region values
  if (typeof window.setLocationSearch === "function") {
      window.setLocationSearch(params.toString());
    } else {
      window.location.search = params.toString();
    }
}

/**
 * Initialize custom field change handlers
 */
function initializeCustomFieldHandlers() {
  // Map of dropdown IDs to their corresponding URL parameter names
  const dropdownMappings = {
    "equityIndexSelect": "equity_index_name",
    "fxSelect": "fx_name",
    "cryptoSelect": "crypto_name",
    "commoditySelect": "commodity_name",
    "mainRateSelect": "main_rate",
    "spreadRateSelect": "spread_rate",
    "yieldCurveLocationSelect": "yield_curve_location"
  };

  // Add change listeners to each dropdown
  Object.keys(dropdownMappings).forEach(dropdownId => {
    const element = document.getElementById(dropdownId);
    if (element) {
      element.addEventListener("change", function() {
        // Get current parameters from URL
        const params = new URLSearchParams(window.location.search);

        // Set region to CUSTOM when any field is changed
        params.set("region", "CUSTOM");

        // Add the selected value to the URL parameters
        const paramName = dropdownMappings[dropdownId];
        if (this.value) {
          params.set(paramName, this.value);
        }

        // Reload the page with CUSTOM region and the selected value
        if (typeof window.setLocationSearch === "function") {
      window.setLocationSearch(params.toString());
    } else {
      window.location.search = params.toString();
    }
      });
    }
  });
}

function submitHeaderDateForm() {
  const form =
    document.querySelector(".header-date-form") || document.querySelector("form");
  if (!form) {
    return;
  }
  if (typeof window.submitFormWithPageLoader === "function") {
    window.submitFormWithPageLoader(form);
  } else {
    form.submit();
  }
}

/**
 * Initialize Last button handler
 */
function initializeLastButton() {
  const lastBtn = document.getElementById("lastBtn");
  if (lastBtn && window.defaultReferenceDate) {
    lastBtn.addEventListener("click", function() {
      const referenceDateInput = document.getElementById("reference_date");
      if (referenceDateInput) {
        referenceDateInput.value = window.defaultReferenceDate;
        submitHeaderDateForm();
      }
    });
  }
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
    submitHeaderDateForm();
  });
}

// Initialize region buttons when the page loads
initializeRegionButtons();

// Initialize custom field handlers when the page loads
initializeCustomFieldHandlers();

// Initialize Last button when the page loads
initializeLastButton();
initializeDateAutoSubmit();
