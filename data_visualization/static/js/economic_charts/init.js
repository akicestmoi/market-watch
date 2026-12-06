function renderCharts() {
  const chartGrid = document.getElementById("chart-grid");
  chartGrid.innerHTML = "";
  chartGrid.className = "chart-sections";

  const compositionPanelsByCategory = {};
  compositionPanels.forEach((panel) => {
    const categoryStr = getLabelString(panel.category);
    if (!compositionPanelsByCategory[categoryStr]) {
      compositionPanelsByCategory[categoryStr] = [];
    }
    compositionPanelsByCategory[categoryStr].push(panel);
  });

  const industryPanelsByCategory = {};
  industryProfitabilityPanels.forEach((panel) => {
    const categoryStr = getLabelString(panel.category);
    if (!industryPanelsByCategory[categoryStr]) {
      industryPanelsByCategory[categoryStr] = [];
    }
    industryPanelsByCategory[categoryStr].push(panel);
  });

  const tradePanelsByCategory = {};
  tradeRankingPanels.forEach((panel) => {
    const categoryStr = getLabelString(panel.category);
    if (!tradePanelsByCategory[categoryStr]) {
      tradePanelsByCategory[categoryStr] = [];
    }
    tradePanelsByCategory[categoryStr].push(panel);
  });

  categories.forEach((category) => {
    const categoryStr = getLabelString(category);
    const slots = (chartSlotsByCategory[categoryStr] || []).filter(
      (slot) => slot.hasIndicators
    );
    const categoryCompositionPanels = compositionPanelsByCategory[categoryStr] || [];
    const categoryIndustryPanels = industryPanelsByCategory[categoryStr] || [];
    const categoryTradePanels = tradePanelsByCategory[categoryStr] || [];
    if (
      slots.length === 0 &&
      categoryCompositionPanels.length === 0 &&
      categoryIndustryPanels.length === 0 &&
      categoryTradePanels.length === 0
    ) {
      return;
    }

    const section = document.createElement("section");
    section.className = "chart-category-section";

    const sectionTitle = document.createElement("h2");
    sectionTitle.className = "chart-category-title";
    sectionTitle.textContent = categoryStr;
    section.appendChild(sectionTitle);

    const sectionGrid = document.createElement("div");
    sectionGrid.className = "chart-grid";
    section.appendChild(sectionGrid);
    chartGrid.appendChild(section);

    slots.forEach((slot) => {
      sectionGrid.appendChild(
        renderChartCard(slot.category, slot.subcategory, slot.slotKey)
      );
    });
    categoryCompositionPanels.forEach((panel) => {
      renderCompositionCard(panel, sectionGrid);
    });
    categoryIndustryPanels.forEach((panel) => {
      renderIndustryProfitabilityCards(panel, sectionGrid);
    });
    groupTradePanelsByLocation(categoryTradePanels).forEach((locationPanels) => {
      renderTradeRankingCard(locationPanels, sectionGrid);
    });
  });
}

// ==========================================
// Initialize
// ==========================================

document.addEventListener("DOMContentLoaded", () => {
  restorePreservedScroll();
  initializeRegionButtons();
  initializePeriodWindowSelect();
  initializeCountriesMultiselect();
  renderCharts();
});
