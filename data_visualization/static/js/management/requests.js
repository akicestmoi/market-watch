
async function confirmRequest() {
  if (currentEndpointIndex === null) return;

  const entry = endpointMap.get(currentEndpointIndex);
  if (!entry) return;

  const endpoint = entry.endpoint;
  const index = currentEndpointIndex;

  // Collect query parameters (and path params marked pathParam)
  const queryParams = new URLSearchParams();
  const queryData = {};
  const pathParams = {};
  if (endpoint.query) {
    endpoint.query.forEach((param) => {
      const input = document.getElementById(`query-${index}-${param.name}`);
      if (input) {
        if (param.type === "checkbox") {
          if (input.checked) {
            if (param.pathParam) {
              pathParams[param.name] = "true";
            } else {
              queryParams.append(param.name, "true");
            }
            queryData[param.name] = "true";
          }
        } else if (param.type === "multiselect") {
          const selectedValues = getSelectedMultiValues(input);
          if (selectedValues.length === 0) {
            return;
          }
          const serialize = param.serialize || input.getAttribute("data-serialize") || "csv";
          if (serialize === "repeat") {
            selectedValues.forEach(value => queryParams.append(param.name, value));
            queryData[param.name] = selectedValues;
          } else {
            const csvValue = selectedValues.join(",");
            queryParams.append(param.name, csvValue);
            queryData[param.name] = csvValue;
          }
        } else if (input.value) {
          if (param.pathParam) {
            pathParams[param.name] = input.value;
          } else {
            queryParams.append(param.name, input.value);
          }
          queryData[param.name] = input.value;
        }
      }
    });
  }

  // Build URL (substitute {name} path params when marked)
  let url = endpoint.path;
  Object.entries(pathParams).forEach(([name, value]) => {
    url = url.replace(`{${name}}`, encodeURIComponent(value));
  });
  if (queryParams.toString()) {
    url += "?" + queryParams.toString();
  }

  // Prepare request options
  const options = {
    method: endpoint.method,
    headers: {},
  };

  // Handle body for POST and PATCH (DELETE uses query params only)
  if (["POST", "PATCH"].includes(endpoint.method)) {
    if (endpoint.body) {
      // Check if JSON mode is active
      const jsonModeTab = document.querySelector(`.body-mode-tab[data-index="${index}"][data-mode="json"].active`);
      const rawJsonInput = document.getElementById(`body-raw-json-${index}`);

      if (jsonModeTab && rawJsonInput && rawJsonInput.value.trim()) {
        // JSON mode is active - use raw JSON directly
        try {
          const parsedJson = JSON.parse(rawJsonInput.value.trim());
          options.headers["Content-Type"] = "application/json";
          options.body = JSON.stringify(parsedJson);
        } catch (e) {
          alert("Invalid JSON: " + e.message);
          return;
        }
      } else {
        // Form mode - collect from form fields
        const formData = new FormData();
        let hasBodyData = false;
        const bodyObj = {};

        // For bodyAsList endpoints, directly collect array items from the form
        if (endpoint.bodyAsList) {
          const formContainer = document.getElementById(`body-mode-form-${index}`);
          if (formContainer) {
            const arrayItems = formContainer.querySelectorAll(".json-array-item");
            const arrayData = [];

            arrayItems.forEach((item) => {
              const itemObj = {};
              const inputs = item.querySelectorAll("input, select, textarea");

              inputs.forEach(input => {
                const fieldPath = input.getAttribute("data-field-path");
                if (fieldPath && input.value) {
                  itemObj[fieldPath] = input.value;
                }
              });

              // Only add if item has values
              if (Object.keys(itemObj).length > 0) {
                arrayData.push(itemObj);
              }
            });

            if (arrayData.length > 0) {
              options.headers["Content-Type"] = "application/json";
              options.body = JSON.stringify(arrayData);
              hasBodyData = true;
            }
          }
        } else {
          // Standard form collection for non-list endpoints
          endpoint.body.forEach((param) => {
            const input = document.getElementById(`body-${index}-${param.name}`);
            if (param.type === "multiselect") {
              if (!input) {
                return;
              }
              const selectedValues = getSelectedMultiValues(input);
              // Optional empty multi-select still sends [] when serialize is json.
              if (param.serialize === "json" || !param.required) {
                bodyObj[param.name] = selectedValues;
                hasBodyData = true;
              } else if (selectedValues.length > 0) {
                bodyObj[param.name] = selectedValues;
                hasBodyData = true;
              }
              return;
            }
            if (input) {
              if (param.type === "file") {
                if (input.files && input.files[0]) {
                  formData.append(param.name, input.files[0]);
                  hasBodyData = true;
                }
              } else if (param.type === "json") {
                // Reconstruct JSON from form fields
                const containerId = `body-${index}-${param.name}-container`;
                const jsonContainer = document.getElementById(containerId);
                if (jsonContainer) {
                  const structureType = jsonContainer.getAttribute("data-structure-type");
                  if (structureType === "array") {
                    bodyObj[param.name] = collectArrayValues(jsonContainer);
                    hasBodyData = true;
                  } else if (structureType === "object") {
                    bodyObj[param.name] = collectObjectValues(jsonContainer, param.name);
                    hasBodyData = true;
                  }
                } else {
                  // Fallback: try to parse as JSON from input value
                  const jsonInput = document.getElementById(`body-${index}-${param.name}`);
                  if (jsonInput && jsonInput.value) {
                    try {
                      const parsed = JSON.parse(jsonInput.value);
                      bodyObj[param.name] = parsed;
                      hasBodyData = true;
                    } catch (e) {
                      bodyObj[param.name] = jsonInput.value;
                      hasBodyData = true;
                    }
                  }
                }
              } else if (param.type === "checkbox") {
                if (input.checked) {
                  bodyObj[param.name] = true;
                  hasBodyData = true;
                } else {
                  bodyObj[param.name] = false;
                }
              } else if (param.type === "number") {
                if (input.value) {
                  const numValue = parseFloat(input.value);
                  if (!isNaN(numValue)) {
                    bodyObj[param.name] = numValue;
                    hasBodyData = true;
                  } else {
                    bodyObj[param.name] = input.value;
                    hasBodyData = true;
                  }
                }
              } else if (param.type === "date") {
                if (input.value) {
                  bodyObj[param.name] = input.value;
                  hasBodyData = true;
                }
              } else if (input.value) {
                bodyObj[param.name] = input.value;
                hasBodyData = true;
              }
            }
          });

          if (hasBodyData) {
            // Check if we have file uploads
            const hasFiles = Array.from(formData.entries()).some(([, value]) => value instanceof File);
            if (hasFiles) {
              // If we have files, merge bodyObj into formData
              Object.keys(bodyObj).forEach(key => {
                if (typeof bodyObj[key] === "object") {
                  formData.append(key, JSON.stringify(bodyObj[key]));
                } else {
                  formData.append(key, bodyObj[key]);
                }
              });
              options.body = formData;
            } else {
              // No files, send as JSON
              options.headers["Content-Type"] = "application/json";
              options.body = JSON.stringify(bodyObj);
            }
          }
        }
      }
    }
  }

  // Helper functions to collect JSON values from form
  function collectArrayValues(container) {
    const items = container.querySelectorAll(".json-array-item");
    const array = [];

    items.forEach((item) => {
      const itemData = collectObjectValues(item);
      // Only add if item has at least one non-empty value
      if (Object.keys(itemData).length > 0 && Object.values(itemData).some(v => v !== "" && v !== null && v !== undefined)) {
        array.push(itemData);
      }
    });

    return array;
  }

  function collectObjectValues(container) {
    const obj = {};
    const inputs = container.querySelectorAll("input:not([type=\"file\"]), select, textarea");

    inputs.forEach((input) => {
      if (input.type === "file") {
        return; // Skip file inputs
      }

      // Use data-field-path attribute if available, otherwise parse from ID
      let fieldPath = [];
      if (input.hasAttribute("data-field-path")) {
        fieldPath = [input.getAttribute("data-field-path")];
      } else {
        // Parse from ID: find the field name (last part after all prefixes)
        const fullId = input.id;
        const parts = fullId.split("-");
        // Find the actual field name - it's typically the last part, but we need to handle nested objects
        // Look for nested-object containers to determine hierarchy
        let nestedKey = null;
        const nestedObj = input.closest(".nested-object");
        if (nestedObj) {
          nestedKey = nestedObj.getAttribute("data-nested-key");
        }

        // Get the direct field name (last part of ID)
        const directFieldName = parts[parts.length - 1];

        if (nestedKey) {
          fieldPath = [nestedKey, directFieldName];
        } else {
          fieldPath = [directFieldName];
        }
      }

      if (fieldPath.length === 0) return;

      // Get value
      let value = null;
      if (input.type === "checkbox") {
        value = input.checked;
      } else if (input.type === "number") {
        value = input.value ? parseFloat(input.value) : null;
      } else if (input.type === "date") {
        value = input.value || null;
      } else if (input.tagName === "SELECT") {
        value = input.value || null;
      } else {
        // For text inputs, try to parse as JSON if it looks like JSON
        const textValue = input.value.trim();
        if (textValue.startsWith("[") || textValue.startsWith("{")) {
          try {
            value = JSON.parse(textValue);
          } catch (e) {
            value = textValue;
          }
        } else if (textValue.includes(",") && !textValue.includes("{") && !textValue.includes("[")) {
          // Comma-separated values - treat as array
          value = textValue.split(",").map(v => v.trim()).filter(v => v);
        } else {
          value = textValue || null;
        }
      }

      // Only add non-empty values
      if (value !== null && value !== "" && value !== undefined) {
        // Set nested value using field path
        setNestedValue(obj, fieldPath, value);
      }
    });

    return obj;
  }

  function setNestedValue(obj, path, value) {
    if (path.length === 1) {
      obj[path[0]] = value;
    } else {
      const key = path[0];
      if (!obj[key] || typeof obj[key] !== "object" || Array.isArray(obj[key])) {
        obj[key] = {};
      }
      setNestedValue(obj[key], path.slice(1), value);
    }
  }

  // If DELETE method, show confirmation modal instead
  if (endpoint.method === "DELETE") {
    // Store request data for later execution
    pendingDeleteRequest = { url, options, endpoint, queryData };

    // Close form modal
    closeFormModal();

    // Show delete confirmation modal
    showDeleteConfirmationModal(endpoint, queryData);
    return;
  }

  // For non-DELETE methods, proceed directly
  // Close form modal first
  closeFormModal();

  try {
    // Show loading modal
    showLoadingModal();

    // Make the request
    const response = await fetch(url, options);
    const responseData = await response.json();

    if (
      endpoint.pollDelayedJob &&
      response.status === 202 &&
      responseData &&
      responseData.request_id
    ) {
      const settled = await pollDelayedJobUntilSettled(responseData.request_id);
      hideLoadingModal();
      const isSuccess = settled.data && settled.data.status === "success";
      showResultModal(
        isSuccess,
        settled.status,
        settled.statusText,
        settled.data
      );
      return;
    }

    // Hide loading modal
    hideLoadingModal();

    // Show result modal
    showResultModal(response.ok, response.status, response.statusText, responseData);
  } catch (error) {
    // Hide loading modal
    hideLoadingModal();

    // Show result modal with error
    showResultModal(false, 0, "Error", { error: error.message });
  }
}

function sleepMs(ms) {
  return new Promise((resolve) => {
    setTimeout(resolve, ms);
  });
}

async function pollDelayedJobUntilSettled(requestId) {
  const initialDelayMs = 500;
  const maxDelayMs = 15000;
  const maxWaitMs = 15 * 60 * 1000;
  let delayMs = initialDelayMs;
  const startedAt = Date.now();

  while (Date.now() - startedAt < maxWaitMs) {
    await sleepMs(delayMs);
    const pollResponse = await fetch(`/management/delayed-jobs/${requestId}/`);
    const pollData = await pollResponse.json();
    if (pollResponse.status !== 202) {
      return {
        status: pollResponse.status,
        statusText: pollResponse.statusText,
        data: pollData,
      };
    }
    delayMs = Math.min(delayMs * 2, maxDelayMs);
  }

  throw new Error("Timed out waiting for delayed job");
}

window.pollDelayedJobUntilSettled = pollDelayedJobUntilSettled;

window.confirmRequest = confirmRequest;

async function executeDeleteRequest() {
  if (!pendingDeleteRequest) return;

  const { url, options } = pendingDeleteRequest;

  // Close delete confirmation modal
  closeDeleteConfirmationModal();

  try {
    // Show loading modal
    showLoadingModal();

    // Make the request
    const response = await fetch(url, options);
    const responseData = await response.json();

    // Hide loading modal
    hideLoadingModal();

    // Show result modal
    showResultModal(response.ok, response.status, response.statusText, responseData);

    // Clear pending request
    pendingDeleteRequest = null;
  } catch (error) {
    // Hide loading modal
    hideLoadingModal();

    // Show result modal with error
    showResultModal(false, 0, "Error", { error: error.message });

    // Clear pending request
    pendingDeleteRequest = null;
  }
}

window.executeDeleteRequest = executeDeleteRequest;

function showDeleteConfirmationModal(endpoint, queryData) {
  const modal = document.getElementById("delete-confirmation-modal-overlay");
  const conditionsContainer = document.getElementById("delete-conditions");

  // Build conditions HTML
  let conditionsHtml = "";
  let hasConditions = false;

  if (endpoint.query && endpoint.query.length > 0) {
    endpoint.query.forEach((param) => {
      const formattedName = formatParameterName(param.name);
      const value = queryData[param.name];

      if (value !== undefined && value !== null && value !== "") {
        hasConditions = true;
        conditionsHtml += `
                    <div class="delete-condition-item">
                        <span class="delete-condition-label">${formattedName}:</span>
                        <span class="delete-condition-value">${value}</span>
                    </div>
                `;
      }
    });
  }

  if (!hasConditions) {
    conditionsHtml = "<div class=\"delete-condition-item delete-condition-empty\">No specific conditions - all matching records will be deleted</div>";
  }

  conditionsContainer.innerHTML = conditionsHtml;

  // Show modal
  modal.classList.add("active");
}

function closeDeleteConfirmationModal() {
  const modal = document.getElementById("delete-confirmation-modal-overlay");
  modal.classList.remove("active");
  pendingDeleteRequest = null;
}

function showResultModal(isSuccess, status, statusText, data) {
  const modal = document.getElementById("result-modal-overlay");
  const modalHeader = document.getElementById("result-modal-header");
  const modalTitle = document.getElementById("result-modal-title");
  const modalContent = document.getElementById("result-modal-content");

  // Update header styling
  modalHeader.className = `result-modal-header ${isSuccess ? "success" : "error"}`;
  modalTitle.className = `result-modal-title ${isSuccess ? "success" : "error"}`;
  modalTitle.textContent = isSuccess ? "Success" : "Error";

  // Update content
  const statusInfo = status ? `Status: ${status} ${statusText}\n\n` : "";
  modalContent.textContent = statusInfo + JSON.stringify(data, null, 2);

  // Show modal
  modal.classList.add("active");
}

function closeResultModal() {
  const modal = document.getElementById("result-modal-overlay");
  modal.classList.remove("active");
}

function showLoadingModal(message) {
  if (typeof window.showInPageLoader === "function") {
    window.showInPageLoader(message || "Processing request…");
    return;
  }
  const modal = document.getElementById("loading-modal-overlay");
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

// Close modals when clicking outside
document.addEventListener("click", function(event) {
  const formModal = document.getElementById("form-modal-overlay");
  const resultModal = document.getElementById("result-modal-overlay");
  const deleteConfirmationModal = document.getElementById("delete-confirmation-modal-overlay");

  if (event.target === formModal) {
    closeFormModal();
  }
  if (event.target === resultModal) {
    closeResultModal();
  }
  if (event.target === deleteConfirmationModal) {
    closeDeleteConfirmationModal();
  }
});
