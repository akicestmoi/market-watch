// Store endpoint references
const endpointMap = new Map();
let currentEndpointIndex = null;
let pendingDeleteRequest = null; // Store delete request data for confirmation

// Add Escape key listener to close modals
document.addEventListener("keydown", function(event) {
  if (event.key === "Escape" || event.keyCode === 27) {
    const formModal = document.getElementById("form-modal-overlay");
    const resultModal = document.getElementById("result-modal-overlay");
    const deleteConfirmationModal = document.getElementById("delete-confirmation-modal-overlay");

    // Close modals in order of priority (most specific first).
    // Loading modal is intentionally not closable with Escape.
    if (deleteConfirmationModal && deleteConfirmationModal.classList.contains("active")) {
      closeDeleteConfirmationModal();
    } else if (formModal && formModal.classList.contains("active")) {
      closeFormModal();
    } else if (resultModal && resultModal.classList.contains("active")) {
      closeResultModal();
    }
  }
});

function formatDatabaseSizeBytes(sizeBytes) {
  if (!sizeBytes || sizeBytes <= 0) {
    return "0 bytes";
  }
  if (sizeBytes < 1024) {
    return `${sizeBytes} bytes`;
  }
  if (sizeBytes < 1024 * 1024) {
    // Whole kB only — decimals start at MB.
    return `${Math.round(sizeBytes / 1024)} kB`;
  }
  if (sizeBytes < 1024 * 1024 * 1024) {
    return `${(sizeBytes / (1024 * 1024)).toFixed(2)} MB`;
  }
  return `${(sizeBytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

function renderDatabaseInformation() {
  const container = document.getElementById("database-info-container");
  if (!container) return;

  const databaseInfo = window.databaseInfoJSON || [];

  if (databaseInfo.length === 0) {
    container.innerHTML = "<p>No database information available.</p>";
    return;
  }

  const totalCount = databaseInfo.reduce((sum, table) => sum + (table.count || 0), 0);
  const totalSizeBytes = databaseInfo.reduce(
    (sum, table) => sum + (table.size_bytes || 0),
    0,
  );
  const totalSizeStr = formatDatabaseSizeBytes(totalSizeBytes);

  let html = `
        <div class="management-table-wrap">
            <table class="management-table database-info-table">
                <thead>
                    <tr>
                        <th>Table Name</th>
                        <th class="database-info-col-count">Number of Elements</th>
                        <th class="database-info-col-size">Size</th>
                    </tr>
                </thead>
                <tbody>
            <tr class="database-info-total-row">
                <td>Total</td>
                <td class="database-info-col-count">${totalCount.toLocaleString()}</td>
                <td class="database-info-col-size">${totalSizeStr}</td>
            </tr>
    `;

  databaseInfo.forEach((table) => {
    html += `
            <tr>
                <td>${table.display_name || table.name}</td>
                <td class="database-info-col-count">${(table.count || 0).toLocaleString()}</td>
                <td class="database-info-col-size">${table.size || "Unknown"}</td>
            </tr>
        `;
  });

  html += `
        </tbody>
    </table>
    </div>
    `;

  container.innerHTML = html;
}

// Initialize the management interface
document.addEventListener("DOMContentLoaded", function () {
  // Render database information
  renderDatabaseInformation();

  let globalIndex = 0;

  // Render quick actions endpoints
  const quickActionsContainer = document.getElementById("quick-actions-endpoints");
  Object.entries(ENDPOINTS.quickActions).forEach(([subcategory, endpoints]) => {
    const sortedEndpoints = sortEndpointsByMethod(endpoints);
    const subcategorySection = createSubcategorySection(subcategory, {
      collapsible: false,
    });
    quickActionsContainer.appendChild(subcategorySection.container);
    sortedEndpoints.forEach((endpoint) => {
      const card = createEndpointCard(endpoint, globalIndex, "quickActions");
      subcategorySection.grid.appendChild(card);
      endpointMap.set(globalIndex, { category: "quickActions", subcategory, endpoint });
      globalIndex++;
    });
  });

  // Render management endpoints
  const managementContainer = document.getElementById("management-endpoints");
  if (managementContainer && ENDPOINTS.management) {
    Object.entries(ENDPOINTS.management).forEach(([subcategory, endpoints]) => {
      const sortedEndpoints = sortEndpointsByMethod(endpoints);
      const subcategorySection = createSubcategorySection(subcategory);
      managementContainer.appendChild(subcategorySection.container);
      sortedEndpoints.forEach((endpoint) => {
        const card = createEndpointCard(endpoint, globalIndex, "management");
        subcategorySection.grid.appendChild(card);
        endpointMap.set(globalIndex, {
          category: "management",
          subcategory,
          endpoint,
        });
        globalIndex++;
      });
    });
  }

  // Render market data endpoints
  const marketContainer = document.getElementById("market-data-endpoints");
  Object.entries(ENDPOINTS.marketData).forEach(([subcategory, endpoints]) => {
    const sortedEndpoints = sortEndpointsByMethod(endpoints);
    const subcategorySection = createSubcategorySection(subcategory);
    marketContainer.appendChild(subcategorySection.container);
    sortedEndpoints.forEach((endpoint) => {
      const card = createEndpointCard(endpoint, globalIndex, "marketData");
      subcategorySection.grid.appendChild(card);
      endpointMap.set(globalIndex, { category: "marketData", subcategory, endpoint });
      globalIndex++;
    });
  });

  // Render bond market endpoints
  const bondMarketContainer = document.getElementById("bond-market-endpoints");
  if (bondMarketContainer && ENDPOINTS.bondMarket) {
    Object.entries(ENDPOINTS.bondMarket).forEach(([subcategory, endpoints]) => {
      const sortedEndpoints = sortEndpointsByMethod(endpoints);
      const subcategorySection = createSubcategorySection(subcategory);
      bondMarketContainer.appendChild(subcategorySection.container);
      sortedEndpoints.forEach((endpoint) => {
        const card = createEndpointCard(endpoint, globalIndex, "bondMarket");
        subcategorySection.grid.appendChild(card);
        endpointMap.set(globalIndex, {
          category: "bondMarket",
          subcategory,
          endpoint,
        });
        globalIndex++;
      });
    });
  }

  // Render economic data endpoints
  const economicContainer = document.getElementById("economic-data-endpoints");
  Object.entries(ENDPOINTS.economicData).forEach(([subcategory, endpoints]) => {
    const sortedEndpoints = sortEndpointsByMethod(endpoints);
    const subcategorySection = createSubcategorySection(subcategory);
    economicContainer.appendChild(subcategorySection.container);
    sortedEndpoints.forEach((endpoint) => {
      const card = createEndpointCard(endpoint, globalIndex, "economicData");
      subcategorySection.grid.appendChild(card);
      endpointMap.set(globalIndex, { category: "economicData", subcategory, endpoint });
      globalIndex++;
    });
  });

  // Render central bank data endpoints
  const centralBankContainer = document.getElementById("central-bank-data-endpoints");
  Object.entries(ENDPOINTS.centralBankData).forEach(([subcategory, endpoints]) => {
    const sortedEndpoints = sortEndpointsByMethod(endpoints);
    const subcategorySection = createSubcategorySection(subcategory);
    centralBankContainer.appendChild(subcategorySection.container);
    sortedEndpoints.forEach((endpoint) => {
      const card = createEndpointCard(endpoint, globalIndex, "centralBankData");
      subcategorySection.grid.appendChild(card);
      endpointMap.set(globalIndex, { category: "centralBankData", subcategory, endpoint });
      globalIndex++;
    });
  });

  // Render research agent endpoints
  const researchContainer = document.getElementById("market-analysis-endpoints");
  if (researchContainer && ENDPOINTS.marketAnalysis) {
    Object.entries(ENDPOINTS.marketAnalysis).forEach(([subcategory, endpoints]) => {
      const sortedEndpoints = sortEndpointsByMethod(endpoints);
      const subcategorySection = createSubcategorySection(subcategory);
      researchContainer.appendChild(subcategorySection.container);
      sortedEndpoints.forEach((endpoint) => {
        const card = createEndpointCard(endpoint, globalIndex, "marketAnalysis");
        subcategorySection.grid.appendChild(card);
        endpointMap.set(globalIndex, { category: "marketAnalysis", subcategory, endpoint });
        globalIndex++;
      });
    });
  }

  initCollapsibleSections();
});

function createSubcategorySection(subcategory, options = {}) {
  const collapsible = options.collapsible !== false;
  const container = document.createElement("div");
  container.className = collapsible
    ? "subcategory-section collapsible-section is-collapsed"
    : "subcategory-section";

  const title = document.createElement("h3");
  title.className = collapsible
    ? "subcategory-title collapsible-toggle"
    : "subcategory-title";
  if (collapsible) {
    title.setAttribute("role", "button");
    title.setAttribute("tabindex", "0");
    title.setAttribute("aria-expanded", "false");
  }
  title.textContent = subcategory;
  container.appendChild(title);

  const grid = document.createElement("div");
  grid.className = collapsible
    ? "endpoints-grid collapsible-body"
    : "endpoints-grid";
  container.appendChild(grid);

  return { container, grid };
}

function setCollapsibleExpanded(section, isExpanded) {
  section.classList.toggle("is-collapsed", !isExpanded);
  const toggle = section.querySelector(":scope > .collapsible-toggle");
  if (toggle) {
    toggle.setAttribute("aria-expanded", isExpanded ? "true" : "false");
  }
}

function toggleCollapsibleSection(section) {
  setCollapsibleExpanded(section, section.classList.contains("is-collapsed"));
}

function initCollapsibleSections() {
  document.querySelectorAll(".collapsible-section").forEach((section) => {
    const toggle = section.querySelector(":scope > .collapsible-toggle");
    if (!toggle || toggle.dataset.collapseBound === "true") {
      return;
    }
    toggle.dataset.collapseBound = "true";

    const onToggle = (event) => {
      if (event.target.closest("a, button")) {
        return;
      }
      event.preventDefault();
      toggleCollapsibleSection(section);
    };

    toggle.addEventListener("click", onToggle);
    toggle.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        onToggle(event);
      }
    });
  });
}

function createEndpointCard(endpoint, index, category) {
  const card = document.createElement("div");
  const methodClass = `endpoint-card-method-${endpoint.method.toLowerCase()}`;
  card.className = `endpoint-card ${methodClass}`;
  card.id = `endpoint-${index}`;
  card.dataset.category = category;
  card.onclick = () => openFormModal(index);

  card.innerHTML = `
        <div class="endpoint-name">${endpoint.name}</div>
        <div class="endpoint-description">${endpoint.description}</div>
    `;

  return card;
}

function openFormModal(index) {
  currentEndpointIndex = index;
  const entry = endpointMap.get(index);
  if (!entry) return;

  const endpoint = entry.endpoint;
  const modal = document.getElementById("form-modal-overlay");
  const modalTitle = document.getElementById("form-modal-title");
  const modalBody = document.getElementById("form-modal-body");
  const subtitleBlock = document.getElementById("form-modal-subtitle-block");
  const modalDescription = document.getElementById("form-modal-description");
  const modalHelp = document.getElementById("form-modal-help");

  modalTitle.textContent = endpoint.name;
  const helpText = endpoint.help || "";
  if (subtitleBlock && modalDescription && modalHelp) {
    const hasDescription = Boolean(endpoint.description);
    const hasHelp = Boolean(helpText);
    modalDescription.textContent = endpoint.description || "";
    modalDescription.hidden = !hasDescription;
    modalHelp.textContent = helpText;
    modalHelp.hidden = !hasHelp;
    subtitleBlock.hidden = !hasDescription && !hasHelp;
  }
  modalBody.innerHTML = createFormFields(endpoint, index);
  initChipMultiselects(modalBody);

  // Attach event listeners to "Add" buttons after modal is populated
  modalBody.querySelectorAll(".btn-add-element").forEach(btn => {
    btn.addEventListener("click", function() {
      const fieldId = this.getAttribute("data-field-id");
      const fieldName = this.getAttribute("data-field-name");
      const elementStructureJson = this.getAttribute("data-element-structure");
      const prefix = this.getAttribute("data-prefix");
      const elementTitle = this.getAttribute("data-element-title") || "Item";
      const nestedSelectOptionsJson = this.getAttribute("data-nested-select-options");
      addArrayElement(
        fieldId,
        fieldName,
        elementStructureJson,
        prefix,
        elementTitle,
        nestedSelectOptionsJson
      );
    });
  });

  modal.classList.add("active");
}

function closeFormModal() {
  const modal = document.getElementById("form-modal-overlay");
  modal.classList.remove("active");
  currentEndpointIndex = null;
}
