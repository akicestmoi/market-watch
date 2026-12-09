// ==========================================
// Dropdown Population Utilities
// ==========================================

/**
 * Populate a standard dropdown with options
 */
function populateDropdown(selectId, options, selectedValue) {
  const select = document.getElementById(selectId);
  select.innerHTML = "";

  const placeholder = document.createElement("option");
  placeholder.value = "";
  placeholder.text = "-- Select value --";
  placeholder.disabled = true;
  placeholder.selected = !selectedValue;
  select.appendChild(placeholder);

  options.forEach((opt) => {
    const option = document.createElement("option");

    if (selectId === "yieldCurveLocationSelect") {
      option.value = opt;
      option.text = opt;
      if (opt === selectedValue) {
        option.selected = true;
        placeholder.selected = false;
      }
    } else {
      option.value = opt.short_name;
      option.text = opt.full_name;
      if (String(opt.short_name) === String(selectedValue)) {
        option.selected = true;
        placeholder.selected = false;
      }
    }
    select.appendChild(option);
  });
}

/**
 * Populate comparison dropdown (excludes main selected asset)
 */
function populateComparisonDropdown(
  selectId,
  options,
  selectedValue,
  removeFromOptions = null,
  placeholderText = "-- Compare Prices --"
) {
  const select = document.getElementById(selectId);
  select.innerHTML = `<option value="">${placeholderText}</option>`;

  options.forEach((opt) => {
    // Skip the currently selected main asset
    if (removeFromOptions && opt.short_name === removeFromOptions) return;

    const option = document.createElement("option");
    option.value = opt.short_name;
    option.text = opt.full_name;
    if (String(opt.short_name) === String(selectedValue)) {
      option.selected = true;
    }
    select.appendChild(option);
  });
}

// ==========================================
// Event Handlers
// ==========================================

/**
 * Handle dropdown change by updating URL params
 */
function handleDropdownChange(selectId, paramKey) {
  const select = document.getElementById(selectId);
  select.addEventListener("change", (e) => {
    const selected = e.target.value;
    const params = new URLSearchParams(window.location.search);
    if (!selected) {
      params.delete(paramKey);
    } else {
      params.set(paramKey, selected);
    }
    if (typeof window.setLocationSearch === "function") {
      window.setLocationSearch(params.toString());
    } else {
      window.location.search = params.toString();
    }
  });
}

/**
 * Handle remove button click for comparison
 */
function handleRemoveComparison(btnId, paramKey) {
  const btn = document.getElementById(btnId);
  btn.addEventListener("click", () => {
    const params = new URLSearchParams(window.location.search);
    params.delete(paramKey);
    if (typeof window.setLocationSearch === "function") {
      window.setLocationSearch(params.toString());
    } else {
      window.location.search = params.toString();
    }
  });
}

/**
 * Show/hide remove button based on comparison state
 */
function toggleRemoveButton(btnId, hasComparison) {
  const btn = document.getElementById(btnId);
  if (!btn) {
    console.warn(`Button ${btnId} not found`);
    return; // Button doesn't exist, skip
  }
  // Show button if hasComparison is truthy (not null, undefined, empty string, or false)
  if (hasComparison) {
    btn.classList.remove("hidden");
  } else {
    btn.classList.add("hidden");
  }
}

