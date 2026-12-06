// ==========================================
// Chart Creation Functions
// ==========================================

/**
 * Create a line chart with optional comparison line
 */
// Multi-series line hover: only the nearest curve point, not every series at that date.
const NEAREST_POINT_HOVER = {
  mode: "nearest",
  intersect: false,
  axis: "xy",
};

function createLineChart(
  assetId,
  data,
  titleLabel,
  assetName,
  headerId,
  color = "rgb(75, 192, 192)",
  compareData = null,
  compareAssetName = null,
  compareColor = "rgb(255, 159, 64)"
) {
  const ctx = document.getElementById(assetId).getContext("2d");
  const header = document.getElementById(headerId);
  header.innerText = titleLabel;

  const hasComparison = compareData && compareData.length > 0 && compareAssetName;

  const datasets = [
    {
      label: assetName,
      data: data.map((d) => d.price),
      borderColor: color,
      backgroundColor: "rgba(75,192,192,0.1)",
      tension: 0.3,
      fill: true,
      pointRadius: 3,
      yAxisID: "y",
    },
  ];

  // Add comparison dataset if provided
  if (hasComparison) {
    datasets.push({
      label: compareAssetName,
      data: compareData.map((d) => d.price),
      borderColor: compareColor,
      backgroundColor: "rgba(255,159,64,0.1)",
      tension: 0.3,
      fill: false,
      pointRadius: 3,
      borderDash: [5, 5],
      yAxisID: "y1",
    });
  }

  const scales = {
    x: { title: { display: true, text: "Date" } },
    y: {
      type: "linear",
      display: true,
      position: "left",
      title: {
        display: true,
        text: `${assetName}`,
      },
    },
  };

  // Add right y-axis for comparison
  if (hasComparison) {
    scales.y1 = {
      type: "linear",
      display: true,
      position: "right",
      title: {
        display: true,
        text: `${compareAssetName}`,
      },
      grid: {
        drawOnChartArea: false,
      },
    };
  }

  return new Chart(ctx, {
    type: "line",
    data: {
      labels: data.map((d) => d.price_date),
      datasets: datasets,
    },
    options: {
      interaction: { ...NEAREST_POINT_HOVER },
      plugins: {
        legend: {
          display: true,
          position: "top",
        },
        tooltip: { ...NEAREST_POINT_HOVER },
      },
      responsive: true,
      maintainAspectRatio: false,
      scales: scales,
    },
  });
}

/**
 * Create yield curve chart with optional previous curve
 */
function createYieldCurveChart(
  assetId,
  data,
  previous_data = null,
  locationLabel,
  headerId = "yieldHeader",
  color = "#0ea5e9"
) {
  const ctx = document.getElementById(assetId).getContext("2d");
  const header = document.getElementById(headerId);
  header.innerText = locationLabel;

  const labelsX = data.map((pt) => `${pt.maturity}Y`);
  const datasets = [
    {
      label: "Current curve",
      data: data.map((pt) => pt.price),
      borderColor: color,
      fill: false,
      tension: 0.3,
      pointRadius: 3,
    },
  ];

  if (Array.isArray(previous_data) && previous_data.length > 0) {
    datasets.push({
      label: "Previous curve",
      data: previous_data.map((pt) => pt.price),
      borderColor: color,
      borderDash: [5, 5],
      fill: false,
      tension: 0.3,
      pointRadius: 3,
    });
  }

  return new Chart(ctx, {
    type: "line",
    data: { labels: labelsX, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { ...NEAREST_POINT_HOVER },
      plugins: {
        legend: { display: true },
        tooltip: { ...NEAREST_POINT_HOVER },
      },
      scales: {
        x: { title: { display: true, text: "Maturity (Years)" } },
        y: { title: { display: true, text: "Yield (%)" } },
      },
    },
  });
}

/**
 * Create yield spread chart
 */
function createYieldSpreadChart(
  assetId,
  data,
  mainRate,
  spreadRate,
  headerId,
  color = "rgb(153,102,255)",
  mainRateFullName = null
) {
  const ctx = document.getElementById(assetId).getContext("2d");
  const header = document.getElementById(headerId);
  // When no spread rate, use full name if available; otherwise use short name
  // When spread rate is selected, use short names for both
  const label = spreadRate
    ? `Yield Spread: ${mainRate} - ${spreadRate}`
    : `Yield: ${mainRateFullName || mainRate}`;
  header.innerText = label;

  return new Chart(ctx, {
    type: "line",
    data: {
      labels: data.map((d) => d.price_date),
      datasets: [
        {
          label: label,
          data: data.map((d) => d.price),
          borderColor: color,
          backgroundColor: "rgba(153,102,255,0.1)",
          tension: 0.3,
          fill: true,
          pointRadius: 3,
        },
      ],
    },
    options: {
      interaction: { ...NEAREST_POINT_HOVER },
      plugins: {
        legend: { display: false },
        tooltip: { ...NEAREST_POINT_HOVER },
      },
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: { title: { display: true, text: "Date" } },
        y: {
          title: {
            display: true,
            text: spreadRate ? "Spread (bps)" : "Yield (bps)",
          },
        },
      },
    },
  });
}

