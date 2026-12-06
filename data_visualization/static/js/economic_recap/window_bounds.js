const economicRecapSectionsSource = window.economicRecapDataJSON || [];
const economicRecapLocations = window.economicRecapLocationsJSON || [];
const economicRecapNominalGdpSource = window.economicRecapNominalGdpJSON || [];
const economicRecapAsOfInitial = window.economicRecapAsOfJSON || {};
const ECONOMIC_RECAP_QUARTER_END_MONTH_BY_QUARTER =
  economicRecapAsOfInitial.quarter_end_month_by_quarter || {
    1: 3,
    2: 6,
    3: 9,
    4: 12,
  };

/**
 * Full series stay active; As-of / Comparison window math filters per row.
 * Immutable '*Source' snapshots reset mutable section state without re-fetching.
 */
let economicRecapSections = economicRecapSectionsSource;
let economicRecapNominalGdp = economicRecapNominalGdpSource;

const COMPARISON_LATEST = "Latest";
const COMPARISON_YEAR = "Year";
const COMPARISON_QUARTER = "Quarter";

/**
 * As-of toolbar state. 'month' is only set for an explicit month As-of
 * (year-only / quarter leave month empty so the Month dropdown stays at —).
 */
let economicRecapAsOfState = {
  year: economicRecapAsOfInitial.year ?? null,
  quarter: economicRecapAsOfInitial.quarter ?? null,
  month: economicRecapAsOfInitial.month ?? null,
  monthDisplay: economicRecapAsOfInitial.month_display ?? null,
  endDate: economicRecapAsOfInitial.end_date ?? null,
};

let economicRecapComparisonState =
  economicRecapAsOfInitial.comparison || COMPARISON_LATEST;

function getMonthEndIsoDate(year, month) {
  /** Last calendar day of 'year'-'month' as YYYY-MM-DD (UTC date parts). */
  const endDay = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const monthText = String(month).padStart(2, "0");
  const dayText = String(endDay).padStart(2, "0");
  return `${year}-${monthText}-${dayText}`;
}

function getMonthStartIsoDate(year, month) {
  /** First calendar day of 'year'-'month' as YYYY-MM-DD. */
  const monthText = String(month).padStart(2, "0");
  return `${year}-${monthText}-01`;
}

function getAsOfEndDate(year, quarter, month) {
  if (year == null) {
    return null;
  }
  if (month != null) {
    return getMonthEndIsoDate(year, month);
  }
  if (quarter != null) {
    return getMonthEndIsoDate(
      year,
      ECONOMIC_RECAP_QUARTER_END_MONTH_BY_QUARTER[quarter]
    );
  }
  return getMonthEndIsoDate(year, 12);
}

function formatAsOfMonthDisplay(_year, _quarter, month) {
  /** Month dropdown only mirrors an explicit month As-of. */
  return month != null ? month : null;
}

function getDefaultComparisonForAsOf(year, quarter, month) {
  if (year == null) {
    return COMPARISON_LATEST;
  }
  if (month != null) {
    return COMPARISON_LATEST;
  }
  if (quarter != null) {
    return COMPARISON_QUARTER;
  }
  return COMPARISON_YEAR;
}

function normalizeComparisonForAsOf(comparison, year, quarter, month) {
  const allowed = new Set([
    COMPARISON_LATEST,
    COMPARISON_YEAR,
    COMPARISON_QUARTER,
  ]);
  let nextComparison = allowed.has(comparison)
    ? comparison
    : getDefaultComparisonForAsOf(year, quarter, month);
  // Year-only As-of cannot use Comparison=Quarter (non-calendar year shift).
  if (
    nextComparison === COMPARISON_QUARTER &&
    year != null &&
    quarter == null &&
    month == null
  ) {
    return COMPARISON_YEAR;
  }
  return nextComparison;
}

function doesModeOwnLookback() {
  return (
    economicRecapAsOfState.year == null &&
    economicRecapComparisonState === COMPARISON_LATEST
  );
}

function applyEconomicRecapAsOfFilter() {
  /** Keep full series; window helpers filter per indicator. */
  economicRecapSections = economicRecapSectionsSource;
  economicRecapNominalGdp = economicRecapNominalGdpSource;
}

function getAsOfWindowBounds(year, quarter, month, frequency) {
  /**
   * Inclusive [start, end] ISO dates for the Current window. Annual frequency
   * ignores quarter/month (full calendar year of the selected year).
   */
  if (year == null) {
    return null;
  }
  const frequencyUpper = String(frequency || "").toUpperCase();
  if (frequencyUpper === "ANNUAL") {
    return {
      startDate: getMonthStartIsoDate(year, 1),
      endDate: getMonthEndIsoDate(year, 12),
      kind: "year",
      year,
      quarter: null,
      month: null,
    };
  }
  if (month != null) {
    return {
      startDate: getMonthStartIsoDate(year, month),
      endDate: getMonthEndIsoDate(year, month),
      kind: "month",
      year,
      quarter: null,
      month,
    };
  }
  if (quarter != null) {
    const endMonth = ECONOMIC_RECAP_QUARTER_END_MONTH_BY_QUARTER[quarter];
    const startMonth = endMonth - 2;
    return {
      startDate: getMonthStartIsoDate(year, startMonth),
      endDate: getMonthEndIsoDate(year, endMonth),
      kind: "quarter",
      year,
      quarter,
      month: null,
    };
  }
  return {
    startDate: getMonthStartIsoDate(year, 1),
    endDate: getMonthEndIsoDate(year, 12),
    kind: "year",
    year,
    quarter: null,
    month: null,
  };
}

function doesWindowUseCanonicalBounds(windowBounds) {
  /**
   * True when start/end still match the full year / quarter / month template.
   * Clipped FLOW stacks (e.g. year through Q3 only) fail this check so shifts
   * keep the same partial span.
   */
  if (!windowBounds || windowBounds.year == null) {
    return false;
  }
  if (windowBounds.kind === "year") {
    return (
      windowBounds.startDate === getMonthStartIsoDate(windowBounds.year, 1) &&
      windowBounds.endDate === getMonthEndIsoDate(windowBounds.year, 12)
    );
  }
  if (windowBounds.kind === "quarter" && windowBounds.quarter != null) {
    const endMonth =
      ECONOMIC_RECAP_QUARTER_END_MONTH_BY_QUARTER[windowBounds.quarter];
    const startMonth = endMonth - 2;
    return (
      windowBounds.startDate ===
        getMonthStartIsoDate(windowBounds.year, startMonth) &&
      windowBounds.endDate === getMonthEndIsoDate(windowBounds.year, endMonth)
    );
  }
  if (windowBounds.kind === "month" && windowBounds.month != null) {
    return (
      windowBounds.startDate ===
        getMonthStartIsoDate(windowBounds.year, windowBounds.month) &&
      windowBounds.endDate ===
        getMonthEndIsoDate(windowBounds.year, windowBounds.month)
    );
  }
  return false;
}

function shiftClippedWindowBounds(windowBounds, months) {
  /** Shift a clipped window by moving its concrete start/end dates. */
  const shiftedStart = shiftPeriodDateMonths(windowBounds.startDate, months);
  const shiftedEnd = shiftPeriodDateMonths(windowBounds.endDate, months);
  if (!shiftedStart || !shiftedEnd) {
    return null;
  }
  const shiftedYear = Number(String(shiftedStart).slice(0, 4));
  const shiftedMonth = Number(String(shiftedStart).slice(5, 7));
  if (windowBounds.kind === "year") {
    return {
      ...windowBounds,
      startDate: shiftedStart,
      endDate: shiftedEnd,
      year: shiftedYear,
      quarter: null,
      month: null,
    };
  }
  if (windowBounds.kind === "quarter") {
    return {
      ...windowBounds,
      startDate: shiftedStart,
      endDate: shiftedEnd,
      year: shiftedYear,
      quarter: Math.floor((shiftedMonth - 1) / 3) + 1,
      month: null,
    };
  }
  return {
    ...windowBounds,
    startDate: shiftedStart,
    endDate: shiftedEnd,
    year: shiftedYear,
    quarter: null,
    month: shiftedMonth,
  };
}

function shiftAsOfWindowBounds(windowBounds, months) {
  /**
   * Shift a window by whole months. Canonical year/quarter/month windows use
   * field math so month-end dates do not spill; clipped FLOW stacks keep the
   * same partial start/end span (e.g. Q1–Q3 → prior Q1–Q3).
   */
  if (!windowBounds || months == null) {
    return null;
  }
  if (!doesWindowUseCanonicalBounds(windowBounds)) {
    return shiftClippedWindowBounds(windowBounds, months);
  }
  if (windowBounds.kind === "year" && windowBounds.year != null) {
    const shiftedYear = windowBounds.year - Math.trunc(months / 12);
    if (months % 12 !== 0) {
      return shiftClippedWindowBounds(windowBounds, months);
    }
    return getAsOfWindowBounds(shiftedYear, null, null, "ANNUAL");
  }
  if (windowBounds.kind === "quarter" && windowBounds.quarter != null) {
    const absoluteQuarter =
      windowBounds.year * 4 + (windowBounds.quarter - 1) - Math.trunc(months / 3);
    const shiftedYear = Math.floor(absoluteQuarter / 4);
    const shiftedQuarter = (absoluteQuarter % 4) + 1;
    return getAsOfWindowBounds(shiftedYear, shiftedQuarter, null, "QUARTERLY");
  }
  if (windowBounds.kind === "month" && windowBounds.month != null) {
    const absoluteMonth =
      windowBounds.year * 12 + (windowBounds.month - 1) - months;
    const shiftedYear = Math.floor(absoluteMonth / 12);
    const shiftedMonth = (absoluteMonth % 12) + 1;
    return getAsOfWindowBounds(shiftedYear, null, shiftedMonth, "MONTHLY");
  }
  return null;
}

function clipStackedWindowBoundsToAvailableData(record, windowBounds) {
  /**
   * End (and start) a FLOW stack at the prints actually present so Comparison /
   * Mode lookback cover the same span (2026 Q1–Q3 → 2025 Q1–Q3). Annual-
   * frequency prints already own the full period — leave them alone.
   */
  if (!record || !windowBounds || !doesMeasureStackInWindow(record.measure_type)) {
    return windowBounds;
  }
  if (String(record.frequency || "").toUpperCase() === "ANNUAL") {
    return windowBounds;
  }
  const points = filterTimeSeriesToWindow(record.time_series, windowBounds);
  if (points.length === 0) {
    return windowBounds;
  }
  // Chronological series: first / last points bound the owned stack span.
  const firstPoint = points[0];
  const latestPoint = points[points.length - 1];
  let startDate = windowBounds.startDate;
  let endDate = windowBounds.endDate;
  if (firstPoint.period_date && firstPoint.period_date > startDate) {
    startDate = firstPoint.period_date;
  }
  if (latestPoint.period_date && latestPoint.period_date < endDate) {
    endDate = latestPoint.period_date;
  }
  if (startDate === windowBounds.startDate && endDate === windowBounds.endDate) {
    return windowBounds;
  }
  return {
    ...windowBounds,
    startDate,
    endDate,
  };
}

function comparisonLookbackMonths(comparison, frequency) {
  const frequencyUpper = String(frequency || "").toUpperCase();
  if (comparison === COMPARISON_YEAR) {
    return 12;
  }
  if (comparison === COMPARISON_QUARTER) {
    if (frequencyUpper === "ANNUAL") {
      return null;
    }
    return 3;
  }
  return null;
}

function doesMeasureStackInWindow(measureType) {
  /** Only FLOW stacks inside an As-of window (calendar YTD). INDEX never sums. */
  return String(measureType || "").toUpperCase() === "FLOW";
}

function getFlowYtdAsOfWindowBounds(year, quarter, month, frequency) {
  /**
   * FLOW As-of window: always from 1 Jan of the selected year through the
   * as-of end (year / quarter / month). Annual frequency stays full year.
   */
  if (year == null) {
    return null;
  }
  const frequencyUpper = String(frequency || "").toUpperCase();
  if (frequencyUpper === "ANNUAL") {
    return getAsOfWindowBounds(year, null, null, frequency);
  }
  let endDate;
  if (month != null) {
    endDate = getMonthEndIsoDate(year, month);
  } else if (quarter != null) {
    const endMonth = ECONOMIC_RECAP_QUARTER_END_MONTH_BY_QUARTER[quarter];
    endDate = getMonthEndIsoDate(year, endMonth);
  } else {
    endDate = getMonthEndIsoDate(year, 12);
  }
  // kind 'year' so partial labels reuse '2025 (Q1 - Q3)' / '2025 (Jan - Sep)'.
  return {
    startDate: getMonthStartIsoDate(year, 1),
    endDate,
    kind: "year",
    year,
    quarter: null,
    month: null,
  };
}

function filterTimeSeriesToWindow(timeSeries, windowBounds) {
  if (!windowBounds) {
    return timeSeries || [];
  }
  return (timeSeries || []).filter(
    (point) =>
      point.period_date &&
      point.period_date >= windowBounds.startDate &&
      point.period_date <= windowBounds.endDate
  );
}

const MONTH_SHORT_LABEL_BY_NUMBER = {
  1: "Jan",
  2: "Feb",
  3: "Mar",
  4: "Apr",
  5: "May",
  6: "Jun",
  7: "Jul",
  8: "Aug",
  9: "Sep",
  10: "Oct",
  11: "Nov",
  12: "Dec",
};

function formatWindowPeriodLabel(windowBounds) {
  if (!windowBounds) {
    return null;
  }
  if (windowBounds.kind === "year") {
    return String(windowBounds.year);
  }
  if (windowBounds.kind === "quarter") {
    return `${windowBounds.year}Q${windowBounds.quarter}`;
  }
  if (windowBounds.kind === "month" && windowBounds.month != null) {
    const monthText = String(windowBounds.month).padStart(2, "0");
    return `${windowBounds.year}-${monthText}`;
  }
  return null;
}

function formatPartialStackedPeriodLabel(windowBounds, points, frequency) {
  /**
   * Incomplete FLOW stacks name the owned range (e.g. '2025 (Q1 - Q3)',
   * '2025 (Jan - Sep)'). Full coverage or annual prints keep the plain window
   * label so a complete year is not shown as Q1–Q4.
   */
  if (!windowBounds || !points || points.length === 0) {
    return formatWindowPeriodLabel(windowBounds);
  }
  // Chronological series: last point is the newest print in the window.
  const latestPoint = points[points.length - 1];
  const latestMonth = Number(String(latestPoint.period_date || "").slice(5, 7));
  if (!latestMonth) {
    return formatWindowPeriodLabel(windowBounds) || latestPoint.period;
  }
  const frequencyUpper = String(frequency || "").toUpperCase();
  if (windowBounds.kind === "year") {
    if (frequencyUpper === "ANNUAL") {
      return String(windowBounds.year);
    }
    if (frequencyUpper === "QUARTERLY") {
      const endQuarter = Math.floor((latestMonth - 1) / 3) + 1;
      if (endQuarter >= 4 && points.length >= 4) {
        return String(windowBounds.year);
      }
      return `${windowBounds.year} (Q1 - Q${endQuarter})`;
    }
    if (frequencyUpper === "MONTHLY") {
      if (latestMonth >= 12 && points.length >= 12) {
        return String(windowBounds.year);
      }
      const endMonthLabel = MONTH_SHORT_LABEL_BY_NUMBER[latestMonth];
      return `${windowBounds.year} (Jan - ${endMonthLabel})`;
    }
  }
  if (windowBounds.kind === "quarter" && frequencyUpper === "MONTHLY") {
    const startMonth = windowBounds.quarter * 3 - 2;
    const endMonth = windowBounds.quarter * 3;
    if (latestMonth >= endMonth && points.length >= 3) {
      return formatWindowPeriodLabel(windowBounds);
    }
    const startLabel = MONTH_SHORT_LABEL_BY_NUMBER[startMonth];
    const endLabel = MONTH_SHORT_LABEL_BY_NUMBER[latestMonth];
    return `${windowBounds.year}Q${windowBounds.quarter} (${startLabel} - ${endLabel})`;
  }
  return formatWindowPeriodLabel(windowBounds) || latestPoint.period;
}

function getLevelInWindow(record, windowBounds) {
  /**
   * FLOW → sum prints in the window (SAAR ÷4 first). Other measures → last
   * print in the window. Returns { value, period, period_date }.
   */
  if (!record || !windowBounds) {
    return { value: null, period: null, period_date: null };
  }
  const points = filterTimeSeriesToWindow(record.time_series, windowBounds);
  if (points.length === 0) {
    return { value: null, period: null, period_date: null };
  }
  // Chronological series: last point is the newest print in the window.
  const latestPoint = points[points.length - 1];
  if (doesMeasureStackInWindow(record.measure_type)) {
    const isAnnualized = Boolean(record.is_annualized);
    let total = 0;
    for (const point of points) {
      total += isAnnualized ? point.value / 4 : point.value;
    }
    return {
      value: total,
      period:
        formatPartialStackedPeriodLabel(
          windowBounds,
          points,
          record.frequency
        ) || latestPoint.period,
      period_date: latestPoint.period_date,
    };
  }
  return {
    value: latestPoint.value,
    period: formatWindowPeriodLabel(windowBounds) || latestPoint.period,
    period_date: latestPoint.period_date,
  };
}

function getVsGdpLevelInWindow(record, location, windowBounds) {
  /**
   * vsGDP for one As-of window: numerator and GDP use the same bounds.
   * PERCENT series pass through as a plain window level.
   */
  // 'PERCENT' matches ABS_UNIT_PERCENT (declared later with other unit constants).
  if ((record.base_unit || "") === "PERCENT") {
    return getLevelInWindow(record, windowBounds);
  }
  const gdpRecord = getGdpDenominatorRecord(record, location);
  if (!gdpRecord) {
    return { value: null, period: null, period_date: null };
  }
  const numerator = getLevelInWindow(record, windowBounds);
  const gdpLevel = getLevelInWindow(gdpRecord, windowBounds);
  if (numerator.value == null || gdpLevel.value == null || gdpLevel.value === 0) {
    return { value: null, period: numerator.period, period_date: numerator.period_date };
  }
  const outstandingUnit = record.base_unit || "";
  const gdpUnit = gdpRecord.base_unit || "";
  const outstandingIsStock = (record.measure_type || "") === "STOCK";
  const outstandingIsAnnualFrequency = (record.frequency || "") === "ANNUAL";
  const outstandingAnnualScale =
    Boolean(record.is_annualized) || outstandingIsAnnualFrequency;
  const gdpAnnualized = Boolean(gdpRecord.is_annualized);
  let outstandingValue = scaleValueToMagnitude(
    numerator.value,
    outstandingUnit,
    gdpUnit
  );
  let gdpValue = gdpLevel.value;
  // Window sums already converted SAAR→period; treat stacked FLOW as period-scale.
  const numeratorAlreadyPeriodScale =
    doesMeasureStackInWindow(record.measure_type) &&
    windowBounds.kind !== "month";
  if (outstandingIsStock) {
    if (!gdpAnnualized && windowBounds.kind === "quarter") {
      gdpValue *= 4;
    }
  } else if (
    !outstandingAnnualScale &&
    !numeratorAlreadyPeriodScale &&
    gdpAnnualized
  ) {
    outstandingValue *= 4;
  } else if (
    outstandingAnnualScale &&
    !gdpAnnualized &&
    windowBounds.kind === "quarter"
  ) {
    gdpValue *= 4;
  }
  return {
    value: (outstandingValue / gdpValue) * 100,
    period: numerator.period,
    period_date: numerator.period_date,
  };
}

function valuesFromOwnedWindows(currentLevel, previousLevel) {
  /**
   * Current and Previous are already Mode-transformed window values. Change is
   * always Current − Previous (level diff or pp).
   */
  const currVal = currentLevel.value;
  const prevVal = previousLevel.value;
  return {
    current: currVal,
    previous: prevVal,
    change: currVal != null && prevVal != null ? currVal - prevVal : null,
    period: currentLevel.period,
  };
}

function listPeriodDatesFromRecapSections(sections) {
  const periodDates = [];
  for (const categoryGroup of sections || []) {
    for (const subcategoryGroup of categoryGroup.subcategories || []) {
      for (const entry of subcategoryGroup.entries || []) {
        for (const point of entry.time_series || []) {
          if (point.period_date) {
            periodDates.push(point.period_date);
          }
        }
      }
    }
  }
  return periodDates;
}

function getAsOfAvailability(year) {
  const periodDates = listPeriodDatesFromRecapSections(
    economicRecapSectionsSource
  );
  const availableYears = new Set(
    periodDates
      .map((periodDate) => Number(String(periodDate).slice(0, 4)))
      .filter((periodYear) => Number.isFinite(periodYear))
  );
  if (year == null) {
    return {
      years: availableYears,
      quarters: new Set(),
      months: new Set(),
    };
  }
  const yearPeriodDates = periodDates.filter((periodDate) =>
    String(periodDate).startsWith(`${year}-`)
  );
  const availableMonths = new Set(
    yearPeriodDates
      .map((periodDate) => Number(String(periodDate).slice(5, 7)))
      .filter((periodMonth) => periodMonth >= 1 && periodMonth <= 12)
  );
  const availableQuarters = new Set(
    Array.from(availableMonths).map((periodMonth) =>
      Math.floor((periodMonth - 1) / 3) + 1
    )
  );
  return {
    years: availableYears,
    quarters: availableQuarters,
    months: availableMonths,
  };
}

applyEconomicRecapAsOfFilter();

