
function escapeBubbleText(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function formatPriceBasisPhrase(priceBasis) {
  if (priceBasis === "REAL") {
    return "real";
  }
  if (priceBasis === "NOMINAL") {
    return "nominal";
  }
  return "";
}

function formatGdpShareUnitLabel(priceBasis) {
  const basisPhrase = formatPriceBasisPhrase(priceBasis);
  if (basisPhrase) {
    return `Percent of ${basisPhrase} GDP`;
  }
  return "Percent of GDP";
}

function formatBubbleUnit(record, mode, comparisonParentName) {
  if (isRelMode(mode)) {
    if (comparisonParentName === "Real GDP") {
      return "Percent of real GDP";
    }
    if (comparisonParentName === "Nominal GDP") {
      return "Percent of nominal GDP";
    }
    return "Percent of parent";
  }
  if (isContrMode(mode)) {
    return "Percentage points (pp)";
  }
  if (mode === MODE_VS_GDP || mode === MODE_YTD_VS_GDP) {
    return formatGdpShareUnitLabel(record && record.price_basis);
  }
  if (
    mode === MODE_MONTH ||
    mode === MODE_QUARTER ||
    mode === MODE_ANNUALIZED_QUARTER ||
    mode === MODE_ANNUAL ||
    mode === MODE_YTD_YOY
  ) {
    return "Percent";
  }
  const unit = (record && record.base_unit) || "";
  const currency = (record && record.base_currency) || "";
  const baseYear = record && record.base_year;
  if (unit === ABS_UNIT_INDEX) {
    return baseYear != null ? `Index (base year ${baseYear})` : "Index";
  }
  if (unit === ABS_UNIT_PERCENT) {
    const typeName = (record && (record.display_name || record.name)) || "";
    if (/of GDP/i.test(typeName) || /% of GDP/i.test(typeName)) {
      return formatGdpShareUnitLabel(record && record.price_basis);
    }
    return "Percent";
  }
  if (["K", "M", "B"].includes(unit)) {
    const magnitudeLabel =
      unit === "K" ? "Thousands" : unit === "M" ? "Millions" : "Billions";
    const amountLabel = currency
      ? `${magnitudeLabel} ${currency}`
      : magnitudeLabel;
    const basisPhrase = formatPriceBasisPhrase(record && record.price_basis);
    return basisPhrase ? `${amountLabel} (${basisPhrase})` : amountLabel;
  }
  return "—";
}

const MEASURE_TYPE_LABEL_BY_CODE = {
  FLOW: "Flow",
  STOCK: "Stock",
  RATE: "Rate",
  INDEX: "Index",
  RATIO: "Ratio",
  DERIVED: "Derived",
};

const FLOW_INTERVAL_LABEL_BY_FREQUENCY = {
  MONTHLY: "monthly",
  QUARTERLY: "quarterly",
  ANNUAL: "annual",
};

function formatMeasureTypeLabel(
  measureType,
  frequency,
  isAnnualized,
  priceBasis,
  isSeasonallyAdjusted
) {
  if (!measureType) {
    return "—";
  }
  const baseLabel = MEASURE_TYPE_LABEL_BY_CODE[measureType] || measureType;
  const basisPhrase = formatPriceBasisPhrase(priceBasis);
  const qualifiers = [];
  // Flows, rates, and derived series carry the publication interval; US / JP
  // raw amounts that are SAAR / annualized get that called out too. Nominal /
  // real comes from price_basis when the indicator type has one. Infra-annual
  // series also say whether the print is seasonally adjusted.
  if (
    measureType === "FLOW" ||
    measureType === "RATE" ||
    measureType === "DERIVED"
  ) {
    const flowInterval = FLOW_INTERVAL_LABEL_BY_FREQUENCY[frequency || ""];
    if (flowInterval) {
      qualifiers.push(flowInterval);
    }
    if (frequency === "MONTHLY" || frequency === "QUARTERLY") {
      qualifiers.push(
        isSeasonallyAdjusted
          ? "seasonally adjusted"
          : "not seasonally adjusted"
      );
    }
  }
  if (isAnnualized) {
    qualifiers.push("annualized");
  }
  if (basisPhrase) {
    qualifiers.push(basisPhrase);
  }
  if (!qualifiers.length) {
    return baseLabel;
  }
  return `${baseLabel} (${qualifiers.join(", ")})`;
}

function buildIndicatorInfoBubbleHtml(record, row) {
  const select = row && row.querySelector(".recap-mode-select");
  const fixedMode = row
    ? getFixedDisplayModeForIndicatorName(row.dataset.indicatorName)
    : null;
  const mode = fixedMode || (select ? select.value : MODE_RAW);
  const isComponentChild =
    row && (row.dataset.expansionRelation || "") === "COMPONENT";
  const comparisonParentName =
    isComponentChild && fixedMode !== MODE_RAW
      ? getComparisonParentName(row)
      : "";
  const baseTitle = record.display_name || record.name || "Indicator";
  const titlePlain = isComponentChild
    ? buildDisplayName(baseTitle, mode, [record], comparisonParentName)
    : baseTitle;
  const title = escapeBubbleText(titlePlain);
  // Unwired location stubs keep the row with — cells and no source URL.
  if (isUnwiredLocationStubRecord(record)) {
    return `
    <p class="bubble-title">${title}</p>
    <p class="bubble-meta">No data</p>
  `;
  }
  const frequency = escapeBubbleText(record.frequency || "—");
  const measureTypeLabel = escapeBubbleText(
    formatMeasureTypeLabel(
      record.measure_type,
      record.frequency,
      Boolean(record.is_annualized),
      record.price_basis || "",
      record.is_seasonally_adjusted !== false
    )
  );
  const unitLabel = escapeBubbleText(
    formatBubbleUnit(record, mode, comparisonParentName)
  );
  const description = escapeBubbleText((record.description || "").trim());
  const descriptionBlock = description
    ? `<p class="bubble-meta bubble-description">${description.replace(
      /\n/g,
      "<br>"
    )}</p>`
    : "";
  // Source / Series / URL live in the table Source column, not the bubble.
  return `
    <p class="bubble-title">${title}</p>
    ${descriptionBlock}
    <dl class="bubble-meta"><dt>Type</dt><dd>${measureTypeLabel}</dd></dl>
    <dl class="bubble-meta"><dt>Unit</dt><dd>${unitLabel}</dd></dl>
    <dl class="bubble-meta"><dt>Frequency</dt><dd>${frequency}</dd></dl>
  `;
}

function positionIndicatorInfoBubble(bubble, event) {
  const offset = 14;
  const bubbleWidth = bubble.offsetWidth;
  const bubbleHeight = bubble.offsetHeight;
  let left = event.clientX + offset;
  let top = event.clientY + offset;
  if (left + bubbleWidth > window.innerWidth - 8) {
    left = event.clientX - bubbleWidth - offset;
  }
  if (top + bubbleHeight > window.innerHeight - 8) {
    top = event.clientY - bubbleHeight - offset;
  }
  bubble.style.left = `${Math.max(8, left)}px`;
  bubble.style.top = `${Math.max(8, top)}px`;
}

