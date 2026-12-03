
function createFormFields(endpoint, index) {
  const hasQuery = Boolean(endpoint.query && endpoint.query.length > 0);
  const hasBody = Boolean(endpoint.body && endpoint.body.length > 0);
  let html = "";

  // Query parameters
  if (hasQuery) {
    endpoint.query.forEach((param) => {
      html += createFormField(param, `query-${index}`, false, endpoint);
    });
  }

  // Body parameters - add tabs for POST/PATCH/PUT with JSON body
  if (hasBody) {
    const hasJsonBody = endpoint.body.some(p => p.type === "json");
    const isPostLike = ["POST", "PATCH", "PUT"].includes(endpoint.method);

    if (hasJsonBody && isPostLike) {
      // Create tabbed interface for Form vs JSON
      const jsonExample = endpoint.body.find(p => p.type === "json")?.example || "[]";

      html += `
                <div class="body-mode-tabs" style="margin-bottom: 1rem;">
                    <button type="button" class="body-mode-tab active" data-mode="form" data-index="${index}" onclick="switchBodyMode(${index}, 'form')">Form</button>
                    <button type="button" class="body-mode-tab" data-mode="json" data-index="${index}" onclick="switchBodyMode(${index}, 'json')">JSON</button>
                </div>
                <div id="body-mode-form-${index}" class="body-mode-content active">
            `;

      endpoint.body.forEach((param) => {
        html += createFormField(param, `body-${index}`, true, endpoint);
      });

      html += `
                </div>
                <div id="body-mode-json-${index}" class="body-mode-content" style="display: none;">
                    <div class="form-group">
                        <label for="body-raw-json-${index}">JSON Body (required)</label>
                        <textarea id="body-raw-json-${index}" name="raw_json" rows="10" placeholder='${jsonExample.replace(/'/g, "&#39;")}' style="width: 100%; box-sizing: border-box; font-family: monospace; font-size: 0.9rem;"></textarea>
                        <small style="display: block; margin-top: 0.25rem; color: #64748b; font-size: 0.85rem;">Enter valid JSON directly</small>
                    </div>
                </div>
            `;
    } else {
      // Regular body fields without tabs
      endpoint.body.forEach((param) => {
        html += createFormField(param, `body-${index}`, true, endpoint);
      });
    }
  }

  if (!hasQuery && !hasBody) {
    html += "<p class=\"endpoint-no-params\">No parameters required for this endpoint.</p>";
  }

  return html;
}

function switchBodyMode(index, mode) {
  // Update tab buttons
  document.querySelectorAll(`.body-mode-tab[data-index="${index}"]`).forEach(btn => {
    btn.classList.toggle("active", btn.getAttribute("data-mode") === mode);
  });

  // Update content visibility
  const formContent = document.getElementById(`body-mode-form-${index}`);
  const jsonContent = document.getElementById(`body-mode-json-${index}`);

  if (formContent) formContent.style.display = mode === "form" ? "block" : "none";
  if (jsonContent) jsonContent.style.display = mode === "json" ? "block" : "none";
}

window.switchBodyMode = switchBodyMode;

function createFormField(param, prefix, isBody, endpoint = null) {
  const fieldId = `${prefix}-${param.name}`;
  const required = param.required ? "required" : "";
  const formattedName = formatParameterName(param.name);
  const requiredText = param.required ? "(required)" : "(optional)";
  let inputHtml = "";

  if (param.type === "select") {
    const options = getParamOptions(param);
    inputHtml = `
            <select id="${fieldId}" name="${param.name}" ${required} style="width: 100%; box-sizing: border-box;">
                ${buildSelectOptionsHtml(options, true)}
            </select>
        `;
  } else if (param.type === "multiselect") {
    const options = getParamOptions(param);
    const serialize = param.serialize || (isBody ? "json" : "csv");
    inputHtml = `
            ${buildChipMultiselectHtml(fieldId, param.name, options, serialize, required)}
            <span class="field-hint">${param.help || "Values can be ticked in the list, then confirmed with Apply."}</span>
        `;
  } else if (param.type === "checkbox") {
    inputHtml = `
            <div class="checkbox-label">
                <input type="checkbox" id="${fieldId}" name="${param.name}" ${required}>
                <label for="${fieldId}">${formattedName} ${requiredText}</label>
            </div>
        `;
    // For checkboxes, return early since the label is inside the inputHtml
    return `
            <div class="form-group">
                ${inputHtml}
            </div>
        `;
  } else if (param.type === "json") {
    // Parse example to determine structure (array or object)
    let jsonStructure = null;
    if (param.example) {
      try {
        jsonStructure = JSON.parse(param.example);
      } catch (e) {
        // If example is not valid JSON, treat as simple text input
        inputHtml = `
                    <input type="text" id="${fieldId}" name="${param.name}" ${required} placeholder="${param.placeholder || param.example || "Enter value"}" style="width: 100%; box-sizing: border-box;">
                    ${param.example ? `<small style="display: block; margin-top: 0.25rem; color: #64748b; font-size: 0.85rem;">Example: ${param.example}</small>` : ""}
                `;
        return `
                    <div class="form-group">
                        <label for="${fieldId}">${formattedName} ${requiredText}</label>
                        ${inputHtml}
                    </div>
                `;
      }
    }

    // Generate dynamic JSON form based on structure
    const elementTitle = getElementTitle(endpoint);
    const jsonFormHtml = generateJsonFormField(
      fieldId,
      param.name,
      jsonStructure,
      prefix,
      required,
      requiredText,
      formattedName,
      elementTitle,
      param.nestedSelectOptions || null
    );
    return jsonFormHtml;
  } else if (param.type === "file") {
    inputHtml = `
            <div class="file-input-row">
                <input type="file" id="${fieldId}" name="${param.name}" class="file-input-hidden" ${required}
                    onchange="updateFileInputLabel('${fieldId}')">
                <button type="button" class="btn-submit file-input-button"
                    onclick="document.getElementById('${fieldId}').click()">
                    Choose file
                </button>
                <span class="file-input-name" id="${fieldId}-label" aria-live="polite">No file chosen</span>
            </div>
        `;
  } else if (param.type === "number") {
    inputHtml = `
            <input type="number" id="${fieldId}" name="${param.name}" ${required} placeholder="${param.placeholder || ""}" style="width: 100%; box-sizing: border-box;">
        `;
  } else if (param.type === "date") {
    // Prefill single-day as-of fields; leave optional range bounds empty so the
    // API can apply its own lookback / forward window defaults.
    const asOfFieldNames = new Set([
      "date",
      "reporting_date",
      "as_of",
      "price_date",
      "reference_date",
    ]);
    const defaultDate =
      param.required || asOfFieldNames.has(param.name)
        ? (window.marketWatchAsOfDate || "")
        : "";
    inputHtml = `
            <input type="date" id="${fieldId}" name="${param.name}" ${required} value="${defaultDate}" style="width: 100%; box-sizing: border-box;">
        `;
  } else {
    inputHtml = `
            <input type="${param.type}" id="${fieldId}" name="${param.name}" ${required} placeholder="${param.placeholder || ""}" style="width: 100%; box-sizing: border-box;">
        `;
  }

  return `
        <div class="form-group">
            <label for="${fieldId}">${formattedName} ${requiredText}</label>
            ${inputHtml}
        </div>
    `;
}

function getElementTitle(endpoint) {
  if (!endpoint) return "Item";

  const endpointName = endpoint.name.toLowerCase();
  const endpointDesc = (endpoint.description || "").toLowerCase();

  // Determine title based on endpoint name/description
  if (endpointName.includes("price") || endpointDesc.includes("price")) {
    return "Price";
  } else if (endpointName.includes("economic") || endpointDesc.includes("economic") || endpointName.includes("indicator")) {
    return "Economic Data";
  } else if (endpointName.includes("stir") || endpointDesc.includes("stir")) {
    return "STIR Futures";
  } else if (endpointName.includes("asset") || endpointDesc.includes("asset")) {
    return "Asset";
  } else if (endpointName.includes("central bank") || endpointDesc.includes("central bank")) {
    return "Central Bank Data";
  } else if (endpointName.includes("meeting") || endpointDesc.includes("meeting")) {
    return "Meeting";
  } else if (endpointName.includes("holiday") || endpointDesc.includes("holiday")) {
    return "Holiday";
  } else if (endpointName.includes("schedule") || endpointDesc.includes("schedule")) {
    return "Schedule";
  }

  // Default: use generic "Item"
  return "Item";
}

function generateJsonFormField(
  fieldId,
  fieldName,
  jsonStructure,
  prefix,
  required,
  requiredText,
  formattedName,
  elementTitle = "Item",
  nestedSelectOptions = null
) {
  if (Array.isArray(jsonStructure)) {
    // Handle array: show each element with sub-fields and "Add new element" button
    const containerId = `${fieldId}-container`;
    const nestedSelectOptionsJson = JSON.stringify(nestedSelectOptions || {});

    let html = `
            <div class="json-form-container" id="${containerId}" data-field-name="${fieldName}" data-structure-type="array">
                <label style="display: block; margin-bottom: 0.5rem; font-weight: 500;">${formattedName} ${requiredText}</label>
                <div class="json-array-items" id="${fieldId}-items">
        `;

    // Add first element if array has items
    if (jsonStructure.length > 0) {
      html += generateArrayElement(
        fieldId,
        fieldName,
        jsonStructure[0],
        0,
        prefix,
        elementTitle,
        nestedSelectOptions
      );
    } else {
      // Empty array - add one empty element
      html += generateArrayElement(
        fieldId,
        fieldName,
        {},
        0,
        prefix,
        elementTitle,
        nestedSelectOptions
      );
    }

    // Store element structure in data attribute to avoid JSON escaping issues
    const elementStructureJson = JSON.stringify(jsonStructure[0] || {});
    html += `
                </div>
                <button type="button" class="btn-submit btn-add-element"
                        data-field-id="${fieldId}"
                        data-field-name="${fieldName}"
                        data-element-structure='${elementStructureJson.replace(/'/g, "&apos;")}'
                        data-prefix="${prefix}"
                        data-element-title="${elementTitle}"
                        data-nested-select-options='${nestedSelectOptionsJson.replace(/'/g, "&apos;")}'
                        style="margin-top: 0.5rem;">
                    Add
                </button>
            </div>
        `;

    return html;
  } else if (jsonStructure && typeof jsonStructure === "object") {
    // Handle object: show all keys as form fields
    return generateObjectFields(
      fieldId,
      fieldName,
      jsonStructure,
      prefix,
      required,
      requiredText,
      formattedName,
      nestedSelectOptions
    );
  } else {
    // Fallback: simple text input
    return `
            <div class="form-group">
                <label for="${fieldId}">${formattedName} ${requiredText}</label>
                <input type="text" id="${fieldId}" name="${fieldName}" ${required} placeholder="Enter JSON value" style="width: 100%; box-sizing: border-box;">
            </div>
        `;
  }
}

function generateArrayElement(
  fieldId,
  fieldName,
  elementStructure,
  index,
  prefix,
  elementTitle = "Item",
  nestedSelectOptions = null
) {
  const elementId = `${fieldId}-item-${index}`;
  let html = `
        <div class="json-array-item" id="${elementId}" data-index="${index}" data-field-name="${fieldName}" style="border: 1px solid #cbd5e1; border-radius: 0.375rem; padding: 1rem; margin-bottom: 0.5rem; background-color: #f8fafc;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem;">
                <strong style="color: #475569;">${elementTitle} ${index + 1}</strong>
                <button type="button" class="btn-cancel" onclick="removeArrayElement('${elementId}')" style="padding: 0.25rem 0.75rem; font-size: 0.85rem;">
                    Remove
                </button>
            </div>
            <div class="json-object-fields">
    `;

  // Generate fields for each key in the element object
  if (elementStructure && typeof elementStructure === "object") {
    Object.keys(elementStructure).forEach(key => {
      const value = elementStructure[key];
      html += generateFieldForValue(
        `${elementId}-${key}`,
        key,
        value,
        prefix,
        fieldName,
        nestedSelectOptions
      );
    });
  }

  html += `
            </div>
        </div>
    `;

  return html;
}

function generateObjectFields(
  fieldId,
  fieldName,
  objStructure,
  prefix,
  required,
  requiredText,
  formattedName,
  nestedSelectOptions = null
) {
  let html = `
        <div class="json-form-container" id="${fieldId}-container" data-field-name="${fieldName}" data-structure-type="object">
            <label style="display: block; margin-bottom: 0.5rem; font-weight: 500;">${formattedName} ${requiredText}</label>
            <div class="json-object-fields" style="border: 1px solid #cbd5e1; border-radius: 0.375rem; padding: 1rem; background-color: #f8fafc;">
    `;

  Object.keys(objStructure).forEach(key => {
    const value = objStructure[key];
    html += generateFieldForValue(
      `${fieldId}-${key}`,
      key,
      value,
      prefix,
      fieldName,
      nestedSelectOptions
    );
  });

  html += `
            </div>
        </div>
    `;

  return html;
}

function generateFieldForValue(
  fieldId,
  fieldName,
  value,
  prefix,
  baseFieldName = "",
  nestedSelectOptions = null
) {
  const formattedName = formatParameterName(fieldName);
  let inputHtml = "";

  if (Array.isArray(value)) {
    // Nested array - create a simple text input for now (could be enhanced)
    inputHtml = `
            <input type="text" id="${fieldId}" name="${fieldName}" data-field-path="${fieldName}" placeholder='${JSON.stringify(value)}' style="width: 100%; box-sizing: border-box;">
            <small style="display: block; margin-top: 0.25rem; color: #64748b; font-size: 0.85rem;">Array: Enter comma-separated values or JSON array</small>
        `;
  } else if (value && typeof value === "object") {
    // Nested object - recursively generate fields
    let nestedHtml = `
            <div class="nested-object" data-nested-key="${fieldName}" style="border: 1px solid #e2e8f0; border-radius: 0.25rem; padding: 0.75rem; margin-top: 0.5rem; background-color: white;">
                <strong style="color: #475569; display: block; margin-bottom: 0.5rem;">${formattedName}</strong>
        `;

    Object.keys(value).forEach(nestedKey => {
      nestedHtml += generateFieldForValue(
        `${fieldId}-${nestedKey}`,
        nestedKey,
        value[nestedKey],
        prefix,
        baseFieldName,
        nestedSelectOptions
      );
    });

    nestedHtml += "</div>";
    return `
            <div class="form-group" style="margin-bottom: 1rem;">
                <label for="${fieldId}" style="display: block; margin-bottom: 0.25rem; font-weight: 500;">${formattedName}</label>
                ${nestedHtml}
            </div>
        `;
  } else {
    const overrideOptionsFrom = nestedSelectOptions && nestedSelectOptions[fieldName];
    const closedOptions = overrideOptionsFrom
      ? getParamOptions({ optionsFrom: overrideOptionsFrom })
      : getNestedFieldOptions(fieldName);

    if (closedOptions && closedOptions.length > 0) {
      inputHtml = `
            <select id="${fieldId}" name="${fieldName}" data-field-path="${fieldName}" style="width: 100%; box-sizing: border-box;">
                ${buildSelectOptionsHtml(closedOptions, true)}
            </select>
        `;
    } else {
      // Simple value - determine input type
      // Check if field name contains 'date' to use date picker
      const isDateField = fieldName.toLowerCase().includes("date");
      const looksLikeIsoDate = Boolean(
        value && String(value).match(/^\d{4}-\d{2}-\d{2}/)
      );
      const inputType = typeof value === "number" ? "number" :
        isDateField || looksLikeIsoDate ? "date" : "text";

      // Date fields default to the Market Watch as-of (Paris T-1 business day).
      const defaultDate = window.marketWatchAsOfDate || "";
      const inputValue = inputType === "date" ? defaultDate : "";
      const placeholderHint = value || "";
      inputHtml = `
            <input type="${inputType}" id="${fieldId}" name="${fieldName}" data-field-path="${fieldName}" value="${inputValue}" placeholder="${placeholderHint}" style="width: 100%; box-sizing: border-box;">
        `;
    }
  }

  return `
        <div class="form-group" style="margin-bottom: 1rem;">
            <label for="${fieldId}" style="display: block; margin-bottom: 0.25rem; font-weight: 500;">${formattedName}</label>
            ${inputHtml}
        </div>
    `;
}

// Global function to add array element
function addArrayElement(
  fieldId,
  fieldName,
  elementStructureJson,
  prefix,
  elementTitle = "Item",
  nestedSelectOptionsJson = null
) {
  const itemsContainer = document.getElementById(`${fieldId}-items`);
  if (!itemsContainer) {
    console.error("Items container not found:", `${fieldId}-items`);
    return;
  }

  // Parse the element structure from JSON string
  let elementStructure;
  try {
    // Unescape HTML entities if needed
    const unescaped = elementStructureJson.replace(/&apos;/g, "'").replace(/&#39;/g, "'");
    elementStructure = JSON.parse(unescaped);
  } catch (e) {
    console.error("Error parsing element structure:", e, elementStructureJson);
    elementStructure = {};
  }

  let nestedSelectOptions = null;
  if (nestedSelectOptionsJson) {
    try {
      const unescapedOptions = nestedSelectOptionsJson
        .replace(/&apos;/g, "'")
        .replace(/&#39;/g, "'");
      nestedSelectOptions = JSON.parse(unescapedOptions);
    } catch (e) {
      console.error("Error parsing nested select options:", e, nestedSelectOptionsJson);
      nestedSelectOptions = null;
    }
  }

  const existingItems = itemsContainer.querySelectorAll(".json-array-item");
  const newIndex = existingItems.length;

  const newElement = document.createElement("div");
  newElement.innerHTML = generateArrayElement(
    fieldId,
    fieldName,
    elementStructure,
    newIndex,
    prefix,
    elementTitle,
    nestedSelectOptions
  );
  const elementNode = newElement.firstElementChild;
  if (elementNode) {
    itemsContainer.appendChild(elementNode);
  } else {
    console.error("Failed to create array element");
  }
}

function updateFileInputLabel(fieldId) {
  const input = document.getElementById(fieldId);
  const label = document.getElementById(`${fieldId}-label`);
  if (!input || !label) {
    return;
  }
  const selectedFile = input.files && input.files[0];
  label.textContent = selectedFile ? selectedFile.name : "No file chosen";
}

// Make it available globally for onclick handlers (fallback)
window.addArrayElement = addArrayElement;
window.updateFileInputLabel = updateFileInputLabel;

// Global function to remove array element
window.removeArrayElement = function(elementId) {
  const element = document.getElementById(elementId);
  if (element) {
    element.remove();
    // Re-index remaining elements
    const container = element.closest(".json-array-items");
    if (container) {
      const items = container.querySelectorAll(".json-array-item");
      items.forEach((item, index) => {
        item.setAttribute("data-index", index);
      });
    }
  }
};
