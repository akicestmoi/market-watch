// ==========================================
// Render Charts
// ==========================================

function renderChartCard(category, subcategory, slotKey) {
  const categoryData = economicDataByChartSlot[slotKey] || [];
  const valueAxisLabel = valueAxisLabelByChartSlot[slotKey] || "Data Value";
  const isCrossRegion = currentRegion === "Cross-Region";
  const selectedIndicators = getSelectedIndicatorsForChart(category, subcategory);
  const defaultIndicator = getDefaultIndicatorForChart(category, subcategory);

  let finalSelectedIndicators = selectedIndicators;
  if (finalSelectedIndicators.length === 0 && defaultIndicator) {
    finalSelectedIndicators = [defaultIndicator];
  } else if (finalSelectedIndicators.length === 0) {
    const availableIndicators = indicatorsByChartSlotMap[slotKey] || [];
    if (availableIndicators.length > 0) {
      finalSelectedIndicators = [availableIndicators[0]];
    }
  }
  if (isCrossRegion && finalSelectedIndicators.length > 1) {
    // Cross-Region shows one series label across countries.
    finalSelectedIndicators = finalSelectedIndicators.slice(0, 1);
  }

  const chartCard = document.createElement("div");
  chartCard.className = "chart-card";

  const chartHeader = document.createElement("div");
  chartHeader.className = "chart-header";
  const chartTitle = document.createElement("h3");
  chartTitle.textContent = isCrossRegion
    ? buildCrossRegionChartTitle(subcategory, finalSelectedIndicators)
    : subcategory;
  chartHeader.appendChild(chartTitle);

  const chartWrapper = document.createElement("div");
  chartWrapper.className = "chart-wrapper";
  const canvas = document.createElement("canvas");
  canvas.id = `chart-${slotKey}`;
  chartWrapper.appendChild(canvas);

  const indicatorSelectionContainer = document.createElement("div");
  indicatorSelectionContainer.id = `${slotKey}-indicator-selection`;
  indicatorSelectionContainer.className = "indicator-selection-container";

  chartCard.appendChild(chartHeader);
  attachChartInfoButton(
    chartCard,
    buildSelectedSeriesDescriptions(finalSelectedIndicators),
    finalSelectedIndicators
  );
  chartCard.appendChild(chartWrapper);
  chartCard.appendChild(indicatorSelectionContainer);

  if (finalSelectedIndicators.length > 0) {
    chartWrapper.style.display = "flex";
    indicatorSelectionContainer.style.display = "block";
    // Pass the container directly — card may not be in the document yet.
    updateIndicatorSelection(category, subcategory, indicatorSelectionContainer);

    if (categoryData.length > 0) {
      const chartData = createEconomicChart(category, subcategory, categoryData);
      const ctx = canvas.getContext("2d");

      if (chartInstances[slotKey]) {
        chartInstances[slotKey].destroy();
      }

      chartInstances[slotKey] = new Chart(ctx, {
        type: "line",
        data: chartData,
        options: {
          interaction: { ...NEAREST_POINT_HOVER },
          plugins: {
            legend: {
              // Cross-Region uses the shared country legend under the top toolbar.
              display: !isCrossRegion,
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
                text: valueAxisLabel,
              },
            },
          },
        },
      });
    } else if (chartInstances[slotKey]) {
      chartInstances[slotKey].destroy();
      delete chartInstances[slotKey];
    }
  } else {
    chartWrapper.style.display = "none";
    indicatorSelectionContainer.style.display = "none";
    const noDataMessage = document.createElement("p");
    noDataMessage.className = "no-data-message";
    noDataMessage.textContent = "No data available for this subcategory";
    chartCard.appendChild(noDataMessage);
  }

  return chartCard;
}

const compositionStateByPanel = {};
