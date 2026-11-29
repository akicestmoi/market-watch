const MODE_RAW = "Raw";
const MODE_MONTH = "MoM";
const MODE_QUARTER = "QoQ";
const MODE_ANNUALIZED_QUARTER = "QoQy";
const MODE_ANNUAL = "YoY";
const MODE_VS_GDP = "vsGDP";
const MODE_YTD_VS_GDP = "YTDvsGDP";
const MODE_YTD_RAW = "YTDRaw";
const MODE_YTD_YOY = "YTDYoY";
const MODE_REL_QOQ = "Rel QoQ";
const MODE_REL_YOY = "Rel YoY";
const MODE_CONTR_QOQ = "Contr QoQ";
const MODE_CONTR_YOY = "Contr YoY";
const MODE_YTD_REL_QOQ = "YTDRelQoQ";
const MODE_YTD_REL_YOY = "YTDRelYoY";
const MODE_YTD_CONTR_QOQ = "YTDContrQoQ";
const MODE_YTD_CONTR_YOY = "YTDContrYoY";

function mapFlowYtdModeToSamePeriodMode(mode) {
  /** Map explicit FLOW YTD modes onto the shared YTD same-period calculator. */
  if (mode === MODE_YTD_VS_GDP) {
    return MODE_VS_GDP;
  }
  if (mode === MODE_YTD_RAW) {
    return MODE_RAW;
  }
  if (mode === MODE_YTD_YOY) {
    return MODE_ANNUAL;
  }
  return mode;
}

function isFlowYtdMode(mode) {
  return (
    mode === MODE_YTD_VS_GDP ||
    mode === MODE_YTD_RAW ||
    mode === MODE_YTD_YOY
  );
}

function isYtdRelMode(mode) {
  return mode === MODE_YTD_REL_QOQ || mode === MODE_YTD_REL_YOY;
}

function isYtdContrMode(mode) {
  return mode === MODE_YTD_CONTR_QOQ || mode === MODE_YTD_CONTR_YOY;
}

const ABS_UNIT_INDEX = "INDEX";
const ABS_UNIT_PERCENT = "PERCENT";
const ABS_UNIT_PP = "PP";
const ABS_UNIT_SCALES = ["K", "M", "B", "T"];

/** Calendar months to subtract for MoM / QoQ / QoQy / YoY lookback. */
function lookbackMonthsForMode(frequency, mode) {
  if (
    mode === MODE_RAW ||
    mode === MODE_VS_GDP ||
    mode === MODE_YTD_RAW ||
    mode === MODE_YTD_VS_GDP
  ) {
    return 0;
  }
  if (mode === MODE_YTD_YOY) {
    return 12;
  }
  if (mode === MODE_MONTH) {
    return 1;
  }
  const freq = (frequency || "").toUpperCase();
  if (mode === MODE_QUARTER || mode === MODE_ANNUALIZED_QUARTER) {
    if (freq === "MONTHLY" || freq === "QUARTERLY") return 3;
    return 12; // ANNUAL: treat QoQ / QoQy like YoY
  }
  // YoY: same calendar month / quarter / year one year earlier.
  return 12;
}

/** Shift an ISO period date back by whole calendar months (UTC date parts). */
function shiftPeriodDateMonths(periodDateIso, months) {
  const [yearText, monthText, dayText] = String(periodDateIso).split("-");
  const year = Number(yearText);
  const month = Number(monthText);
  const day = Number(dayText);
  if (!year || !month || !day) {
    return null;
  }
  const shifted = new Date(Date.UTC(year, month - 1 - months, day));
  const shiftedYear = shifted.getUTCFullYear();
  const shiftedMonth = String(shifted.getUTCMonth() + 1).padStart(2, "0");
  const shiftedDay = String(shifted.getUTCDate()).padStart(2, "0");
  return `${shiftedYear}-${shiftedMonth}-${shiftedDay}`;
}

function isRelMode(mode) {
  return (
    mode === MODE_REL_QOQ ||
    mode === MODE_REL_YOY ||
    isYtdRelMode(mode)
  );
}

function isContrMode(mode) {
  return (
    mode === MODE_CONTR_QOQ ||
    mode === MODE_CONTR_YOY ||
    isYtdContrMode(mode)
  );
}

function isComponentShareOrContributionMode(mode) {
  return isRelMode(mode) || isContrMode(mode);
}

/** Calendar months for Rel / Contr Previous (QoQ vs YoY). */
function componentComparisonLookbackMonths(frequency, mode) {
  if (
    mode === MODE_REL_YOY ||
    mode === MODE_CONTR_YOY ||
    mode === MODE_YTD_REL_YOY ||
    mode === MODE_YTD_CONTR_YOY
  ) {
    return lookbackMonthsForMode(frequency, MODE_ANNUAL);
  }
  return lookbackMonthsForMode(frequency, MODE_QUARTER);
}

function pctChange(curr, prev) {
  if (curr == null || prev == null || prev === 0) {
    return null;
  }
  return ((curr - prev) / prev) * 100;
}

/** Annualized QoQ: ((curr / prev) ** 4 - 1) * 100. */
function annualizedQoqPercent(curr, prev) {
  if (curr == null || prev == null || prev === 0) {
    return null;
  }
  const ratio = curr / prev;
  if (ratio <= 0) {
    return null;
  }
  return (ratio ** 4 - 1) * 100;
}

/** Space as thousands separator, e.g. 1234.56 → "1 234.56". */
function formatSpaced(value, digits) {
  const n = Number(value);
  if (Number.isNaN(n)) {
    return "—";
  }
  const sign = n < 0 ? "-" : "";
  const [intPart, decPart] = Math.abs(n).toFixed(digits).split(".");
  const spacedInt = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, " ");
  return decPart != null ? `${sign}${spacedInt}.${decPart}` : `${sign}${spacedInt}`;
}

/**
 * Scale amount so abs(value) <= 999, bumping K→M→B→T.
 */
function scaleAmountForDisplay(value, baseUnit, baseCurrency) {
  let magnitude = baseUnit;
  let scaled = Number(value);
  if (!ABS_UNIT_SCALES.includes(magnitude) || magnitude === "T") {
    return { value: scaled, magnitude, currency: baseCurrency || "" };
  }
  while (Math.abs(scaled) > 999) {
    const nextIndex = ABS_UNIT_SCALES.indexOf(magnitude) + 1;
    if (nextIndex <= 0 || nextIndex >= ABS_UNIT_SCALES.length) {
      break;
    }
    scaled /= 1000;
    magnitude = ABS_UNIT_SCALES[nextIndex];
  }
  return { value: scaled, magnitude, currency: baseCurrency || "" };
}

/** Convert an amount from 'fromUnit' into 'toMagnitude' (same scale ladder). */
function scaleValueToMagnitude(value, fromUnit, toMagnitude) {
  const fromIndex = ABS_UNIT_SCALES.indexOf(fromUnit);
  const toIndex = ABS_UNIT_SCALES.indexOf(toMagnitude);
  if (fromIndex < 0 || toIndex < 0) {
    return Number(value);
  }
  return Number(value) / 1000 ** (toIndex - fromIndex);
}

/**
 * One magnitude for Current / Previous / Change, driven by Current when present.
 */
function getSharedAmountMagnitude(values, baseUnit) {
  if (!ABS_UNIT_SCALES.includes(baseUnit) || baseUnit === "T") {
    return baseUnit;
  }
  const referenceValue =
    values.current != null
      ? values.current
      : values.previous != null
        ? values.previous
        : values.change;
  if (referenceValue == null) {
    return baseUnit;
  }
  return scaleAmountForDisplay(referenceValue, baseUnit, "").magnitude;
}

const CURRENCY_SYMBOL_BY_CODE = {
  USD: "$",
  EUR: "€",
  JPY: "¥",
};

function formatAmountUnitLabel(magnitude, currency) {
  const label = String(magnitude || "").toLowerCase();
  if (!currency) {
    return label;
  }
  const currencySymbol = CURRENCY_SYMBOL_BY_CODE[currency] || currency;
  return `${label}${currencySymbol}`;
}

function formatRawValue(value, record, sharedMagnitude) {
  /** Format a Raw (level) cell: amounts, %, or pp. */
  const unit = (record && record.base_unit) || "";
  const currency = (record && record.base_currency) || "";
  if (unit === ABS_UNIT_PP) {
    return `${formatSpaced(value, 2)} pp`;
  }
  if (unit === ABS_UNIT_PERCENT) {
    return `${formatSpaced(value, 2)} %`;
  }
  if (ABS_UNIT_SCALES.includes(unit) && unit !== "T") {
    const magnitude =
      sharedMagnitude || scaleAmountForDisplay(value, unit, currency).magnitude;
    const scaled = scaleValueToMagnitude(value, unit, magnitude);
    const unitLabel = formatAmountUnitLabel(magnitude, currency);
    return `${formatSpaced(scaled, 2)} ${unitLabel}`;
  }
  return formatSpaced(value, 2);
}

/**
 * Line title: Rel / Contr tags and index base year only. Percent and amount
 * units go on value cells, not in the name.
 */
function buildDisplayName(baseName, mode, locationRecords, comparisonParentName) {
  if (isRelMode(mode)) {
    const parentLabel = comparisonParentName || "parent";
    return `${baseName} (% of ${parentLabel})`;
  }
  if (
    isContrMode(mode) ||
    mode === MODE_MONTH ||
    mode === MODE_QUARTER ||
    mode === MODE_ANNUALIZED_QUARTER ||
    mode === MODE_ANNUAL ||
    mode === MODE_VS_GDP
  ) {
    return baseName;
  }
  const records = (locationRecords || []).filter(Boolean);
  if (records.length === 0) {
    return baseName;
  }

  const units = [...new Set(records.map((record) => record.base_unit || ""))];
  if (units.includes(ABS_UNIT_INDEX)) {
    const yearParts = records
      .filter((record) => record.base_year != null)
      .map((record) => ({ year: record.base_year, location: record.location }));
    if (yearParts.length === 0) {
      return baseName;
    }
    const uniqueYears = [...new Set(yearParts.map((part) => part.year))];
    if (uniqueYears.length === 1) {
      return `${baseName} (base year: ${uniqueYears[0]})`;
    }
    const joined = yearParts
      .map((part) => `${part.year} ${part.location}`)
      .join(" / ");
    return `${baseName} (base year: ${joined})`;
  }

  return baseName;
}

function valuesForLevelSeries(timeSeries, previousLag) {
  /**
   * Current / Previous from a chronological level series. 'previousLag' is how
   * many steps behind Current the Previous observation sits (1 = adjacent).
   */
  if (!timeSeries || timeSeries.length === 0) {
    return { current: null, previous: null, change: null, period: null };
  }
  const curr = timeSeries[timeSeries.length - 1];
  const previousIndex = timeSeries.length - 1 - previousLag;
  const prev = previousIndex >= 0 ? timeSeries[previousIndex] : null;
  const currVal = curr ? curr.value : null;
  const prevVal = prev ? prev.value : null;
  return {
    current: currVal,
    previous: prevVal,
    change: currVal != null && prevVal != null ? currVal - prevVal : null,
    period: curr ? curr.period : null,
  };
}

function valuesForLevelSeriesCalendar(timeSeries, lookbackMonths) {
  /**
   * Current / Previous from a chronological level series using calendar
   * lookback from Current's 'period_date' (not observation count).
   */
  if (!timeSeries || timeSeries.length === 0) {
    return { current: null, previous: null, change: null, period: null };
  }
  const curr = timeSeries[timeSeries.length - 1];
  const lookbackPeriodDate = shiftPeriodDateMonths(
    curr.period_date,
    lookbackMonths
  );
  const valueByPeriodDate = new Map(
    timeSeries.map((point) => [point.period_date, point])
  );
  const prev = lookbackPeriodDate
    ? valueByPeriodDate.get(lookbackPeriodDate)
    : null;
  const currVal = curr ? curr.value : null;
  const prevVal = prev ? prev.value : null;
  return {
    current: currVal,
    previous: prevVal,
    change: currVal != null && prevVal != null ? currVal - prevVal : null,
    period: curr ? curr.period : null,
  };
}

function valuesForMode(timeSeries, frequency, mode) {
  if (!timeSeries || timeSeries.length === 0) {
    return { current: null, previous: null, change: null, period: null };
  }
  if (mode === MODE_RAW || mode === MODE_VS_GDP) {
    return valuesForLevelSeries(timeSeries, 1);
  }

  const lookbackMonths = lookbackMonthsForMode(frequency, mode);
  const valueByPeriodDate = new Map(
    timeSeries.map((point) => [point.period_date, point])
  );
  const transformed = [];
  for (const curr of timeSeries) {
    const lookbackPeriodDate = shiftPeriodDateMonths(
      curr.period_date,
      lookbackMonths
    );
    if (!lookbackPeriodDate) {
      continue;
    }
    const prev = valueByPeriodDate.get(lookbackPeriodDate);
    if (!prev) {
      continue;
    }
    const chg =
      mode === MODE_ANNUALIZED_QUARTER
        ? annualizedQoqPercent(curr.value, prev.value)
        : pctChange(curr.value, prev.value);
    if (chg == null) {
      continue;
    }
    transformed.push({
      period: curr.period,
      period_date: curr.period_date,
      value: chg,
    });
  }
  if (transformed.length === 0) {
    return {
      current: null,
      previous: null,
      change: null,
      period: null,
    };
  }
  // Growth series is chronological; Current is the latest print, Previous the
  // prior growth observation (adjacent in the transformed series).
  return valuesForLevelSeries(transformed, 1);
}

function findRecord(indicatorName, category, location) {
  const section = economicRecapSections.find(
    (categoryGroup) => categoryGroup.category === category
  );
  if (!section) {
    return undefined;
  }
  for (const subcategoryGroup of section.subcategories || []) {
    const match = (subcategoryGroup.entries || []).find(
      (item) => item.name === indicatorName && item.location === location
    );
    if (match) {
      return match;
    }
  }
  return undefined;
}

function setCellText(cell, text, empty) {
  if (!cell) return;
  const span = cell.querySelector("span") || cell;
  span.classList.toggle("empty-data", empty);
  span.textContent = empty ? "—" : text;
}

function setChangeCell(cell, text, value, empty) {
  if (!cell) return;
  cell.classList.remove("table-change-positive", "table-change-negative");
  if (!empty && value != null && !Number.isNaN(value)) {
    if (value > 0) cell.classList.add("table-change-positive");
    if (value < 0) cell.classList.add("table-change-negative");
  }
  setCellText(cell, text, empty);
}

function formatCellValue(value, mode, record, sharedMagnitude) {
  if (value == null) {
    return "—";
  }
  if (mode === MODE_RAW) {
    return formatRawValue(value, record, sharedMagnitude);
  }
  // Growth modes and vsGDP both render as percent (pp change uses the same suffix).
  return `${formatSpaced(value, 2)} %`;
}

function getComparisonParentName(childRow) {
  /**
   * Parent used for Rel / Contr. Net Exports is special: nested Exports /
   * Imports always compare against Real GDP (the top parent).
   */
  const parentSeriesLabel = childRow.dataset.parentSeriesLabel || "";
  if (parentSeriesLabel === "Net Exports") {
    return "Real GDP";
  }
  return parentSeriesLabel;
}

const FIXED_YTD_VS_GDP_INDICATOR_NAMES = new Set([
  "Annual Government Expenditures",
]);

const FIXED_YTD_REL_YOY_INDICATOR_NAMES = new Set([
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

function getFixedDisplayModeForIndicatorName(indicatorName) {
  /**
   * Return a locked mode when the line has no mode dropdown, else null.
   */
  const name = String(indicatorName || "");
  if (
    name === "Output Gap" ||
    name === "Estimated Annual GDP Growth" ||
    name === "Unemployment Rate" ||
    name === "INSEE Quarterly Unemployment Rate"
  ) {
    return MODE_RAW;
  }
  if (FIXED_YTD_VS_GDP_INDICATOR_NAMES.has(name)) {
    return MODE_YTD_VS_GDP;
  }
  if (FIXED_YTD_REL_YOY_INDICATOR_NAMES.has(name)) {
    return MODE_YTD_REL_YOY;
  }
  return null;
}

