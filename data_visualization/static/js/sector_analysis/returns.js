function getReturnColor(dailyReturn) {
  if (dailyReturn > 0) {
    const intensity = Math.min(Math.abs(dailyReturn) / 3, 1);
    return `rgba(22, 163, 74, ${0.35 + intensity * 0.55})`;
  }
  if (dailyReturn < 0) {
    const intensity = Math.min(Math.abs(dailyReturn) / 3, 1);
    return `rgba(220, 38, 38, ${0.35 + intensity * 0.55})`;
  }
  return "rgba(148, 163, 184, 0.7)";
}

function getHistoryReturnsByName(historyPoint) {
  return (
    historyPoint.returns_by_sector || historyPoint.returns_by_strategy || {}
  );
}

function listSeriesNames(historyPoints) {
  const names = new Set();
  historyPoints.forEach((historyPoint) => {
    Object.keys(getHistoryReturnsByName(historyPoint)).forEach((name) => {
      names.add(name);
    });
  });
  return Array.from(names).sort();
}

function listSectorNames(historyPoints) {
  return listSeriesNames(historyPoints);
}

function buildIndexedReturnValues(historyPoints, seriesName, startDate) {
  // Base 100 at the window start, then compound each later daily percent return.
  const values = startDate ? [100] : [];
  let indexLevel = 100;
  let hasBasePoint = Boolean(startDate);
  historyPoints.forEach((historyPoint) => {
    const dailyReturn = getHistoryReturnsByName(historyPoint)[seriesName];
    if (dailyReturn === undefined || dailyReturn === null) {
      values.push(null);
      return;
    }
    if (!hasBasePoint) {
      values.push(100);
      hasBasePoint = true;
      indexLevel = 100;
    }
    indexLevel *= 1 + dailyReturn / 100;
    values.push(indexLevel);
  });
  return values;
}

function getPerformersHistoryChartLabels(windowPoints, startDate) {
  if (!startDate) {
    return windowPoints.map((point) => point.date);
  }
  return [startDate, ...windowPoints.map((point) => point.date)];
}

function listSubsectorSlicesForSector(subsectorDay, sectorName) {
  return subsectorDay.filter((slice) => slice.sector === sectorName);
}

function getSliceWithBiggestContribution(slices) {
  if (!slices.length) {
    return null;
  }
  return slices.reduce((best, slice) => {
    if (!best) {
      return slice;
    }
    if (Math.abs(slice.contribution) > Math.abs(best.contribution)) {
      return slice;
    }
    if (
      Math.abs(slice.contribution) === Math.abs(best.contribution) &&
      Math.abs(slice.daily_return) > Math.abs(best.daily_return)
    ) {
      return slice;
    }
    return best;
  }, null);
}

function getSubsectorWithBiggestContribution(subsectorSlices) {
  return getSliceWithBiggestContribution(subsectorSlices);
}

function getSectorWithBiggestContribution(sectorSlices) {
  return getSliceWithBiggestContribution(sectorSlices);
}

function getSubsectorPieTitle(sectorName) {
  return sectorName
    ? `Subsector Daily Move — ${sectorName}`
    : "Subsector Daily Move";
}

function getTopMoversTitle(subsectorName) {
  return subsectorName
    ? `Top 3 Equities — ${subsectorName}`
    : "Top 3 Equities";
}

function getSectorPieBorderWidths(slices, sectorName) {
  return slices.map((slice) => (slice.name === sectorName ? 3 : 1));
}

function getSectorPieBorderColors(slices) {
  // Same stroke on every slice so shared edges stay black (neighbor white
  // borders otherwise paint over one side of the selected outline).
  return slices.map(() => "#0f172a");
}

function buildLineDatasetStyle(sectorName, index, palette) {
  // Match market_charts line stroke; no fill under the curve.
  const colors = palette || HISTORICAL_LINE_PALETTE;
  const color = colors[index % colors.length];
  return {
    label: sectorName,
    borderColor: color,
    backgroundColor: color,
    tension: 0.3,
    fill: false,
    pointRadius: 3,
    pointHoverRadius: 5,
    pointHitRadius: 6,
  };
}

function buildIndexedLineDatasets(historyPoints, sectorNames, startDate, palette) {
  return sectorNames.map((sectorName, index) => ({
    ...buildLineDatasetStyle(sectorName, index, palette),
    data: buildIndexedReturnValues(historyPoints, sectorName, startDate),
  }));
}

function updatePieHighlight(chart, highlightName) {
  if (!chart) {
    return;
  }
  const slices = chart._sectorAnalysisSlices;
  chart.data.datasets[0].borderWidth = getSectorPieBorderWidths(
    slices,
    highlightName,
  );
  chart.data.datasets[0].borderColor = getSectorPieBorderColors(slices);
  chart.update();
}

function updateSelectedSectorHighlight(sectorName) {
  updatePieHighlight(sectorPieChart, sectorName);
}

function updateSelectedSubsectorHighlight(subsectorName) {
  updatePieHighlight(subsectorPieChart, subsectorName);
}

function updateSelectedStrategyHighlight(strategyName) {
  updatePieHighlight(strategyPieChart, strategyName);
}

function parseIsoDate(isoDate) {
  if (!isoDate || typeof isoDate !== "string") {
    return null;
  }
  const [yearText, monthText, dayText] = isoDate.split("-");
  const year = Number(yearText);
  const month = Number(monthText);
  const day = Number(dayText);
  if (!year || !month || !day) {
    return null;
  }
  return new Date(Date.UTC(year, month - 1, day));
}

function formatIsoDate(dateValue) {
  const year = dateValue.getUTCFullYear();
  const month = String(dateValue.getUTCMonth() + 1).padStart(2, "0");
  const day = String(dateValue.getUTCDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function shiftUtcDays(dateValue, dayDelta) {
  const shifted = new Date(dateValue.getTime());
  shifted.setUTCDate(shifted.getUTCDate() + dayDelta);
  return shifted;
}

function shiftUtcMonths(dateValue, monthDelta) {
  const shifted = new Date(
    Date.UTC(
      dateValue.getUTCFullYear(),
      dateValue.getUTCMonth() + monthDelta,
      dateValue.getUTCDate(),
    ),
  );
  // Clamp overflow (e.g. Jan 31 → Feb) back to the last day of the target month.
  if (shifted.getUTCDate() !== dateValue.getUTCDate()) {
    shifted.setUTCDate(0);
  }
  return shifted;
}

function listSortedHistoryDates(historyPoints) {
  return historyPoints
    .map((point) => point.date)
    .filter(Boolean)
    .sort();
}

function findLatestHistoryDateOnOrBefore(historyDates, targetIso) {
  let matched = null;
  historyDates.forEach((historyDate) => {
    if (historyDate <= targetIso) {
      matched = historyDate;
    }
  });
  return matched;
}

function findPeriodStartDate(asOfIso, period, historyDates, customStartIso) {
  const asOfDate = parseIsoDate(asOfIso);
  if (!asOfDate || historyDates.length === 0) {
    return null;
  }
  if (period === PERFORMERS_PERIOD_CUSTOM) {
    if (!customStartIso || !(customStartIso < asOfIso)) {
      return null;
    }
    const customAnchor = findLatestHistoryDateOnOrBefore(
      historyDates,
      customStartIso,
    );
    return customAnchor && customAnchor < asOfIso ? customAnchor : null;
  }
  if (period === PERFORMERS_PERIOD_YTD) {
    const priorYearEnd = formatIsoDate(
      new Date(Date.UTC(asOfDate.getUTCFullYear() - 1, 11, 31)),
    );
    const priorYearAnchor = findLatestHistoryDateOnOrBefore(
      historyDates,
      priorYearEnd,
    );
    if (priorYearAnchor && priorYearAnchor < asOfIso) {
      return priorYearAnchor;
    }
    const yearPrefix = `${asOfDate.getUTCFullYear()}-`;
    const firstInYear = historyDates.find(
      (historyDate) => historyDate.startsWith(yearPrefix) && historyDate < asOfIso,
    );
    return firstInYear || null;
  }
  const targetDate =
    period === PERFORMERS_PERIOD_WEEK
      ? shiftUtcDays(asOfDate, -7)
      : shiftUtcMonths(asOfDate, -1);
  const anchor = findLatestHistoryDateOnOrBefore(
    historyDates,
    formatIsoDate(targetDate),
  );
  if (anchor && anchor < asOfIso) {
    return anchor;
  }
  return null;
}

function compoundSeriesPeriodReturn(historyPoints, seriesName, startDate, endDate) {
  let growth = 1;
  let sawReturn = false;
  historyPoints.forEach((historyPoint) => {
    if (historyPoint.date <= startDate || historyPoint.date > endDate) {
      return;
    }
    const dailyReturn = getHistoryReturnsByName(historyPoint)[seriesName];
    if (dailyReturn === undefined || dailyReturn === null) {
      return;
    }
    growth *= 1 + dailyReturn / 100;
    sawReturn = true;
  });
  return sawReturn ? (growth - 1) * 100 : null;
}

function listSectorPeriodReturns(historyPoints, asOfIso, period, customStartIso) {
  const historyDates = listSortedHistoryDates(historyPoints);
  const startDate = findPeriodStartDate(
    asOfIso,
    period,
    historyDates,
    customStartIso,
  );
  if (!startDate) {
    return [];
  }
  const sectorNames = new Set();
  historyPoints.forEach((historyPoint) => {
    if (historyPoint.date <= startDate || historyPoint.date > asOfIso) {
      return;
    }
    Object.keys(getHistoryReturnsByName(historyPoint)).forEach((name) => {
      sectorNames.add(name);
    });
  });
  const periodReturns = [];
  sectorNames.forEach((sectorName) => {
    const periodReturn = compoundSeriesPeriodReturn(
      historyPoints,
      sectorName,
      startDate,
      asOfIso,
    );
    if (periodReturn === null) {
      return;
    }
    const DailyMoveSlice = sectorDayByName[sectorName] || {};
    periodReturns.push({
      name: sectorName,
      period_return: periodReturn,
      weight: DailyMoveSlice.weight,
      contribution: DailyMoveSlice.contribution,
      start_date: startDate,
      end_date: asOfIso,
    });
  });
  return periodReturns;
}

function listTopSectorsByPeriodReturn(periodReturns, count, ascending) {
  const sorted = [...periodReturns].sort((left, right) => {
    if (left.period_return !== right.period_return) {
      return ascending
        ? left.period_return - right.period_return
        : right.period_return - left.period_return;
    }
    return left.name.localeCompare(right.name);
  });
  return sorted.slice(0, count);
}

function filterHistoryPointsToPeriod(historyPoints, startDate, endDate) {
  if (!startDate) {
    return historyPoints.filter((point) => point.date <= endDate);
  }
  return historyPoints.filter(
    (point) => point.date > startDate && point.date <= endDate,
  );
}

function getHistoryWindowForPeriod(period, customStartIso) {
  const historyDates = listSortedHistoryDates(lineHistoryPoints);
  const startDate = findPeriodStartDate(
    pageAsOfDate,
    period,
    historyDates,
    customStartIso,
  );
  return {
    startDate,
    windowPoints: filterHistoryPointsToPeriod(
      lineHistoryPoints,
      startDate,
      pageAsOfDate,
    ),
  };
}

function listTopSectorsForPeriod(period, customStartIso, ascending) {
  return listTopSectorsByPeriodReturn(
    listSectorPeriodReturns(
      lineHistoryPoints,
      pageAsOfDate,
      period,
      customStartIso,
    ),
    SECTOR_PERFORMERS_COUNT,
    ascending,
  );
}

function listMergedPerformerRows(bestSectors, worstSectors) {
  // Best block: highest first (top). Worst block: best-of-worst first, then
  // down to worst-of-worst at the bottom. Labels stay sector names only.
  const worstOrdered = [...worstSectors].sort((left, right) => {
    if (left.period_return !== right.period_return) {
      return right.period_return - left.period_return;
    }
    return left.name.localeCompare(right.name);
  });
  return [
    ...bestSectors.map((sector) => ({ ...sector, group: "Best" })),
    ...worstOrdered.map((sector) => ({ ...sector, group: "Worst" })),
  ];
}

const performersBarLabelsPlugin = {
  id: "performersBarLabels",
  afterDatasetsDraw(chart) {
    const rows = chart._sectorAnalysisPerformers;
    const meta = chart.getDatasetMeta(0);
    if (!rows || !meta || !Array.isArray(meta.data)) {
      return;
    }
    const { ctx } = chart;
    ctx.save();
    ctx.fillStyle = BAR_INNER_LABEL_COLOR;
    ctx.font = "bold 12px sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    meta.data.forEach((bar, index) => {
      if (!bar || bar.hidden) {
        return;
      }
      const row = rows[index];
      if (!row) {
        return;
      }
      const barLeft = Math.min(bar.x, bar.base);
      const barRight = Math.max(bar.x, bar.base);
      if (barRight - barLeft < 40) {
        return;
      }
      ctx.fillText(
        formatPieReturnLabel(row.period_return),
        (barLeft + barRight) / 2,
        bar.y,
      );
    });
    ctx.restore();
  },
};

