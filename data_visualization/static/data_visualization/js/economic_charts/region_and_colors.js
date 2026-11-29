// ==========================================
// Region Button Handling
// ==========================================

const REGION_CODE_TO_LABEL = {
  US: "United States",
  FR: "France",
  JP: "Japan",
  CROSS: "Cross-Region",
};

/**
 * Fixed series palette (50). Adjacent entries jump across the wheel so ranked
 * side-by-side series never sit on near shades of the same hue.
 */
const CHART_SERIES_COLORS = [
  "rgb(153, 102, 255)", // purple
  "rgb(255, 159, 64)", // orange
  "rgb(34, 197, 94)", // green
  "rgb(54, 162, 235)", // blue
  "rgb(255, 99, 132)", // pink
  "rgb(75, 192, 192)", // teal
  "rgb(120, 53, 15)", // brown
  "rgb(255, 206, 86)", // yellow
  "rgb(220, 38, 38)", // red
  "rgb(14, 165, 233)", // sky
  "rgb(132, 204, 22)", // lime
  "rgb(168, 85, 247)", // violet
  "rgb(245, 158, 11)", // amber
  "rgb(6, 182, 212)", // cyan
  "rgb(244, 63, 94)", // rose
  "rgb(22, 163, 74)", // forest
  "rgb(37, 99, 235)", // royal blue
  "rgb(234, 179, 8)", // gold
  "rgb(219, 39, 119)", // magenta
  "rgb(13, 148, 136)", // deep teal
  "rgb(249, 115, 22)", // vivid orange
  "rgb(99, 102, 241)", // indigo
  "rgb(101, 163, 13)", // olive lime
  "rgb(190, 24, 93)", // deep rose
  "rgb(8, 145, 178)", // ocean
  "rgb(202, 138, 4)", // mustard
  "rgb(124, 58, 237)", // deep violet
  "rgb(21, 128, 61)", // deep green
  "rgb(239, 68, 68)", // bright red
  "rgb(2, 132, 199)", // steel blue
  "rgb(163, 230, 53)", // chartreuse
  "rgb(192, 38, 211)", // fuchsia
  "rgb(180, 83, 9)", // rust
  "rgb(45, 212, 191)", // mint
  "rgb(225, 29, 72)", // crimson
  "rgb(59, 130, 246)", // bright blue
  "rgb(74, 222, 128)", // light green
  "rgb(147, 51, 234)", // bright purple
  "rgb(251, 146, 60)", // light orange
  "rgb(20, 184, 166)", // aqua
  "rgb(244, 114, 182)", // light pink
  "rgb(161, 98, 7)", // dark gold
  "rgb(67, 56, 202)", // deep indigo
  "rgb(190, 242, 100)", // pale lime
  "rgb(157, 23, 77)", // wine
  "rgb(7, 89, 133)", // navy teal
  "rgb(253, 224, 71)", // pale yellow
  "rgb(126, 34, 206)", // grape
  "rgb(4, 120, 87)", // emerald
  "rgb(248, 113, 113)", // salmon
];

function getChartSeriesColor(index) {
  const colorCount = CHART_SERIES_COLORS.length;
  const safeIndex = ((index % colorCount) + colorCount) % colorCount;
  return CHART_SERIES_COLORS[safeIndex];
}

/** Stable Cross-Region country colours (independent of subcategory). */
const CROSS_REGION_COUNTRY_COLORS = {
  "United States": "rgb(124, 58, 237)", // purple
  France: "rgb(37, 99, 235)", // medium-dark blue
  Japan: "rgb(220, 38, 38)", // red
  Germany: "rgb(15, 23, 42)", // black
  Spain: "rgb(234, 179, 8)", // yellow
  Italy: "rgb(21, 128, 61)", // medium-dark green
  Europe: "rgb(120, 53, 15)", // brown (unspecified)
};

/** Fixed main color per subcategory (shared across regions). */
function getSubcategoryOrderIndex(category, subcategory) {
  const slots = chartSlotsByCategory[getLabelString(category)] || [];
  const subcategoryLabel = getLabelString(subcategory);
  return slots.findIndex((slot) => slot.subcategory === subcategoryLabel);
}

function getSubcategoryMainColor(category, subcategory) {
  const orderIndex = getSubcategoryOrderIndex(category, subcategory);
  const colorIndex = orderIndex >= 0 ? orderIndex : 0;
  return getChartSeriesColor(colorIndex);
}

function getSeriesColor(category, subcategory, seriesIndex, seriesLabel) {
  if (currentRegion === "Cross-Region") {
    const countryColor = CROSS_REGION_COUNTRY_COLORS[seriesLabel];
    if (countryColor) {
      return countryColor;
    }
    return getChartSeriesColor(seriesIndex);
  }
  const mainColor = getSubcategoryMainColor(category, subcategory);
  if (seriesIndex === 0) {
    return mainColor;
  }
  const extras = CHART_SERIES_COLORS.filter((color) => color !== mainColor);
  return extras[(seriesIndex - 1) % extras.length];
}

function buildColorByRankedLabel(rankedLabels) {
  const colorByLabel = {};
  rankedLabels.forEach((label, index) => {
    colorByLabel[label] = getChartSeriesColor(index);
  });
  return colorByLabel;
}

function initializeRegionButtons() {
  const regionButtons = document.querySelectorAll(".region-btn");

  regionButtons.forEach((btn) => {
    const regionCode = btn.dataset.region;
    const regionLabel = REGION_CODE_TO_LABEL[regionCode];
    if (!regionLabel) {
      return;
    }

    if (regionLabel === currentRegion) {
      btn.classList.add("active");
    }

    btn.addEventListener("click", () => {
      const params = new URLSearchParams(window.location.search);
      const regionParam =
        regionCode === "CROSS" ? "Cross-Region" : regionCode;
      params.set("region", regionParam);
      navigatePreservingScroll(params);
    });
  });
}

