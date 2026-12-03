
function updateRow(row, mode) {
  const indicatorName = row.dataset.indicatorName;
  const category = row.dataset.category;
  const isComponentChild = row.dataset.expansionRelation === "COMPONENT";
  const fixedMode = getFixedDisplayModeForIndicatorName(indicatorName);
  const nameCell = row.querySelector(".name-cell");
  const nameText = nameCell && nameCell.querySelector(".name-text");
  const baseName = (nameCell && nameCell.dataset.baseName) || indicatorName;
  const comparisonParentName =
    isComponentChild && fixedMode !== MODE_RAW
      ? getComparisonParentName(row)
      : "";
  const effectiveMode = fixedMode || mode;

  const locationRecords = economicRecapLocations
    .map((loc) => findRecord(indicatorName, category, loc))
    .filter(Boolean);

  const displayName = buildDisplayName(
    baseName,
    effectiveMode,
    locationRecords,
    comparisonParentName
  );
  if (nameText) {
    nameText.textContent = displayName;
  } else if (nameCell) {
    nameCell.textContent = displayName;
  }

  economicRecapLocations.forEach((location) => {
    const record = findRecord(indicatorName, category, location);
    const currCell = row.querySelector(`.loc-curr[data-location="${location}"]`);
    const prevCell = row.querySelector(`.loc-prev[data-location="${location}"]`);
    const chgCell = row.querySelector(`.loc-chg[data-location="${location}"]`);
    const periodCell = row.querySelector(
      `.loc-period[data-location="${location}"]`
    );

    if (!record) {
      setCellText(currCell, "—", true);
      setCellText(prevCell, "—", true);
      setChangeCell(chgCell, "—", null, true);
      if (periodCell) {
        setCellText(periodCell, "—", true);
      }
      return;
    }

    let values;
    let formatMode = effectiveMode;
    let formatRecord = record;
    const modeOwnsLookback = doesModeOwnLookback();
    const measureType = String(record.measure_type || "").toUpperCase();
    const useExplicitFlowYtd =
      modeOwnsLookback &&
      isFlowYtdMode(effectiveMode) &&
      (measureType === "FLOW" || measureType === "DERIVED") &&
      !(isComponentChild && isComponentShareOrContributionMode(effectiveMode));
    if (
      modeOwnsLookback &&
      useExplicitFlowYtd &&
      !(isComponentChild && isComponentShareOrContributionMode(effectiveMode))
    ) {
      // Explicit FLOW YTD modes (YTDvsGDP / YTDRaw / YTDYoY) on Latest.
      const ytdMode = mapFlowYtdModeToSamePeriodMode(effectiveMode);
      values = valuesForYtdSamePeriodRecord(record, location, ytdMode);
      if (ytdMode === MODE_VS_GDP || effectiveMode === MODE_YTD_VS_GDP) {
        formatMode = MODE_VS_GDP;
        formatRecord = { base_unit: ABS_UNIT_PERCENT, base_currency: "" };
      } else if (effectiveMode === MODE_YTD_YOY) {
        formatMode = MODE_ANNUAL;
      }
    } else if (!modeOwnsLookback) {
      values = buildValuesForAsOfComparison(
        row,
        record,
        location,
        effectiveMode,
        isComponentChild
      );
      if (
        effectiveMode === MODE_VS_GDP ||
        effectiveMode === MODE_YTD_VS_GDP
      ) {
        formatMode = MODE_VS_GDP;
        formatRecord = { base_unit: ABS_UNIT_PERCENT, base_currency: "" };
      } else if (
        isComponentChild &&
        isComponentShareOrContributionMode(effectiveMode)
      ) {
        formatMode = MODE_RAW;
        formatRecord = isRelMode(effectiveMode)
          ? { base_unit: ABS_UNIT_PERCENT, base_currency: "" }
          : { base_unit: ABS_UNIT_PP, base_currency: "" };
      }
    } else if (effectiveMode === MODE_VS_GDP) {
      const vsGdpSeries = getVsGdpTimeSeries(record, location);
      values = valuesForMode(vsGdpSeries, record.frequency, MODE_VS_GDP);
      formatMode = MODE_VS_GDP;
      formatRecord = { base_unit: ABS_UNIT_PERCENT, base_currency: "" };
    } else if (
      isComponentChild &&
      isComponentShareOrContributionMode(effectiveMode)
    ) {
      const resolved = buildComponentShareOrContributionValues(
        row,
        record,
        location,
        effectiveMode
      );
      values = resolved.values;
      formatMode = resolved.formatMode;
      formatRecord = resolved.formatRecord || formatRecord;
    } else if (isComponentChild) {
      // Raw / MoM / QoQ / QoQy / YoY on the component's own outstanding series.
      const rawSeries = getComponentRawTimeSeries(record);
      values = valuesForMode(rawSeries, record.frequency, effectiveMode);
    } else {
      values = valuesForMode(
        record.time_series,
        record.frequency,
        effectiveMode
      );
    }

    const currEmpty = values.current == null;
    const prevEmpty = values.previous == null;
    const chgEmpty = values.change == null;
    const sharedMagnitude =
      formatMode === MODE_RAW
        ? getSharedAmountMagnitude(
          values,
          (formatRecord && formatRecord.base_unit) || ""
        )
        : null;

    setCellText(
      currCell,
      currEmpty
        ? "—"
        : formatCellValue(
          values.current,
          formatMode,
          formatRecord,
          sharedMagnitude
        ),
      currEmpty
    );
    setCellText(
      prevCell,
      prevEmpty
        ? "—"
        : formatCellValue(
          values.previous,
          formatMode,
          formatRecord,
          sharedMagnitude
        ),
      prevEmpty
    );
    setChangeCell(
      chgCell,
      chgEmpty
        ? "—"
        : formatCellValue(
          values.change,
          formatMode,
          formatRecord,
          sharedMagnitude
        ),
      values.change,
      chgEmpty
    );
    if (periodCell) {
      const empty = !values.period;
      setCellText(periodCell, values.period || "—", empty);
    }
  });
}

const SOURCE_LABEL_BY_CODE = {
  INSEE: "INSEE (National Institute of Statistics and Economic Studies)",
  EUROSTAT: "Eurostat (Statistical Office of the European Union)",
  FRED: "FRED (Federal Reserve Economic Data)",
  UNIV_MICHIGAN: "University of Michigan",
  JP_CABINET_OFFICE: "CAO (Japan Cabinet Office)",
  STAT_OF_JP: "e-Stat (Statistics of Japan)",
  MLIT: "MLIT (Ministry of Land, Infrastructure, Transport and Tourism)",
  METI: "METI (Ministry of Economy, Trade and Industry)",
  BOJ: "BOJ (Bank of Japan)",
  MOF: "MOF (Ministry of Finance, Japan)",
  ECB: "ECB (European Central Bank)",
  IMF: "IMF (International Monetary Fund)",
  OECD: "OECD (Organisation for Economic Co-operation and Development)",
  BEA: "BEA (Bureau of Economic Analysis)",
  BANQUE_DE_FRANCE: "BdF (Banque de France)",
  CONFERENCE_BOARD: "Conference Board",
  ISM: "ISM (Institute for Supply Management)",
  NAHB: "NAHB (National Association of Home Builders)",
  CENSUS: "Census (US Census Bureau)",
  TRADING_ECONOMICS: "Trading Economics",
};

function listEconomicRecapRecords() {
  /** Flatten every indicator entry in the active recap sections. */
  const recapRecords = [];
  for (const categoryGroup of economicRecapSections || []) {
    for (const subcategoryGroup of categoryGroup.subcategories || []) {
      for (const entry of subcategoryGroup.entries || []) {
        recapRecords.push(entry);
      }
    }
  }
  return recapRecords;
}

function extractSourceDocsUrl(rawSourceUrl) {
  /** First http(s) segment in a 'source_url' (derived or plain). */
  return (
    (rawSourceUrl || "")
      .split("||")
      .map((part) => part.trim())
      .find((part) => /^https?:\/\//i.test(part)) || ""
  );
}

function doesInputSeriesMatchRecapRecord(inputSeriesName, record) {
  /**
   * True when a derived-input label names this table row.
   * Labels are usually '{Location} {type}' while 'name' is the type.
   */
  const inputSeriesLabel = (inputSeriesName || "").trim();
  if (!inputSeriesLabel) {
    return false;
  }
  if (
    record.display_name === inputSeriesLabel ||
    record.name === inputSeriesLabel
  ) {
    return true;
  }
  if (record.name && inputSeriesLabel.endsWith(` ${record.name}`)) {
    return true;
  }
  if (
    record.display_name &&
    inputSeriesLabel.endsWith(` ${record.display_name}`)
  ) {
    return true;
  }
  return false;
}

function doesDerivedNeedOwnSourceLink(inputSeriesPart) {
  /**
   * Own derivation stays a plain label when any listed input is already a
   * clickable Source row in this table. Link only when none of those inputs
   * are present with a docs URL (e.g. Palma feeds that are not table lines).
   */
  const inputSeriesNames = (inputSeriesPart || "")
    .split(";")
    .map((part) => part.trim())
    .filter(Boolean);
  if (inputSeriesNames.length === 0) {
    return true;
  }
  const recapRecords = listEconomicRecapRecords();
  const hasLinkedInputInTable = inputSeriesNames.some((inputSeriesName) => {
    const matchedRecord = recapRecords.find((record) =>
      doesInputSeriesMatchRecapRecord(inputSeriesName, record)
    );
    return Boolean(
      matchedRecord && extractSourceDocsUrl(matchedRecord.source_url)
    );
  });
  return !hasLinkedInputInTable;
}

function formatRecapSourceDisplay(record) {
  /**
   * Source column label + docs URL. Derived 'source_url' is
   * 'Agency[, Agency] || Input indicator[; …][ || https://…]'.
   */
  const sourceAgencyLabel =
    SOURCE_LABEL_BY_CODE[record.source] || record.source || "—";
  const rawSourceUrl = (record.source_url || "").trim();
  if (record.measure_type === "DERIVED" && rawSourceUrl.includes("||")) {
    const derivedSourceParts = rawSourceUrl
      .split("||")
      .map((part) => part.trim())
      .filter(Boolean);
    // Agency list is first; optional input list; docs URL is any https part.
    const agenciesLabel = derivedSourceParts[0] || sourceAgencyLabel;
    const inputSeriesPart =
      derivedSourceParts.find(
        (part) => part !== agenciesLabel && !/^https?:\/\//i.test(part)
      ) || "";
    const docsUrl = extractSourceDocsUrl(rawSourceUrl);
    const shouldLinkOwnDerivation =
      Boolean(docsUrl) && doesDerivedNeedOwnSourceLink(inputSeriesPart);
    return {
      label: `Own derivation (${agenciesLabel})`,
      url: shouldLinkOwnDerivation ? docsUrl : "",
    };
  }
  // Non-derived series usually store a single docs URL in source_url.
  return {
    label: sourceAgencyLabel,
    url: extractSourceDocsUrl(rawSourceUrl),
  };
}

function isUnwiredLocationStubRecord(record) {
  /**
   * True when this location has no seeded series on the line (aligned
   * placeholder cell with empty values and no docs URL).
   */
  return Boolean(
    record &&
      !(record.source_url || "").trim() &&
      record.current == null &&
      record.previous == null &&
      record.period == null &&
      !(record.time_series && record.time_series.length)
  );
}

function getIndicatorBubbleRecord(row) {
  /** Resolve the active location's recap record for this indicator row. */
  const indicatorName = row.dataset.indicatorName;
  const category = row.dataset.category;
  // Single-region table: locationsJSON has exactly the selected region.
  const location = economicRecapLocations[0];
  return findRecord(indicatorName, category, location);
}

function fillSourceCell(row) {
  /** Fill the Source column with a clickable agency label when a docs URL exists. */
  const sourceCell = row.querySelector(".source-cell");
  if (!sourceCell) {
    return;
  }
  const record = getIndicatorBubbleRecord(row);
  if (!record || isUnwiredLocationStubRecord(record)) {
    sourceCell.textContent = "—";
    return;
  }
  const sourceDisplay = formatRecapSourceDisplay(record);
  if (sourceDisplay.url) {
    const sourceLink = document.createElement("a");
    sourceLink.className = "source-link";
    sourceLink.href = sourceDisplay.url;
    sourceLink.target = "_blank";
    sourceLink.rel = "noopener noreferrer";
    sourceLink.textContent = sourceDisplay.label;
    sourceLink.title = sourceDisplay.url;
    sourceCell.replaceChildren(sourceLink);
    return;
  }
  sourceCell.textContent = sourceDisplay.label;
}

function hideIndicatorInfoBubble() {
  /** Clear the methodology hover bubble. */
  activeIndicatorInfoBubbleRow = null;
  if (!indicatorInfoBubble) {
    return;
  }
  indicatorInfoBubble.hidden = true;
  indicatorInfoBubble.setAttribute("aria-hidden", "true");
  indicatorInfoBubble.innerHTML = "";
}

function isNameCellTarget(eventTarget) {
  /** True when the event is over the indicator Name cell (bubble hover target). */
  return Boolean(
    eventTarget &&
      eventTarget.closest &&
      eventTarget.closest(".name-cell")
  );
}

function wireIndicatorRowModeSelect(row) {
  if (row.dataset.modeWired === "true") {
    return;
  }
  row.dataset.modeWired = "true";
  fillSourceCell(row);
  const select = row.querySelector(".recap-mode-select");
  if (!select) {
    // Fixed Raw lines (Output Gap, Estimated Annual GDP Growth) and other rows without a mode control.
    updateRow(row, MODE_RAW);
    return;
  }
  const defaultMode = row.dataset.defaultMode || MODE_RAW;
  const optionValues = Array.from(select.options).map((option) => option.value);
  const initialMode = optionValues.includes(defaultMode)
    ? defaultMode
    : optionValues[0] || MODE_RAW;
  select.value = initialMode;
  updateRow(row, initialMode);
  select.addEventListener("change", () => {
    updateRow(row, select.value);
    if (
      typeof activeIndicatorInfoBubbleRow !== "undefined" &&
      activeIndicatorInfoBubbleRow === row &&
      indicatorInfoBubble
    ) {
      const record = getIndicatorBubbleRecord(row);
      if (record) {
        indicatorInfoBubble.innerHTML = buildIndicatorInfoBubbleHtml(
          record,
          row
        );
      }
    }
  });
}

function refreshAllIndicatorRows() {
  document.querySelectorAll(".indicator-row").forEach((row) => {
    const select = row.querySelector(".recap-mode-select");
    const fixedMode = getFixedDisplayModeForIndicatorName(
      row.dataset.indicatorName
    );
    const mode =
      fixedMode ||
      (select && select.value) ||
      row.dataset.defaultMode ||
      MODE_RAW;
    updateRow(row, mode);
  });
}

document.querySelectorAll(".indicator-row").forEach((row) => {
  wireIndicatorRowModeSelect(row);
});


function findNominalGdpRecord(location) {
  return economicRecapNominalGdp.find((item) => item.location === location);
}

function alignTimeSeriesByPeriod(parentSeries, childSeries) {
  // Usage of Map: keys are ISO period dates.
  const childByPeriod = new Map(
    (childSeries || []).map((point) => [point.period_date, point])
  );
  const aligned = [];
  for (const parentPoint of parentSeries || []) {
    const childPoint = childByPeriod.get(parentPoint.period_date);
    if (!childPoint) {
      continue;
    }
    aligned.push({
      period: parentPoint.period,
      period_date: parentPoint.period_date,
      parentValue: parentPoint.value,
      childValue: childPoint.value,
    });
  }
  return aligned;
}

function buildShareTimeSeries(parentSeries, childSeries) {
  return alignTimeSeriesByPeriod(parentSeries, childSeries)
    .map((point) => {
      if (point.parentValue === 0) {
        return null;
      }
      return {
        period: point.period,
        period_date: point.period_date,
        value: (point.childValue / point.parentValue) * 100,
      };
    })
    .filter(Boolean);
}

function buildContributionTimeSeries(parentSeries, childSeries, lookbackMonths = 1) {
  /**
   * Contribution of the child's change over the calendar lookback to the
   * parent's prior level: (child_t − child_{t−lookback}) / |parent_{t−lookback}| × 100.
   * Aligned series are chronological (oldest first).
   */
  const aligned = alignTimeSeriesByPeriod(parentSeries, childSeries);
  const alignedByPeriodDate = new Map(
    aligned.map((point) => [point.period_date, point])
  );
  const contributionSeries = [];
  for (const current of aligned) {
    const lookbackPeriodDate = shiftPeriodDateMonths(
      current.period_date,
      lookbackMonths
    );
    if (!lookbackPeriodDate) {
      continue;
    }
    const previous = alignedByPeriodDate.get(lookbackPeriodDate);
    if (!previous || previous.parentValue === 0) {
      continue;
    }
    contributionSeries.push({
      period: current.period,
      period_date: current.period_date,
      value:
        ((current.childValue - previous.childValue) /
          Math.abs(previous.parentValue)) *
        100,
    });
  }
  return contributionSeries;
}

function findRowspanCell(fromRow, cellSelector) {
  let row = fromRow;
  while (row) {
    const cell = row.querySelector(cellSelector);
    if (cell) {
      return cell;
    }
    row = row.previousElementSibling;
  }
  return null;
}

function adjustCategorySubcategoryRowspans(parentRow, delta) {
  if (!delta) {
    return;
  }
  const categoryCell = findRowspanCell(parentRow, "td.category-cell");
  const subcategoryCell = findRowspanCell(parentRow, "td.subcategory-cell");
  if (categoryCell) {
    categoryCell.rowSpan = Math.max(1, categoryCell.rowSpan + delta);
  }
  if (subcategoryCell) {
    subcategoryCell.rowSpan = Math.max(1, subcategoryCell.rowSpan + delta);
  }
}

function listDirectExpandableChildRows(parentName) {
  /**
   * COMPONENT and RELATED children both nest under the parent toggle.
   * Only COMPONENT participates in Rel / Contr share math elsewhere.
   */
  return Array.from(document.querySelectorAll(".indicator-row")).filter(
    (row) => {
      if ((row.dataset.parentSeriesLabel || "") !== parentName) {
        return false;
      }
      const expansionRelation = row.dataset.expansionRelation || "";
      return (
        expansionRelation === "COMPONENT" || expansionRelation === "RELATED"
      );
    }
  );
}

function applyExpandDepthToChildRows() {
  /**
   * Indent depth follows the parent chain (Real GDP → Net Exports → Exports).
   */
  // Usage of Map: keys are indicator line names; values are table rows.
  const rowByName = new Map();
  Array.from(document.querySelectorAll(".indicator-row")).forEach((row) => {
    rowByName.set(row.dataset.indicatorName || "", row);
  });

  function depthForRow(row) {
    const parentSeriesLabel = row.dataset.parentSeriesLabel || "";
    if (!parentSeriesLabel) {
      return 0;
    }
    const parentRow = rowByName.get(parentSeriesLabel);
    if (!parentRow) {
      return 1;
    }
    return 1 + depthForRow(parentRow);
  }

  rowByName.forEach((row) => {
    const expandDepth = depthForRow(row);
    if (expandDepth <= 0) {
      return;
    }
    row.dataset.expandDepth = String(expandDepth);
    row.style.setProperty("--expand-depth", String(expandDepth));
  });
}

function countVisibleDescendantComponentRows(parentRow) {
  /**
   * When collapsing a parent, also hide already-expanded nested children and
   * count every row that leaves the visible table.
   */
  const parentName = parentRow.dataset.indicatorName || "";
  const directChildren = listDirectExpandableChildRows(parentName);
  let hiddenCount = 0;
  directChildren.forEach((childRow) => {
    if (!childRow.classList.contains("is-collapsed")) {
      hiddenCount += 1;
    }
    const nestedToggle = childRow.querySelector(".expand-toggle");
    if (
      nestedToggle &&
      nestedToggle.getAttribute("aria-expanded") === "true"
    ) {
      hiddenCount += countVisibleDescendantComponentRows(childRow);
      nestedToggle.setAttribute("aria-expanded", "false");
      nestedToggle.textContent = "+";
      childRow.classList.remove("is-expanded");
    }
    childRow.classList.add("is-collapsed");
  });
  return hiddenCount;
}

function wireExpandableIndicatorRows() {
  applyExpandDepthToChildRows();
  const rows = Array.from(document.querySelectorAll(".indicator-row"));

  rows.forEach((row) => {
    const indicatorName = row.dataset.indicatorName || "";
    const directChildren = listDirectExpandableChildRows(indicatorName);
    const toggle = row.querySelector(".expand-toggle");
    if (!toggle) {
      return;
    }
    if (directChildren.length === 0) {
      toggle.hidden = true;
      return;
    }
    toggle.hidden = false;
    toggle.addEventListener("click", (event) => {
      event.stopPropagation();
      const expanded = toggle.getAttribute("aria-expanded") === "true";
      const nextExpanded = !expanded;
      toggle.setAttribute("aria-expanded", nextExpanded ? "true" : "false");
      toggle.textContent = nextExpanded ? "−" : "+";
      row.classList.toggle("is-expanded", nextExpanded);

      let rowspanDelta = 0;
      if (!nextExpanded) {
        rowspanDelta -= countVisibleDescendantComponentRows(row);
      } else {
        directChildren.forEach((childRow) => {
          childRow.classList.remove("is-collapsed");
          wireIndicatorRowModeSelect(childRow);
          const childSelect = childRow.querySelector(".recap-mode-select");
          updateRow(
            childRow,
            childSelect ? childSelect.value : MODE_RAW
          );
          rowspanDelta += 1;
        });
      }

      adjustCategorySubcategoryRowspans(row, rowspanDelta);
      refreshCategorySeparatorRows();
    });
  });
}

function findRowspanLabelCell(startRow, cellSelector) {
  // Walk upward until the rowspan category/subcategory label cell is found.
  let row = startRow;
  while (row) {
    const labelCell = row.querySelector(cellSelector);
    if (labelCell) {
      return labelCell;
    }
    row = row.previousElementSibling;
  }
  return null;
}

function refreshCategorySeparatorRows() {
  /**
   * Dark-blue category borders sit on the last visible row per category and on
   * the rowspan category/subcategory cells that close that same vertical edge.
   */
  const tbody = document.querySelector(".economic-table-scroll tbody");
  if (!tbody) {
    return;
  }
  const rows = Array.from(tbody.querySelectorAll("tr.indicator-row"));
  rows.forEach((row) => {
    row.classList.remove("category-last-row", "subcategory-last-row");
  });
  tbody
    .querySelectorAll(".category-closing-cell, .subcategory-closing-cell")
    .forEach((cell) => {
      cell.classList.remove(
        "category-closing-cell",
        "subcategory-closing-cell"
      );
    });

  // Usage of Map: keys are category codes; values are visible rows in DOM order.
  const visibleRowsByCategory = new Map();
  // Usage of Map: keys are `${category}::${subcategory}`; values are visible rows.
  const visibleRowsBySubcategory = new Map();
  rows.forEach((row) => {
    if (row.classList.contains("is-collapsed")) {
      return;
    }
    if (row.style.display === "none") {
      return;
    }
    const category = row.dataset.category || "";
    const subcategory = row.dataset.subcategory || "";
    if (!visibleRowsByCategory.has(category)) {
      visibleRowsByCategory.set(category, []);
    }
    visibleRowsByCategory.get(category).push(row);
    const subcategoryKey = `${category}::${subcategory}`;
    if (!visibleRowsBySubcategory.has(subcategoryKey)) {
      visibleRowsBySubcategory.set(subcategoryKey, []);
    }
    visibleRowsBySubcategory.get(subcategoryKey).push(row);
  });

  visibleRowsBySubcategory.forEach((subcategoryRows) => {
    // The series is DOM order, so the last entry is the bottom row of the block.
    const lastSubcategoryRow = subcategoryRows[subcategoryRows.length - 1];
    lastSubcategoryRow.classList.add("subcategory-last-row");
    const subcategoryCell = findRowspanLabelCell(
      lastSubcategoryRow,
      ".subcategory-cell"
    );
    if (subcategoryCell) {
      subcategoryCell.classList.add("subcategory-closing-cell");
    }
  });
  visibleRowsByCategory.forEach((categoryRows) => {
    // The series is DOM order, so the last entry closes the category.
    const lastCategoryRow = categoryRows[categoryRows.length - 1];
    lastCategoryRow.classList.remove("subcategory-last-row");
    lastCategoryRow.classList.add("category-last-row");
    const categoryCell = findRowspanLabelCell(lastCategoryRow, ".category-cell");
    if (categoryCell) {
      categoryCell.classList.add("category-closing-cell");
    }
    const subcategoryCell = findRowspanLabelCell(
      lastCategoryRow,
      ".subcategory-cell"
    );
    if (subcategoryCell) {
      subcategoryCell.classList.remove("subcategory-closing-cell");
      subcategoryCell.classList.add("category-closing-cell");
    }
  });
}

wireExpandableIndicatorRows();
refreshCategorySeparatorRows();
