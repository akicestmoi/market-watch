function findRealGdpRecord(location) {
  /** Real GDP sits under Growth — search every category for that location. */
  for (const section of economicRecapSections) {
    const match = findRecord("Real GDP", section.category, location);
    if (match) {
      return match;
    }
  }
  return undefined;
}

function getGdpDenominatorRecord(record, location) {
  /**
   * Pick Nominal or Real GDP so vsGDP / % of GDP stays price-basis matched.
   */
  if ((record.price_basis || "") === "REAL") {
    return findRealGdpRecord(location);
  }
  return findNominalGdpRecord(location);
}

function getVsGdpTimeSeries(record, location) {
  /**
   * vsGDP: outstanding / matching-price-basis GDP × 100. Series already stored
   * as PERCENT (e.g. IMF primary balance) pass through unchanged.
   */
  if ((record.base_unit || "") === ABS_UNIT_PERCENT) {
    return record.time_series || [];
  }
  const gdpRecord = getGdpDenominatorRecord(record, location);
  if (!gdpRecord || !record.time_series || !gdpRecord.time_series) {
    return [];
  }
  return buildPctOfGdpTimeSeries(record, gdpRecord);
}

/**
 * Sum quarterly / monthly GDP into one January-1 total per calendar year
 * ('average: true' returns the yearly mean instead, for SAAR levels).
 *
 * Returns chronological (oldest → newest) points so 'valuesForLevelSeries'
 * can take the last entry as Current — same convention as outstanding series.
 * Only complete years are kept (4 quarters or 12 months) so a partial trailing
 * year cannot become the denominator for an annual flow.
 */
function buildCalendarYearSumTimeSeries(timeSeries, { average = false } = {}) {
  // Usage of Map: calendar year → { period, period_date, value, observationCount }.
  const totalByYear = new Map();
  for (const point of timeSeries || []) {
    const year = Number(String(point.period_date || "").slice(0, 4));
    if (!Number.isFinite(year)) {
      continue;
    }
    const existing = totalByYear.get(year);
    if (existing) {
      existing.value += point.value;
      existing.observationCount += 1;
      continue;
    }
    totalByYear.set(year, {
      period: `${year}`,
      period_date: `${year}-01-01`,
      value: point.value,
      observationCount: 1,
    });
  }
  const observationCounts = Array.from(totalByYear.values()).map(
    (entry) => entry.observationCount
  );
  // Quarterly GDP → 4; monthly → 12. Mixed / empty → keep every year.
  const requiredObservations = observationCounts.includes(4)
    ? 4
    : observationCounts.includes(12)
      ? 12
      : null;
  return Array.from(totalByYear.values())
    .filter((entry) =>
      requiredObservations == null
        ? true
        : entry.observationCount >= requiredObservations
    )
    .map(({ period, period_date, value, observationCount }) => ({
      period,
      period_date,
      // Mean of a year's SAAR levels is that year's annual amount.
      value: average ? value / observationCount : value,
    }))
    .sort((left, right) =>
      left.period_date < right.period_date
        ? -1
        : left.period_date > right.period_date
          ? 1
          : 0
    );
}

/**
 * Build outstanding / GDP × 100, matching magnitude and annualization.
 *
 * Stocks (Government Debt, FX reserves, …) are end-of-period levels: never ×4
 * the stock. When GDP is a quarterly period sum, annualize the denominator
 * (×4) so the ratio is stock / annual GDP. Period-level flows still ×4 against
 * SAAR GDP (e.g. US BoP M$ vs GDP B$ SAAR). Eurostat BoP and namq Nominal GDP
 * are both M€ period levels for flows, so no extra step. JP Cabinet Office
 * flows and Nominal GDP are both annualized B¥. Annual-frequency flows match
 * calendar-year GDP (sum of that year's period levels, or mean of its SAAR
 * levels), not Q1×4 / Q1 SAAR.
 */
function buildPctOfGdpTimeSeries(outstandingRecord, gdpRecord) {
  const outstandingUnit = outstandingRecord.base_unit || "";
  const gdpUnit = gdpRecord.base_unit || "";
  const outstandingIsStock = (outstandingRecord.measure_type || "") === "STOCK";
  const outstandingIsAnnualFrequency =
    (outstandingRecord.frequency || "") === "ANNUAL";
  // Annual-frequency flows are already full-year totals (same scale as SAAR).
  const outstandingAnnualScale =
    Boolean(outstandingRecord.is_annualized) || outstandingIsAnnualFrequency;
  const gdpAnnualized = Boolean(gdpRecord.is_annualized);
  const useCalendarYearGdp =
    outstandingIsAnnualFrequency && !outstandingIsStock && !gdpAnnualized;
  // Annual flow vs SAAR GDP (US / JP): average that year's SAAR levels.
  const useCalendarYearAverageGdp =
    outstandingIsAnnualFrequency && !outstandingIsStock && gdpAnnualized;
  const gdpTimeSeries = useCalendarYearGdp
    ? buildCalendarYearSumTimeSeries(gdpRecord.time_series)
    : useCalendarYearAverageGdp
      ? buildCalendarYearSumTimeSeries(gdpRecord.time_series, { average: true })
      : gdpRecord.time_series;
  return alignTimeSeriesByPeriod(gdpTimeSeries, outstandingRecord.time_series)
    .map((point) => {
      if (point.parentValue === 0) {
        return null;
      }
      let outstandingValue = scaleValueToMagnitude(
        point.childValue,
        outstandingUnit,
        gdpUnit
      );
      let gdpValue = point.parentValue;
      if (outstandingIsStock) {
        // Stock / annual GDP. SAAR GDP is already annual; period GDP ×4.
        if (!gdpAnnualized) {
          gdpValue *= 4;
        }
      } else if (!outstandingAnnualScale && gdpAnnualized) {
        // Period-level flow vs SAAR GDP (e.g. US BoP M$ vs GDP B$ SAAR).
        outstandingValue *= 4;
      } else if (
        outstandingAnnualScale &&
        !gdpAnnualized &&
        !useCalendarYearGdp
      ) {
        gdpValue *= 4;
      }
      return {
        period: point.period,
        period_date: point.period_date,
        value: (outstandingValue / gdpValue) * 100,
      };
    })
    .filter(Boolean);
}

/** Calendar months between successive YTD steps for a publication frequency. */
function ytdStepMonthsForFrequency(frequency) {
  const freq = String(frequency || "").toUpperCase();
  if (freq === "MONTHLY") {
    return 1;
  }
  if (freq === "ANNUAL") {
    return 12;
  }
  return 3;
}

const YTD_MONTH_ABBREVS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

/**
 * Running year-to-date sums of a chronological series.
 *
 * Quarterly: each point is Q1..Qn of its calendar year (e.g. 2025Q2 →
 * 25Q1 + 25Q2). Monthly: Jan..n of that year. A year only yields points while
 * periods are contiguous from period 1, so a gap cannot shrink the window and
 * skew the same-period comparison.
 */
function buildYearToDateCumulativeTimeSeries(timeSeries, frequency) {
  const stepMonths = ytdStepMonthsForFrequency(frequency);
  // Usage of Map: calendar year → { nextMonth, total } running state.
  const runningTotalByYear = new Map();
  const cumulativeSeries = [];
  const ordered = [...(timeSeries || [])].sort((left, right) =>
    String(left.period_date || "").localeCompare(String(right.period_date || ""))
  );
  for (const point of ordered) {
    const [yearText, monthText] = String(point.period_date || "").split("-");
    const year = Number(yearText);
    const month = Number(monthText);
    if (!year || !month) {
      continue;
    }
    const runningTotal = runningTotalByYear.get(year) || {
      nextMonth: 1,
      total: 0,
    };
    if (runningTotal.nextMonth == null || month !== runningTotal.nextMonth) {
      // Gap or missing period 1: stop this year so later periods are not summed.
      runningTotal.nextMonth = null;
      runningTotalByYear.set(year, runningTotal);
      continue;
    }
    runningTotal.total += point.value;
    const nextExpected = month + stepMonths;
    runningTotal.nextMonth = nextExpected <= 12 ? nextExpected : null;
    runningTotalByYear.set(year, runningTotal);
    cumulativeSeries.push({
      period: point.period,
      period_date: point.period_date,
      value: runningTotal.total,
    });
  }
  return cumulativeSeries;
}

function formatYtdPeriodLabel(periodDate, frequency) {
  /**
   * Label a YTD window from its ending period date. Complete year → '2025';
   * partial quarterly → '2025 (Q1 - Q3)'; partial monthly → '2025 (Jan - Sep)'.
   */
  const year = Number(String(periodDate || "").slice(0, 4));
  const month = Number(String(periodDate || "").slice(5, 7));
  if (!Number.isFinite(year) || year <= 0 || !month || month < 1 || month > 12) {
    return null;
  }
  const freq = String(frequency || "").toUpperCase();
  if (freq === "ANNUAL" || month === 12) {
    return String(year);
  }
  if (freq === "MONTHLY") {
    return `${year} (Jan - ${YTD_MONTH_ABBREVS[month - 1]})`;
  }
  const endQuarter = Math.floor((month - 1) / 3) + 1;
  if (endQuarter < 1 || endQuarter > 4) {
    return null;
  }
  if (endQuarter === 4) {
    return String(year);
  }
  return `${year} (Q1 - Q${endQuarter})`;
}

function valuesForYtdSamePeriodLevels(ytdSeries, frequency) {
  /**
   * Current = latest year-to-date level; Previous = the same window of the
   * prior year (same period one year earlier in the cumulative series).
   * Period names the YTD window, e.g. '2025 (Q1 - Q3)', not 25Q3 alone.
   */
  const values = valuesForLevelSeriesCalendar(ytdSeries, 12);
  if (!ytdSeries || ytdSeries.length === 0) {
    return values;
  }
  const latestYtdPoint = ytdSeries[ytdSeries.length - 1];
  return {
    ...values,
    period:
      formatYtdPeriodLabel(latestYtdPoint.period_date, frequency) ||
      values.period,
  };
}

function valuesForYtdSamePeriodYoy(timeSeries, frequency) {
  /**
   * Current = YoY of the latest year-to-date sum vs the same window one year
   * earlier; Previous = that prior-year window's YoY vs the year before;
   * Change = Current − Previous (pp).
   */
  const ytdSeries = buildYearToDateCumulativeTimeSeries(timeSeries, frequency);
  if (ytdSeries.length === 0) {
    return { current: null, previous: null, change: null, period: null };
  }
  const ytdByPeriodDate = new Map(
    ytdSeries.map((point) => [point.period_date, point])
  );
  const yoyForPeriodDate = (periodDate) => {
    const ytdPoint = ytdByPeriodDate.get(periodDate);
    const priorYearPeriodDate = shiftPeriodDateMonths(periodDate, 12);
    const priorYearPoint = priorYearPeriodDate
      ? ytdByPeriodDate.get(priorYearPeriodDate)
      : null;
    if (!ytdPoint || !priorYearPoint) {
      return null;
    }
    return pctChange(ytdPoint.value, priorYearPoint.value);
  };
  const latestYtdPoint = ytdSeries[ytdSeries.length - 1];
  const currentYoy = yoyForPeriodDate(latestYtdPoint.period_date);
  const priorYearPeriodDate = shiftPeriodDateMonths(
    latestYtdPoint.period_date,
    12
  );
  const previousYoy = priorYearPeriodDate
    ? yoyForPeriodDate(priorYearPeriodDate)
    : null;
  return {
    current: currentYoy,
    previous: previousYoy,
    change:
      currentYoy != null && previousYoy != null ? currentYoy - previousYoy : null,
    period:
      formatYtdPeriodLabel(latestYtdPoint.period_date, frequency) ||
      latestYtdPoint.period,
  };
}

function convertToPeriodLevelTimeSeries(timeSeries, isAnnualized) {
  /** Turn SAAR / annualized quarterly levels into one-quarter amounts (÷4). */
  if (!isAnnualized) {
    return timeSeries || [];
  }
  return (timeSeries || []).map((point) => ({
    period: point.period,
    period_date: point.period_date,
    value: point.value / 4,
  }));
}

function buildYtdPctOfGdpTimeSeries(record, location) {
  /**
   * Year-to-date flow / GDP over the same quarters × 100. Both sides are
   * first restricted to quarters present in each, so the windows match.
   */
  const gdpRecord = getGdpDenominatorRecord(record, location);
  if (!gdpRecord || !record.time_series || !gdpRecord.time_series) {
    return [];
  }
  const recordUnit = record.base_unit || "";
  const gdpUnit = gdpRecord.base_unit || "";
  const aligned = alignTimeSeriesByPeriod(
    convertToPeriodLevelTimeSeries(
      gdpRecord.time_series,
      Boolean(gdpRecord.is_annualized)
    ),
    convertToPeriodLevelTimeSeries(
      record.time_series,
      Boolean(record.is_annualized)
    )
  );
  const frequency = record.frequency;
  const ytdGdpSeries = buildYearToDateCumulativeTimeSeries(
    aligned.map((point) => ({
      period: point.period,
      period_date: point.period_date,
      value: point.parentValue,
    })),
    frequency
  );
  const ytdFlowSeries = buildYearToDateCumulativeTimeSeries(
    aligned.map((point) => ({
      period: point.period,
      period_date: point.period_date,
      value: scaleValueToMagnitude(point.childValue, recordUnit, gdpUnit),
    })),
    frequency
  );
  return buildShareTimeSeries(ytdGdpSeries, ytdFlowSeries);
}

function getRecordDisplayTimeSeries(record) {
  /** Stored period series (YTD transforms apply only for explicit YTD modes). */
  return (record && record.time_series) || [];
}

function buildYtdCumulativeSeriesForRecord(record) {
  /** Calendar YTD levels after SAAR→period conversion when needed. */
  return buildYearToDateCumulativeTimeSeries(
    convertToPeriodLevelTimeSeries(
      (record && record.time_series) || [],
      Boolean(record && record.is_annualized)
    ),
    record && record.frequency
  );
}

function valuesForYtdSamePeriodRecord(record, location, mode) {
  /**
   * Current / Previous / Change for a YTD-flagged record outside Rel / Contr:
   * Annual = YTD YoY; Raw / vsGDP = YTD level vs the prior-year same window;
   * other growth modes run on the YTD cumulative series.
   */
  const frequency = record.frequency;
  const periodLevelSeries = convertToPeriodLevelTimeSeries(
    record.time_series,
    Boolean(record.is_annualized)
  );
  if (mode === MODE_ANNUAL) {
    return valuesForYtdSamePeriodYoy(periodLevelSeries, frequency);
  }
  if (mode === MODE_RAW) {
    return valuesForYtdSamePeriodLevels(
      buildYearToDateCumulativeTimeSeries(periodLevelSeries, frequency),
      frequency
    );
  }
  if (mode === MODE_VS_GDP) {
    return valuesForYtdSamePeriodLevels(
      buildYtdPctOfGdpTimeSeries(record, location),
      frequency
    );
  }
  return valuesForMode(
    buildYearToDateCumulativeTimeSeries(periodLevelSeries, frequency),
    frequency,
    mode
  );
}

function getComponentRawTimeSeries(childRecord) {
  /** Component Raw / growth modes use the child's own outstanding series. */
  return getRecordDisplayTimeSeries(childRecord);
}

function buildComponentShareOrContributionValues(
  row,
  childRecord,
  location,
  mode
) {
  /**
   * Rel = child / parent share; Contr = contribution of child change to parent.
   * YTD Rel / Contr build calendar YTD on both legs first, then the same math.
   * QoQ / YoY pick the calendar lookback between Current and Previous (and
   * inside the Contr formula).
   */
  const category = row.dataset.category || "";
  let rawSeries = getComponentRawTimeSeries(childRecord);
  const parentName = getComparisonParentName(row);
  const parentRecord = findRecord(parentName, category, location);
  if (!parentRecord) {
    return { values: valuesForLevelSeries([], 1), formatMode: MODE_RAW };
  }
  let parentSeries = getRecordDisplayTimeSeries(parentRecord);
  if (isYtdRelMode(mode) || isYtdContrMode(mode)) {
    rawSeries = buildYearToDateCumulativeTimeSeries(
      convertToPeriodLevelTimeSeries(
        rawSeries,
        Boolean(childRecord.is_annualized)
      ),
      childRecord.frequency
    );
    parentSeries = buildYtdCumulativeSeriesForRecord(parentRecord);
  }
  const lookbackMonths = componentComparisonLookbackMonths(
    childRecord.frequency,
    mode
  );
  if (isRelMode(mode)) {
    const shareSeries = buildShareTimeSeries(parentSeries, rawSeries);
    return {
      values: valuesForLevelSeriesCalendar(shareSeries, lookbackMonths),
      formatMode: MODE_RAW,
      formatRecord: { base_unit: ABS_UNIT_PERCENT, base_currency: "" },
    };
  }
  const contributionSeries = buildContributionTimeSeries(
    parentSeries,
    rawSeries,
    lookbackMonths
  );
  return {
    values: valuesForLevelSeries(contributionSeries, 1),
    formatMode: MODE_RAW,
    formatRecord: { base_unit: ABS_UNIT_PP, base_currency: "" },
  };
}

function getWindowLevelForMode(record, location, mode, windowBounds) {
  /**
   * Mode transforms one As-of/Comparison window in place. Growth modes use
   * Mode lookback from that window (not the Comparison window), so Current
   * stays fixed when Comparison changes.
   */
  if (mode === MODE_VS_GDP || mode === MODE_YTD_VS_GDP) {
    // As-of FLOW windows are already calendar YTD, so YTDvsGDP shares vsGDP math.
    return getVsGdpLevelInWindow(record, location, windowBounds);
  }
  if (mode === MODE_YTD_RAW) {
    return getLevelInWindow(record, windowBounds);
  }
  if (mode === MODE_YTD_YOY) {
    mode = MODE_ANNUAL;
  }
  if (
    mode === MODE_MONTH ||
    mode === MODE_QUARTER ||
    mode === MODE_ANNUALIZED_QUARTER ||
    mode === MODE_ANNUAL
  ) {
    const currentLevel = getLevelInWindow(record, windowBounds);
    const lookbackMonths = lookbackMonthsForMode(record.frequency, mode);
    const lookbackBounds = shiftAsOfWindowBounds(windowBounds, lookbackMonths);
    const lookbackLevel = getLevelInWindow(record, lookbackBounds);
    const transformedValue =
      mode === MODE_ANNUALIZED_QUARTER
        ? annualizedQoqPercent(currentLevel.value, lookbackLevel.value)
        : pctChange(currentLevel.value, lookbackLevel.value);
    return {
      value: transformedValue,
      period: currentLevel.period,
      period_date: currentLevel.period_date,
    };
  }
  return getLevelInWindow(record, windowBounds);
}

function getComponentShareLevelInWindow(
  childRecord,
  parentRecord,
  windowBounds
) {
  const childLevel = getLevelInWindow(childRecord, windowBounds);
  const parentLevel = getLevelInWindow(parentRecord, windowBounds);
  if (
    childLevel.value == null ||
    parentLevel.value == null ||
    parentLevel.value === 0
  ) {
    return { value: null, period: childLevel.period, period_date: childLevel.period_date };
  }
  const childUnit = childRecord.base_unit || "";
  const parentUnit = parentRecord.base_unit || "";
  const scaledChild = scaleValueToMagnitude(
    childLevel.value,
    childUnit,
    parentUnit
  );
  return {
    value: (scaledChild / parentLevel.value) * 100,
    period: childLevel.period,
    period_date: childLevel.period_date,
  };
}

function getComponentContributionLevelInWindow(
  childRecord,
  parentRecord,
  currentBounds,
  previousBounds
) {
  const childCurrent = getLevelInWindow(childRecord, currentBounds);
  const childPrevious = getLevelInWindow(childRecord, previousBounds);
  const parentPrevious = getLevelInWindow(parentRecord, previousBounds);
  if (
    childCurrent.value == null ||
    childPrevious.value == null ||
    parentPrevious.value == null ||
    parentPrevious.value === 0
  ) {
    return {
      value: null,
      period: childCurrent.period,
      period_date: childCurrent.period_date,
    };
  }
  const childUnit = childRecord.base_unit || "";
  const parentUnit = parentRecord.base_unit || "";
  const childDelta =
    scaleValueToMagnitude(childCurrent.value, childUnit, parentUnit) -
    scaleValueToMagnitude(childPrevious.value, childUnit, parentUnit);
  return {
    value: (childDelta / Math.abs(parentPrevious.value)) * 100,
    period: childCurrent.period,
    period_date: childCurrent.period_date,
  };
}

function buildValuesForAsOfComparison(
  row,
  record,
  location,
  mode,
  isComponentChild
) {
  /**
   * As-of × Comparison own Current/Previous levels; Mode only formats them.
   * Latest As-of with Comparison Year/Quarter shifts from the latest print.
   */
  const frequency = record.frequency;
  let comparison = normalizeComparisonForAsOf(
    economicRecapComparisonState,
    economicRecapAsOfState.year,
    economicRecapAsOfState.quarter,
    economicRecapAsOfState.month
  );
  if (
    comparison === COMPARISON_QUARTER &&
    String(frequency || "").toUpperCase() === "ANNUAL"
  ) {
    comparison = COMPARISON_LATEST;
  }

  const isFlowMeasure = doesMeasureStackInWindow(record.measure_type);
  let currentBounds =
    isFlowMeasure && economicRecapAsOfState.year != null
      ? getFlowYtdAsOfWindowBounds(
        economicRecapAsOfState.year,
        economicRecapAsOfState.quarter,
        economicRecapAsOfState.month,
        frequency
      )
      : getAsOfWindowBounds(
        economicRecapAsOfState.year,
        economicRecapAsOfState.quarter,
        economicRecapAsOfState.month,
        frequency
      );

  // Latest As-of: pin Current to the latest print's native period window.
  // FLOW stays point-in-time here (dashboard), not calendar YTD.
  if (!currentBounds) {
    const series = record.time_series || [];
    if (series.length === 0) {
      return { current: null, previous: null, change: null, period: null };
    }
    // Chronological series: last point is the latest print.
    const latestPoint = series[series.length - 1];
    const periodDate = latestPoint.period_date;
    const year = Number(String(periodDate).slice(0, 4));
    const month = Number(String(periodDate).slice(5, 7));
    const frequencyUpper = String(frequency || "").toUpperCase();
    if (frequencyUpper === "ANNUAL") {
      currentBounds = getAsOfWindowBounds(year, null, null, frequency);
    } else if (frequencyUpper === "QUARTERLY") {
      const quarter = Math.floor((month - 1) / 3) + 1;
      currentBounds = getAsOfWindowBounds(year, quarter, null, frequency);
    } else {
      currentBounds = getAsOfWindowBounds(year, null, month, frequency);
    }
  }

  const workingRecord =
    isComponentChild
      ? {
        ...record,
        time_series: getComponentRawTimeSeries(record),
      }
      : record;

  // Clip stacked Current to prints that exist (Q1–Q3, not empty Q4) so
  // Comparison / Mode lookback shift the same span on Previous.
  currentBounds = clipStackedWindowBoundsToAvailableData(
    workingRecord,
    currentBounds
  );

  // FLOW with an explicit As-of year always compares to the same YTD prior year.
  // Other measures keep Comparison Year / Quarter / Latest lookbacks.
  const frequencyUpper = String(frequency || "").toUpperCase();
  const shiftMonths =
    isFlowMeasure && economicRecapAsOfState.year != null
      ? 12
      : comparison === COMPARISON_LATEST
        ? frequencyUpper === "MONTHLY"
          ? 1
          : frequencyUpper === "ANNUAL"
            ? 12
            : 3
        : comparisonLookbackMonths(comparison, frequency);
  const previousBounds = shiftAsOfWindowBounds(currentBounds, shiftMonths);

  if (
    isComponentChild &&
    isComponentShareOrContributionMode(mode)
  ) {
    const parentName = getComparisonParentName(row);
    const parentRecord = findRecord(
      parentName,
      row.dataset.category || "",
      location
    );
    if (!parentRecord) {
      return { current: null, previous: null, change: null, period: null };
    }
    if (isRelMode(mode)) {
      const currentLevel = getComponentShareLevelInWindow(
        record,
        parentRecord,
        currentBounds
      );
      const previousLevel = getComponentShareLevelInWindow(
        record,
        parentRecord,
        previousBounds
      );
      return valuesFromOwnedWindows(currentLevel, previousLevel);
    }
    // Contr Current = contribution over the Comparison horizon; Previous is
    // the contribution one Comparison step earlier.
    const previousPreviousBounds = shiftAsOfWindowBounds(
      previousBounds,
      shiftMonths
    );
    const currentLevel = getComponentContributionLevelInWindow(
      record,
      parentRecord,
      currentBounds,
      previousBounds
    );
    const previousLevel = getComponentContributionLevelInWindow(
      record,
      parentRecord,
      previousBounds,
      previousPreviousBounds
    );
    return valuesFromOwnedWindows(currentLevel, previousLevel);
  }

  const currentLevel = getWindowLevelForMode(
    workingRecord,
    location,
    mode,
    currentBounds
  );
  const previousLevel = getWindowLevelForMode(
    workingRecord,
    location,
    mode,
    previousBounds
  );
  return valuesFromOwnedWindows(currentLevel, previousLevel);
}
