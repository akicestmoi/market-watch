/**
 * Render one region's sector analysis: pies, top equities, and best/worst sectors.
 */

const SECTOR_ANALYSIS_DATA = JSON.parse(
  document.getElementById("sector-analysis-data").textContent,
);

// Best/worst history lines — high-contrast for the top-3 series.
const PERFORMERS_HISTORY_PALETTE = [
  "rgb(220, 38, 38)",
  "rgb(37, 99, 235)",
  "rgb(22, 163, 74)",
  "rgb(234, 88, 12)",
  "rgb(147, 51, 234)",
  "rgb(8, 145, 178)",
];

// Historical sector performance — golden-angle hues + alternating lightness
// so neighboring series stay far apart on the wheel.
const HISTORICAL_LINE_PALETTE = (() => {
  const colors = [];
  const seriesCount = 24;
  for (let index = 0; index < seriesCount; index += 1) {
    const hue = (index * 137.508) % 360;
    const saturation = index % 2 === 0 ? 90 : 72;
    const lightness = [38, 52, 32][index % 3];
    colors.push(`hsl(${hue.toFixed(1)} ${saturation}% ${lightness}%)`);
  }
  return colors;
})();

// Multi-series line hover near a curve (tooltip without needing the exact point).
const NEAREST_POINT_HOVER = {
  mode: "nearest",
  intersect: false,
  axis: "xy",
};

// Tooltip only when the cursor is on a drawn point (Historical Performance).
const POINT_INTERSECT_HOVER = {
  mode: "nearest",
  intersect: true,
  axis: "xy",
};

const SECTOR_PERFORMERS_COUNT = 3;
const PERFORMERS_PERIOD_WEEK = "week";
const PERFORMERS_PERIOD_MONTH = "month";
const PERFORMERS_PERIOD_YTD = "ytd";
const PERFORMERS_PERIOD_CUSTOM = "custom";
const PERFORMERS_PERIOD_OPTIONS = [
  { value: PERFORMERS_PERIOD_WEEK, label: "Week" },
  { value: PERFORMERS_PERIOD_MONTH, label: "Month" },
  { value: PERFORMERS_PERIOD_YTD, label: "YTD" },
  { value: PERFORMERS_PERIOD_CUSTOM, label: "Custom" },
];

const chartInstances = [];
let performersHistoryChart = null;
let performersBarChart = null;
let lineChart = null;
let strategyLineChart = null;
let sectorPieChart = null;
let subsectorPieChart = null;
let strategyPieChart = null;
let topMoversChart = null;
let subsectorPieTitle = null;
let topMoversTitle = null;
let selectedSectorName = null;
let selectedSubsectorName = null;
let selectedStrategyName = null;
let lineHistoryPoints = [];
let strategyLineHistoryPoints = [];
let pageAsOfDate = null;
let sectorDayByName = {};
let fullSectorDay = [];
let pageSubsectorDay = [];
let performersBarCanvas = null;
let performersHistoryCanvas = null;
let bestSectorNames = [];
let worstSectorNames = [];
let selectedLineSectorNames = [];
let pendingLineSectorNames = [];
let selectedLineStrategyNames = [];
let pendingLineStrategyNames = [];
let lineMultiselectRoot = null;
let strategyLineMultiselectRoot = null;
let performersHistoryMode = "best";
let performersBarPeriod = PERFORMERS_PERIOD_YTD;
let performersBarCustomStart = null;
let performersHistoryPeriod = PERFORMERS_PERIOD_YTD;
let performersHistoryCustomStart = null;
let historicalLinePeriod = PERFORMERS_PERIOD_YTD;
let historicalLineCustomStart = null;
let historicalLineCanvas = null;
let strategyHistoricalLinePeriod = PERFORMERS_PERIOD_YTD;
let strategyHistoricalLineCustomStart = null;
let strategyHistoricalLineCanvas = null;

// Skip label and value when the slice is too small to read.
const PIE_LABEL_MIN_ANGLE = 0.32;
const PIE_LABEL_LINE_LENGTH = 8;
const PIE_LABEL_TEXT_GAP = 4;
const PIE_LABEL_LINE_TO_TEXT_GAP = 6;
const PIE_CALLOUT_MIN_GAP = 16;
const PIE_CALLOUT_EDGE_PAD = 6;
const PIE_CALLOUT_RADIUS_STEP = 10;
const PIE_CALLOUT_MAX_EXTRA_RADIUS = 56;
const PIE_OUTSIDE_LABEL_COLOR = "#0f172a";
const PIE_INNER_VALUE_COLOR = "#f1f5f9";
const BAR_INNER_LABEL_COLOR = "#f1f5f9";

