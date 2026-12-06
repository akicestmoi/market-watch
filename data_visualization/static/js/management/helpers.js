// Helper function to format snake_case to "Capped First Letter + space"
function formatParameterName(name) {
  const uppercaseWords = new Set(["csv", "pdf", "url", "fx"]);
  return name
    .split("_")
    .map(word => {
      if (uppercaseWords.has(word.toLowerCase())) {
        return word.toUpperCase();
      }
      return word.charAt(0).toUpperCase() + word.slice(1);
    })
    .join(" ");
}

// Helper function to get method priority for sorting
function getMethodPriority(method) {
  const order = { "GET": 1, "PUT": 2, "PATCH": 3, "POST": 4, "DELETE": 5 };
  return order[method] || 99;
}

// Helper function to sort endpoints by method
function sortEndpointsByMethod(endpoints) {
  return [...endpoints].sort((a, b) => {
    return getMethodPriority(a.method) - getMethodPriority(b.method);
  });
}

const ENDPOINT_DROPDOWN_OPTIONS = window.endpointDropdownOptionsJSON || {
  assetShortNames: [],
  indicatorNames: [],
  centralBanks: ["FRB", "ECB", "BOJ"],
};

const STIR_FUTURES_SHORT_NAMES = ["FF1M", "ESTR3M", "MUTAN3M"];
const ASSET_CLASS_OPTIONS = ["EQUITY_INDEX", "RATES", "FX", "CRYPTO", "COMMODITIES", "OTHERS"];
const ASSET_TYPE_OPTIONS = [
  "EQUITY_INDEX",
  "INTERBANK_RATE",
  "GOVERNMENT_BOND_RATE",
  "FX_SPOT_RATE",
  "CRYPTO_SPOT_RATE",
  "COMMODITIY_FUTURE_SPOT_PRICE",
  "VOLATILITY_INDEX",
];
const LOCATION_OPTIONS = ["US", "EU", "FR", "JP", "DE", "ES", "IT"];
const MAIN_COVERAGE_LOCATION_OPTIONS = ["US", "FR", "JP"];
const PRICE_SOURCE_OPTIONS = [
  "GOV_TREASURY_DEPT",
  "NYFED",
  "WEBSTAT",
  "BUNDESBANK",
  "BOJ",
  "BB",
  "GLOBAL_RATES",
  "YAHOO",
];
function getParamOptions(param) {
  if (Array.isArray(param.options) && param.options.length > 0) {
    return param.options;
  }
  switch (param.optionsFrom) {
  case "assetShortNames":
    return ENDPOINT_DROPDOWN_OPTIONS.assetShortNames || [];
  case "indicatorNames":
    return ENDPOINT_DROPDOWN_OPTIONS.indicatorNames || [];
  case "centralBanks":
    return ENDPOINT_DROPDOWN_OPTIONS.centralBanks || ["FRB", "ECB", "BOJ"];
  case "stirFuturesShortNames":
    return STIR_FUTURES_SHORT_NAMES;
  default:
    return [];
  }
}

function getNestedFieldOptions(fieldName) {
  switch (fieldName) {
  case "short_name":
    return ENDPOINT_DROPDOWN_OPTIONS.assetShortNames || [];
  case "central_bank":
    return ENDPOINT_DROPDOWN_OPTIONS.centralBanks || ["FRB", "ECB", "BOJ"];
  case "indicator_name":
    return ENDPOINT_DROPDOWN_OPTIONS.indicatorNames || [];
  default:
    return null;
  }
}

function buildSelectOptionsHtml(options, includeEmpty = true) {
  const emptyOption = includeEmpty ? "<option value=\"\">-- Select --</option>" : "";
  return emptyOption + options.map(opt => `<option value="${opt}">${opt}</option>`).join("");
}

function getSelectedMultiValues(inputEl) {
  if (!inputEl) {
    return [];
  }
  const rawValue = (inputEl.value || "").trim();
  if (!rawValue) {
    return [];
  }
  try {
    const parsed = JSON.parse(rawValue);
    if (Array.isArray(parsed)) {
      return parsed.map(String).filter(value => value !== "");
    }
  } catch (_error) {
    // Fall through to CSV parsing for older values.
  }
  return rawValue
    .split(",")
    .map(value => value.trim())
    .filter(value => value !== "");
}

function buildChipMultiselectHtml(fieldId, paramName, options, serialize, required) {
  const optionsHtml = options.map(option => `
            <label class="chip-multiselect-option">
                <input type="checkbox" value="${option}">
                <span>${option}</span>
            </label>
        `).join("");

  return `
        <div class="chip-multiselect" data-field-id="${fieldId}">
            <input type="hidden" id="${fieldId}" name="${paramName}" value="[]" data-serialize="${serialize}" ${required}>
            <button type="button" class="chip-multiselect-control" aria-haspopup="listbox" aria-expanded="false">
                <div class="chip-multiselect-chips">
                    <span class="chip-multiselect-placeholder">Select values…</span>
                </div>
                <span class="chip-multiselect-caret" aria-hidden="true"></span>
            </button>
            <div class="chip-multiselect-dropdown" hidden>
                <div class="chip-multiselect-options">
                    ${optionsHtml || "<p class=\"chip-multiselect-empty\">No options available.</p>"}
                </div>
                <div class="chip-multiselect-actions">
                    <button type="button" class="btn-cancel chip-multiselect-cancel">Cancel</button>
                    <button type="button" class="btn-submit chip-multiselect-apply">Apply</button>
                </div>
            </div>
        </div>
    `;
}

function renderChipMultiselectChips(root, selectedValues) {
  const chipsContainer = root.querySelector(".chip-multiselect-chips");
  if (!chipsContainer) {
    return;
  }
  if (selectedValues.length === 0) {
    chipsContainer.innerHTML = "<span class=\"chip-multiselect-placeholder\">Select values…</span>";
    return;
  }
  chipsContainer.innerHTML = selectedValues.map(value => `
        <span class="chip-multiselect-chip" data-value="${value}">
            <button type="button" class="chip-multiselect-chip-remove" aria-label="Remove ${value}">×</button>
            <span class="chip-multiselect-chip-label">${value}</span>
        </span>
    `).join("");
}

function syncChipMultiselectCheckboxes(root, selectedValues) {
  const selectedSet = new Set(selectedValues);
  root.querySelectorAll(".chip-multiselect-option input[type=\"checkbox\"]").forEach(checkbox => {
    checkbox.checked = selectedSet.has(checkbox.value);
  });
}

function closeChipMultiselect(root) {
  const dropdown = root.querySelector(".chip-multiselect-dropdown");
  const control = root.querySelector(".chip-multiselect-control");
  if (dropdown) {
    dropdown.hidden = true;
  }
  if (control) {
    control.setAttribute("aria-expanded", "false");
  }
}

function openChipMultiselect(root) {
  const dropdown = root.querySelector(".chip-multiselect-dropdown");
  const control = root.querySelector(".chip-multiselect-control");
  const hiddenInput = root.querySelector("input[type=\"hidden\"]");
  if (!dropdown || !control || !hiddenInput) {
    return;
  }
  syncChipMultiselectCheckboxes(root, getSelectedMultiValues(hiddenInput));
  dropdown.hidden = false;
  control.setAttribute("aria-expanded", "true");
}

function initChipMultiselects(container) {
  container.querySelectorAll(".chip-multiselect").forEach(root => {
    const hiddenInput = root.querySelector("input[type=\"hidden\"]");
    const control = root.querySelector(".chip-multiselect-control");
    const applyButton = root.querySelector(".chip-multiselect-apply");
    const cancelButton = root.querySelector(".chip-multiselect-cancel");
    if (!hiddenInput || !control) {
      return;
    }

    renderChipMultiselectChips(root, getSelectedMultiValues(hiddenInput));

    control.addEventListener("click", (event) => {
      event.preventDefault();
      const isOpen = control.getAttribute("aria-expanded") === "true";
      document.querySelectorAll(".chip-multiselect").forEach(otherRoot => {
        if (otherRoot !== root) {
          closeChipMultiselect(otherRoot);
        }
      });
      if (isOpen) {
        closeChipMultiselect(root);
      } else {
        openChipMultiselect(root);
      }
    });

    root.addEventListener("click", (event) => {
      const removeButton = event.target.closest(".chip-multiselect-chip-remove");
      if (!removeButton) {
        return;
      }
      event.preventDefault();
      event.stopPropagation();
      const chip = removeButton.closest(".chip-multiselect-chip");
      const valueToRemove = chip ? chip.getAttribute("data-value") : null;
      const nextValues = getSelectedMultiValues(hiddenInput).filter(
        value => value !== valueToRemove
      );
      hiddenInput.value = JSON.stringify(nextValues);
      renderChipMultiselectChips(root, nextValues);
      syncChipMultiselectCheckboxes(root, nextValues);
    });

    if (applyButton) {
      applyButton.addEventListener("click", (event) => {
        event.preventDefault();
        const nextValues = Array.from(
          root.querySelectorAll(".chip-multiselect-option input[type=\"checkbox\"]:checked")
        ).map(checkbox => checkbox.value);
        hiddenInput.value = JSON.stringify(nextValues);
        renderChipMultiselectChips(root, nextValues);
        closeChipMultiselect(root);
      });
    }

    if (cancelButton) {
      cancelButton.addEventListener("click", (event) => {
        event.preventDefault();
        syncChipMultiselectCheckboxes(root, getSelectedMultiValues(hiddenInput));
        closeChipMultiselect(root);
      });
    }
  });
}

document.addEventListener("click", (event) => {
  if (event.target.closest(".chip-multiselect")) {
    return;
  }
  document.querySelectorAll(".chip-multiselect").forEach(closeChipMultiselect);
});

