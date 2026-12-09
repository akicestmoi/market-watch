// ==========================================
// Load Django context data
// ==========================================
const dropdownValues = window.dropdownValuesJSON;
const economicData = window.economicDataJSON;
const compositionPanels = Array.isArray(window.compositionPanelsJSON)
  ? window.compositionPanelsJSON
  : [];
const industryProfitabilityPanels = Array.isArray(
  window.industryProfitabilityPanelsJSON
)
  ? window.industryProfitabilityPanelsJSON
  : [];
const tradeRankingPanels = Array.isArray(window.tradeRankingPanelsJSON)
  ? window.tradeRankingPanelsJSON
  : [];
const categories = window.categoriesJSON;
const selectedValuesRaw = window.selectedValuesJSON || {};
const currentRegion = window.currentRegion;

// Store chart instances
const chartInstances = {};

const CHART_SERIES_MODES = new Set([
  "Raw",
  "MoM",
  "QoQ",
  "QoQy",
  "YoY",
  "vsGDP",
  "YTDvsGDP",
  "YTDRaw",
  "YTDYoY",
  "Rel QoQ",
  "Rel YoY",
  "Contr QoQ",
  "Contr YoY",
  "YTDRelQoQ",
  "YTDRelYoY",
  "YTDContrQoQ",
  "YTDContrYoY",
]);
const FLOW_YTD_CHART_MODES = ["YTDvsGDP", "YTDRaw", "YTDYoY"];
const FLOW_COMPONENT_YTD_REL_CONTR_CHART_MODES = [
  "YTDRelQoQ",
  "YTDRelYoY",
  "YTDContrQoQ",
  "YTDContrYoY",
];
const FLOW_COMPONENT_REL_CONTR_CHART_MODES = [
  "Rel QoQ",
  "Rel YoY",
  "Contr QoQ",
  "Contr YoY",
];
// DERIVED financing account still offers FLOW-style YTD modes on charts.
const EXTRA_YTD_CHART_INDICATOR_NAMES = new Set([
  "Government Financing Account",
]);
const FIXED_YTD_VS_GDP_CHART_INDICATOR_NAMES = new Set([
  "Annual Government Expenditures",
]);
const FIXED_YTD_REL_YOY_CHART_INDICATOR_NAMES = new Set([
  "General Public Services",
  "Defence",
  "Public Order and Safety",
  "Economic Affairs",
  "Environmental Protection",
  "Housing and Community Amenities",
  "Health",
  "Recreation, Culture and Religion",
  "Education",
  "Social Protection",
  // US BEA NIPA Table 3.16 function names (no Environmental Protection).
  "General Public Service",
  "National Defense",
  "Housing and Community Services",
  "Recreation and Culture",
  "Income Security",
]);

function getFixedChartModeForSeriesLabel(seriesLabel) {
  const name = String(seriesLabel || "").split("|").pop();
  if (
    name === "Output Gap" ||
    name === "Unemployment Rate" ||
    name === "INSEE Quarterly Unemployment Rate"
  ) {
    return "Raw";
  }
  if (FIXED_YTD_VS_GDP_CHART_INDICATOR_NAMES.has(name)) {
    return "YTDvsGDP";
  }
  if (FIXED_YTD_REL_YOY_CHART_INDICATOR_NAMES.has(name)) {
    return "YTDRelYoY";
  }
  return null;
}

const CHART_SERIES_MODE_LABELS = {
  Raw: "Raw",
  MoM: "MoM",
  QoQ: "QoQ",
  QoQy: "QoQy",
  YoY: "YoY",
  vsGDP: "vsGDP",
  YTDvsGDP: "YTDvsGDP",
  YTDRaw: "YTDRaw",
  YTDYoY: "YTDYoY",
  "Rel QoQ": "Rel QoQ",
  "Rel YoY": "Rel YoY",
  "Contr QoQ": "Contr QoQ",
  "Contr YoY": "Contr YoY",
  YTDRelQoQ: "YTDRelQoQ",
  YTDRelYoY: "YTDRelYoY",
  YTDContrQoQ: "YTDContrQoQ",
  YTDContrYoY: "YTDContrYoY",
};

const measureTypeBySeriesKey = {};
const expansionRelationBySeriesKey = {};
if (dropdownValues && dropdownValues.indicators_by_category_subcategory) {
  dropdownValues.indicators_by_category_subcategory.forEach((item) => {
    (item.indicators || []).forEach((ind) => {
      if (ind.series_label) {
        measureTypeBySeriesKey[ind.series_label] = ind.measure_type || "";
        expansionRelationBySeriesKey[ind.series_label] =
          ind.expansion_relation || "";
      }
    });
  });
}

function doesSeriesSupportFlowYtdModes(seriesKey) {
  const measureType = measureTypeBySeriesKey[seriesKey];
  return (
    measureType === "FLOW" ||
    measureType === "DERIVED" ||
    EXTRA_YTD_CHART_INDICATOR_NAMES.has(seriesKey)
  );
}

function doesSeriesSupportFlowComponentRelContrModes(seriesKey) {
  const measureType = measureTypeBySeriesKey[seriesKey];
  return (
    expansionRelationBySeriesKey[seriesKey] === "COMPONENT" &&
    (measureType === "FLOW" || measureType === "DERIVED")
  );
}

function listModeOptionsForSeries(seriesKey) {
  const modeOptions = ["Raw", "MoM", "QoQ", "QoQy", "YoY"];
  if (supportsVsGdpBySeriesKey[seriesKey]) {
    modeOptions.unshift("vsGDP");
  }
  if (doesSeriesSupportFlowYtdModes(seriesKey)) {
    modeOptions.push(...FLOW_YTD_CHART_MODES);
  }
  if (doesSeriesSupportFlowComponentRelContrModes(seriesKey)) {
    modeOptions.push(...FLOW_COMPONENT_REL_CONTR_CHART_MODES);
    modeOptions.push(...FLOW_COMPONENT_YTD_REL_CONTR_CHART_MODES);
  }
  return modeOptions;
}

function normalizeMode(mode) {
  const trimmed = (mode || "Raw").trim();
  return CHART_SERIES_MODES.has(trimmed) ? trimmed : "Raw";
}

// Series key (``GDP`` / ``DE|GDP``) → DB default_mode from dropdown payload.
const defaultModeBySeriesKey = {};
if (dropdownValues && dropdownValues.indicators_by_category_subcategory) {
  dropdownValues.indicators_by_category_subcategory.forEach((item) => {
    (item.indicators || []).forEach((indicator) => {
      if (indicator.series_label) {
        defaultModeBySeriesKey[indicator.series_label] = normalizeMode(
          indicator.default_mode
        );
      }
    });
  });
}

function getDefaultModeForSeriesKey(seriesKey) {
  return defaultModeBySeriesKey[seriesKey] || "Raw";
}

function parseIndicatorEntry(raw) {
  // Wire format: [Location|]seriesLabel[|MODE]. Location stays on ``seriesLabel``
  // for Cross-Region checkbox keys (``DE|GDP``); mode is peeled off separately.
  // Missing MODE uses the indicator's DB default_mode from the dropdown.
  const text = (raw || "").trim();
  if (!text) {
    return null;
  }
  const tokens = text.split("|").map((part) => part.trim()).filter(Boolean);
  let mode = null;
  if (tokens.length && CHART_SERIES_MODES.has(tokens[tokens.length - 1])) {
    mode = normalizeMode(tokens.pop());
  }
  if (!tokens.length) {
    return null;
  }
  const seriesKey = tokens.join("|");
  // Fixed Raw series — ignore any wired growth mode.
  if (
    seriesKey === "Output Gap" ||
    seriesKey.endsWith("|Output Gap") ||
    seriesKey === "Unemployment Rate" ||
    seriesKey.endsWith("|Unemployment Rate") ||
    seriesKey === "INSEE Quarterly Unemployment Rate" ||
    seriesKey.endsWith("|INSEE Quarterly Unemployment Rate")
  ) {
    mode = "Raw";
  } else if (!mode) {
    mode = getDefaultModeForSeriesKey(seriesKey);
  }
  return { seriesLabel: seriesKey, mode, encoded: `${seriesKey}|${mode}` };
}

function encodeIndicatorEntry(seriesLabel, mode) {
  // ``seriesLabel`` may already be a Cross-Region series key (``DE|Real GDP``).
  return `${seriesLabel}|${normalizeMode(mode)}`;
}

function getSeriesDomId(seriesKey) {
  return String(seriesKey || "").replace(/\|/g, "__");
}

// Parse selectedValues - query params come as strings, need to parse lists
const selectedValues = {};
for (const [key, value] of Object.entries(selectedValuesRaw)) {
  if (key === "region" || key === "period_window") {
    selectedValues[key] = value;
  } else if (key.endsWith("_indicator")) {
    // Parse list from string (could be JSON array string or comma-separated)
    let entries = [];
    if (typeof value === "string") {
      try {
        const parsed = JSON.parse(value);
        entries = Array.isArray(parsed) ? parsed : [parsed];
      } catch (e) {
        entries = value.includes(",")
          ? value.split(",").map((v) => v.trim())
          : value
            ? [value]
            : [];
      }
    } else if (Array.isArray(value)) {
      entries = value;
    } else if (value) {
      entries = [value];
    }
    selectedValues[key] = entries
      .map(parseIndicatorEntry)
      .filter(Boolean)
      .map((entry) => entry.encoded);
  } else {
    selectedValues[key] = value;
  }
}

// Helper to get region value (lowercase) from region label
function getRegionValue(regionLabel) {
  const regionMapping = {
    "United States": "us",
    France: "fr",
    Japan: "jp",
    "Cross-Region": "cross",
  };
  return regionMapping[regionLabel] || regionLabel.toLowerCase();
}

function getLabelString(label) {
  if (typeof label === "string") {
    return label;
  }
  if (label && label.label) {
    return String(label.label);
  }
  return String(label);
}

function getSafeName(label) {
  return getLabelString(label).toLowerCase().replace(/\s+/g, "_");
}

function getChartSlotKey(category, subcategory) {
  return `${getSafeName(category)}__${getSafeName(subcategory)}`;
}

// Convert economicData list to objects keyed by category__subcategory
const economicDataByChartSlot = {};
const valueAxisLabelByChartSlot = {};
if (Array.isArray(economicData)) {
  economicData.forEach((item) => {
    const slotKey = getChartSlotKey(item.category, item.subcategory);
    economicDataByChartSlot[slotKey] = item.category_data || [];
    valueAxisLabelByChartSlot[slotKey] = item.value_axis_label || "Data Value";
  });
}

// Convert indicators_by_category_subcategory for dropdowns / section layout
const indicatorsByChartSlotMap = {};
const displayNameBySeriesLabel = {};
const descriptionBySeriesKey = {};
const comparabilityWarningBySeriesKey = {};
const supportsVsGdpBySeriesKey = {};
const chartSlotsByCategory = {};
if (dropdownValues && dropdownValues.indicators_by_category_subcategory) {
  dropdownValues.indicators_by_category_subcategory.forEach((item) => {
    const categoryStr = getLabelString(item.category);
    const subcategoryStr = getLabelString(item.subcategory);
    const slotKey = getChartSlotKey(categoryStr, subcategoryStr);
    const indicators = item.indicators || [];
    indicatorsByChartSlotMap[slotKey] = indicators.map((ind) => ind.series_label);
    indicators.forEach((ind) => {
      if (ind.series_label && ind.name) {
        displayNameBySeriesLabel[ind.series_label] = ind.name;
      }
      if (ind.series_label) {
        descriptionBySeriesKey[ind.series_label] = ind.description || "";
        comparabilityWarningBySeriesKey[ind.series_label] =
          ind.comparability_warning || "";
        supportsVsGdpBySeriesKey[ind.series_label] = Boolean(ind.supports_vs_gdp);
        measureTypeBySeriesKey[ind.series_label] = ind.measure_type || "";
      }
    });
    if (!chartSlotsByCategory[categoryStr]) {
      chartSlotsByCategory[categoryStr] = [];
    }
    chartSlotsByCategory[categoryStr].push({
      category: categoryStr,
      subcategory: subcategoryStr,
      slotKey,
      hasIndicators: indicators.length > 0,
    });
  });
}

const availableCrossRegionCountries = Array.isArray(
  window.crossRegionCountriesJSON
)
  ? window.crossRegionCountriesJSON
  : [];
const selectedCountriesRaw = Array.isArray(window.selectedCountriesJSON)
  ? window.selectedCountriesJSON
  : [];
let pendingCountries = [...selectedCountriesRaw];

const ECONOMIC_CHARTS_SCROLL_KEY = "economicChartsScrollY";

function navigatePreservingScroll(params) {
  /** Keep the current scroll offset across chart filter reloads. */
  sessionStorage.setItem(ECONOMIC_CHARTS_SCROLL_KEY, String(window.scrollY));
  if (typeof window.setLocationSearch === "function") {
    window.setLocationSearch(params.toString());
  } else {
    window.location.search = params.toString();
  }
}

function restorePreservedScroll() {
  const rawScrollY = sessionStorage.getItem(ECONOMIC_CHARTS_SCROLL_KEY);
  if (rawScrollY == null) {
    return;
  }
  sessionStorage.removeItem(ECONOMIC_CHARTS_SCROLL_KEY);
  const scrollY = Number(rawScrollY);
  if (!Number.isFinite(scrollY)) {
    return;
  }
  window.scrollTo(0, scrollY);
}

