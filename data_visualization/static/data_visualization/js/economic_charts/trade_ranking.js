
function getTradeRankingState(panel) {
  return {
    asOfYear: panel.as_of_year,
    flow: panel.flow,
    breakdown: panel.breakdown,
    productCode: panel.product_code || "",
    partnerCode: panel.partner_code || "",
    lineTopN: panel.line_top_n || 5,
    barTopN: panel.top_n,
  };
}

function isTradeCrossView(state) {
  return (
    (state.breakdown === "PARTNER" && Boolean(state.productCode)) ||
    (state.breakdown === "PRODUCT" && Boolean(state.partnerCode))
  );
}

function applyTradeBarDrilldown(state, bar) {
  const itemCode = bar && bar.item_code;
  if (!itemCode) {
    return false;
  }
  if (isTradeCrossView(state)) {
    // Second click: clear the cross filter and return to the ranking we drilled from.
    if (state.breakdown === "PARTNER" && state.productCode) {
      state.breakdown = "PRODUCT";
      state.productCode = "";
      state.partnerCode = "";
      return true;
    }
    if (state.breakdown === "PRODUCT" && state.partnerCode) {
      state.breakdown = "PARTNER";
      state.productCode = "";
      state.partnerCode = "";
      return true;
    }
  }
  if (state.breakdown === "PARTNER") {
    // Partner ranking → products for the clicked partner.
    state.breakdown = "PRODUCT";
    state.partnerCode = itemCode;
    state.productCode = "";
    return true;
  }
  // Product ranking → partners for the clicked product.
  state.breakdown = "PARTNER";
  state.productCode = itemCode;
  state.partnerCode = "";
  return true;
}

function buildTradeCrossBars(cells, state, topN) {
  if (state.breakdown === "PARTNER" && state.productCode) {
    return cells
      .filter(
        (observation) =>
          observation.year === state.asOfYear &&
          observation.flow === state.flow &&
          observation.product_code === state.productCode &&
          observation.rank <= topN
      )
      .sort((left, right) => left.rank - right.rank)
      .map((observation) => ({
        item_code: observation.partner_code,
        item_label: observation.partner_label,
        rank: observation.rank,
        trade_value: observation.trade_value,
      }));
  }
  if (state.breakdown === "PRODUCT" && state.partnerCode) {
    return cells
      .filter(
        (observation) =>
          observation.year === state.asOfYear &&
          observation.flow === state.flow &&
          observation.partner_code === state.partnerCode
      )
      .sort((left, right) => right.trade_value - left.trade_value)
      .slice(0, topN)
      .map((observation, index) => ({
        item_code: observation.product_code,
        item_label: observation.product_label,
        rank: index + 1,
        trade_value: observation.trade_value,
      }));
  }
  return null;
}

function buildTradeAggregatedCellBars(cells, state) {
  const matching = cells.filter(
    (observation) =>
      observation.year === state.asOfYear && observation.flow === state.flow
  );
  if (state.breakdown === "PRODUCT") {
    const totalsByProduct = {};
    matching.forEach((observation) => {
      const previous = totalsByProduct[observation.product_code] || {
        item_label: observation.product_label,
        trade_value: 0,
      };
      totalsByProduct[observation.product_code] = {
        item_label: previous.item_label,
        trade_value: previous.trade_value + observation.trade_value,
      };
    });
    return Object.entries(totalsByProduct)
      .map(([itemCode, total]) => ({
        item_code: itemCode,
        item_label: total.item_label,
        trade_value: total.trade_value,
      }))
      .sort((left, right) => right.trade_value - left.trade_value)
      .slice(0, state.barTopN)
      .map((item, index) => ({ ...item, rank: index + 1 }));
  }
  const totalsByPartner = {};
  matching.forEach((observation) => {
    const previous = totalsByPartner[observation.partner_code] || {
      item_label: observation.partner_label,
      trade_value: 0,
    };
    totalsByPartner[observation.partner_code] = {
      item_label: previous.item_label,
      trade_value: previous.trade_value + observation.trade_value,
    };
  });
  return Object.entries(totalsByPartner)
    .map(([itemCode, total]) => ({
      item_code: itemCode,
      item_label: total.item_label,
      trade_value: total.trade_value,
    }))
    .sort((left, right) => right.trade_value - left.trade_value)
    .slice(0, state.barTopN)
    .map((item, index) => ({ ...item, rank: index + 1 }));
}

function buildTradeBars(panel, state) {
  const cells = panel.cell_observations || [];
  const rankings = panel.ranking_observations || [];
  const crossBars = buildTradeCrossBars(cells, state, state.barTopN);
  if (crossBars !== null) {
    return crossBars;
  }
  if (rankings.length > 0) {
    return rankings
      .filter(
        (observation) =>
          observation.year === state.asOfYear &&
          observation.flow === state.flow &&
          observation.breakdown === state.breakdown &&
          observation.rank <= state.barTopN
      )
      .sort((left, right) => left.rank - right.rank)
      .map((observation) => ({
        item_code: observation.item_code,
        item_label: observation.item_label,
        rank: observation.rank,
        trade_value: observation.trade_value,
      }));
  }
  return buildTradeAggregatedCellBars(cells, state);
}

function buildTradeLineDataFromCells(panel, state, topCodes, labelByCode) {
  const totalsByYearAndCode = {};
  (panel.cell_observations || []).forEach((observation) => {
    if (observation.flow !== state.flow) {
      return;
    }
    let itemCode;
    if (state.breakdown === "PRODUCT") {
      if (state.partnerCode && observation.partner_code !== state.partnerCode) {
        return;
      }
      itemCode = observation.product_code;
    } else if (state.productCode) {
      if (observation.product_code !== state.productCode) {
        return;
      }
      itemCode = observation.partner_code;
    } else {
      itemCode = observation.partner_code;
    }
    if (!topCodes.has(itemCode)) {
      return;
    }
    const key = `${observation.year}::${itemCode}`;
    totalsByYearAndCode[key] =
      (totalsByYearAndCode[key] || 0) + observation.trade_value;
  });
  return Object.entries(totalsByYearAndCode).map(([key, tradeValue]) => {
    const [yearText, itemCode] = key.split("::");
    return {
      period: yearText,
      data_value: tradeValue,
      indicator_name: labelByCode[itemCode] || itemCode,
      unit_label: panel.value_axis_label,
    };
  });
}

function buildTradeLineData(panel, state) {
  const latestYear = Math.max(...(panel.available_years || [state.asOfYear]));
  const latestState = { ...state, asOfYear: latestYear, barTopN: state.lineTopN };
  const topBars = buildTradeBars(panel, latestState);
  const topCodes = new Set(topBars.map((bar) => bar.item_code));
  const labelByCode = {};
  topBars.forEach((bar) => {
    labelByCode[bar.item_code] = bar.item_label;
  });
  const cells = panel.cell_observations || [];
  const rankings = panel.ranking_observations || [];
  let lineData = [];
  if (state.breakdown === "PARTNER" && state.productCode) {
    cells.forEach((observation) => {
      if (
        observation.flow !== state.flow ||
        observation.product_code !== state.productCode ||
        !topCodes.has(observation.partner_code)
      ) {
        return;
      }
      lineData.push({
        period: String(observation.year),
        data_value: observation.trade_value,
        indicator_name: observation.partner_label,
        unit_label: panel.value_axis_label,
      });
    });
  } else if (state.breakdown === "PRODUCT" && state.partnerCode) {
    cells.forEach((observation) => {
      if (
        observation.flow !== state.flow ||
        observation.partner_code !== state.partnerCode ||
        !topCodes.has(observation.product_code)
      ) {
        return;
      }
      lineData.push({
        period: String(observation.year),
        data_value: observation.trade_value,
        indicator_name: observation.product_label,
        unit_label: panel.value_axis_label,
      });
    });
  } else if (rankings.length > 0) {
    rankings.forEach((observation) => {
      if (
        observation.flow !== state.flow ||
        observation.breakdown !== state.breakdown ||
        !topCodes.has(observation.item_code)
      ) {
        return;
      }
      lineData.push({
        period: String(observation.year),
        data_value: observation.trade_value,
        indicator_name: observation.item_label,
        unit_label: panel.value_axis_label,
      });
    });
  } else {
    lineData = buildTradeLineDataFromCells(
      panel,
      state,
      topCodes,
      labelByCode
    );
  }
  lineData.sort((left, right) => {
    if (left.period === right.period) {
      return right.indicator_name.localeCompare(left.indicator_name);
    }
    return right.period.localeCompare(left.period);
  });
  return lineData;
}

function buildTradeColorByLabel(bars, lineData) {
  const rankedLabels = bars.map((bar) => bar.item_label);
  lineData.forEach((point) => {
    if (!rankedLabels.includes(point.indicator_name)) {
      rankedLabels.push(point.indicator_name);
    }
  });
  return buildColorByRankedLabel(rankedLabels);
}

function renderTradeRankingBarChart(
  panel,
  canvas,
  bars,
  valueAxisLabel,
  colorByLabel,
  onBarClick
) {
  const slotKey = `trade-bar-${panel.panel_id}`;
  if (chartInstances[slotKey]) {
    chartInstances[slotKey].destroy();
  }
  const fullLabels = bars.map((point) => point.item_label);
  const labels = fullLabels.map((label) =>
    String(label || "").length > 28
      ? `${String(label).slice(0, 27)}…`
      : String(label || "")
  );
  const values = bars.map((point) => point.trade_value);
  const colors = fullLabels.map(
    (itemLabel, index) =>
      (colorByLabel && colorByLabel[itemLabel]) || getChartSeriesColor(index)
  );
  chartInstances[slotKey] = new Chart(canvas.getContext("2d"), {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: panel.title,
          data: values,
          backgroundColor: colors,
          borderColor: colors,
          borderWidth: 1,
        },
      ],
    },
    options: {
      indexAxis: "y",
      onClick(_event, elements) {
        if (!onBarClick || !elements.length) {
          return;
        }
        const bar = bars[elements[0].index];
        if (bar) {
          onBarClick(bar);
        }
      },
      onHover(event, elements) {
        const target = event.native && event.native.target;
        if (target) {
          target.style.cursor = elements.length ? "pointer" : "default";
        }
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            title(tooltipItems) {
              if (!tooltipItems.length) {
                return "";
              }
              return fullLabels[tooltipItems[0].dataIndex] || "";
            },
            label(context) {
              const value = context.parsed.x;
              const formattedValue = Number(value).toLocaleString(undefined, {
                maximumFractionDigits: 1,
              });
              return `${formattedValue} ${valueAxisLabel}`;
            },
          },
        },
      },
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: {
          title: {
            display: true,
            text: valueAxisLabel,
          },
          ticks: {
            callback(value) {
              return Number(value).toLocaleString(undefined, {
                maximumFractionDigits: 1,
              });
            },
          },
        },
        y: {
          ticks: {
            autoSkip: false,
            callback(_value, index) {
              return labels[index] || "";
            },
          },
        },
      },
    },
  });
}

function renderTradeRankingLineChart(panel, canvas, lineData, colorByLabel) {
  const slotKey = `trade-line-${panel.panel_id}`;
  if (chartInstances[slotKey]) {
    chartInstances[slotKey].destroy();
  }
  if (!lineData.length) {
    return;
  }
  const chartData = createEconomicChart(
    panel.category,
    "Trend",
    lineData,
    colorByLabel
  );
  chartInstances[slotKey] = new Chart(canvas.getContext("2d"), {
    type: "line",
    data: chartData,
    options: {
      interaction: { ...NEAREST_POINT_HOVER },
      plugins: {
        legend: {
          display: false,
        },
        tooltip: getLineChartTooltipOptions(),
      },
      responsive: true,
      maintainAspectRatio: false,
      scales: {
        x: {
          title: {
            display: true,
            text: "Year",
          },
        },
        y: {
          title: {
            display: true,
            text: panel.value_axis_label || "",
          },
          ticks: {
            callback(value) {
              return Number(value).toLocaleString(undefined, {
                maximumFractionDigits: 1,
              });
            },
          },
        },
      },
    },
  });
}

function fillTradeSelectOptions(select, options, selectedValue) {
  select.innerHTML = "";
  options.forEach((option) => {
    const optionElement = document.createElement("option");
    optionElement.value = option.value;
    optionElement.textContent = option.label;
    if (option.value === selectedValue) {
      optionElement.selected = true;
    }
    select.appendChild(optionElement);
  });
  select.value = selectedValue;
}

function appendTradeSelectControl(controls, labelText, options, selectedValue, onChange) {
  const selectId = `trade-select-${controls.childElementCount}-${Math.random()
    .toString(36)
    .slice(2, 8)}`;
  const label = document.createElement("label");
  label.className = "industry-profitability-control-label";
  label.textContent = labelText;
  label.setAttribute("for", selectId);
  const select = document.createElement("select");
  select.id = selectId;
  select.className = "chart-select";
  fillTradeSelectOptions(select, options, selectedValue);
  select.addEventListener("change", () => onChange(select.value));
  controls.appendChild(label);
  controls.appendChild(select);
  return select;
}

function buildTradeTopControl(panelId, chartKey, topN) {
  return buildIndustryTopControl(panelId, `trade-${chartKey}`, topN);
}

function listTradeYearOptions(panel) {
  return (panel.available_years || []).map((year) => ({
    value: String(year),
    label: String(year),
  }));
}

function listTradeProductFilterOptions(panel) {
  return [{ value: "", label: "All products" }, ...(panel.product_options || [])];
}

function listTradePartnerFilterOptions(panel) {
  return [{ value: "", label: "All partners" }, ...(panel.partner_options || [])];
}

function groupTradePanelsByLocation(panels) {
  const panelsByLocation = {};
  panels.forEach((panel) => {
    const locationKey = panel.location || panel.panel_id;
    if (!panelsByLocation[locationKey]) {
      panelsByLocation[locationKey] = [];
    }
    panelsByLocation[locationKey].push(panel);
  });
  return Object.values(panelsByLocation);
}

function renderTradeRankingCard(locationPanels, sectionGrid) {
  // Prefer energy when both trade types are present for the location.
  const panels = locationPanels.slice().sort((left, right) => {
    if (left.panel === "energy") {
      return -1;
    }
    if (right.panel === "energy") {
      return 1;
    }
    return (left.panel_label || "").localeCompare(right.panel_label || "");
  });
  let panel = panels[0];
  const state = getTradeRankingState(panel);
  const cardPanelId = `trade-${String(panel.location || "unknown").toLowerCase()}`;
  const card = document.createElement("div");
  card.className = "chart-card industry-profitability-card";
  const header = document.createElement("div");
  header.className = "chart-header";
  const cardTitle = document.createElement("h3");
  cardTitle.textContent = panel.title;
  header.appendChild(cardTitle);
  card.appendChild(header);

  const controls = document.createElement("div");
  controls.className = "industry-profitability-card-controls";
  if (panels.length > 1) {
    appendTradeSelectControl(
      controls,
      "Trade type:",
      panels.map((tradePanel) => ({
        value: tradePanel.panel,
        label: tradePanel.panel_label || tradePanel.panel,
      })),
      panel.panel,
      (value) => {
        const nextPanel = panels.find((tradePanel) => tradePanel.panel === value);
        if (!nextPanel || nextPanel === panel) {
          return;
        }
        panel = nextPanel;
        const nextState = getTradeRankingState(panel);
        state.asOfYear = nextState.asOfYear;
        state.flow = nextState.flow;
        state.breakdown = nextState.breakdown;
        state.productCode = "";
        state.partnerCode = "";
        state.lineTopN = nextState.lineTopN;
        state.barTopN = nextState.barTopN;
        fillTradeSelectOptions(
          yearSelect,
          listTradeYearOptions(panel),
          String(state.asOfYear)
        );
        flowSelect.value = state.flow;
        breakdownSelect.value = state.breakdown;
        fillTradeSelectOptions(
          productSelect,
          listTradeProductFilterOptions(panel),
          state.productCode
        );
        fillTradeSelectOptions(
          partnerSelect,
          listTradePartnerFilterOptions(panel),
          state.partnerCode
        );
        lineTop.topInput.value = String(state.lineTopN);
        barTop.topInput.value = String(state.barTopN);
        refresh();
      }
    );
  }
  const yearSelect = appendTradeSelectControl(
    controls,
    "Year:",
    listTradeYearOptions(panel),
    String(state.asOfYear),
    (value) => {
      state.asOfYear = Number.parseInt(value, 10);
      refresh();
    }
  );
  const flowSelect = appendTradeSelectControl(
    controls,
    "Flow:",
    panel.flow_options || [],
    state.flow,
    (value) => {
      state.flow = value;
      refresh();
    }
  );
  const breakdownSelect = appendTradeSelectControl(
    controls,
    "Breakdown:",
    panel.breakdown_options || [],
    state.breakdown,
    (value) => {
      state.breakdown = value;
      state.productCode = "";
      state.partnerCode = "";
      productSelect.value = "";
      partnerSelect.value = "";
      refresh();
    }
  );
  const productSelect = appendTradeSelectControl(
    controls,
    "Product:",
    listTradeProductFilterOptions(panel),
    state.productCode,
    (value) => {
      state.productCode = value;
      refresh();
    }
  );
  productSelect.classList.add("trade-cross-filter-select");
  const productLabel = productSelect.previousElementSibling;
  const partnerSelect = appendTradeSelectControl(
    controls,
    "Partner:",
    listTradePartnerFilterOptions(panel),
    state.partnerCode,
    (value) => {
      state.partnerCode = value;
      refresh();
    }
  );
  partnerSelect.classList.add("trade-cross-filter-select");
  const partnerLabel = partnerSelect.previousElementSibling;
  card.appendChild(controls);

  const chartsRow = document.createElement("div");
  chartsRow.className = "industry-profitability-charts-row";

  const linePanel = document.createElement("div");
  linePanel.className = "industry-profitability-chart-panel";
  const lineHeader = document.createElement("div");
  lineHeader.className = "industry-profitability-chart-header";
  const lineTitle = document.createElement("h4");
  lineTitle.textContent = "Trend";
  lineHeader.appendChild(lineTitle);
  const lineTop = buildTradeTopControl(cardPanelId, "line", state.lineTopN);
  lineHeader.appendChild(lineTop.controls);
  linePanel.appendChild(lineHeader);
  const lineWrapper = document.createElement("div");
  lineWrapper.className = "chart-wrapper industry-profitability-line-wrapper";
  const lineCanvas = document.createElement("canvas");
  lineCanvas.id = `trade-line-${cardPanelId}`;
  lineWrapper.appendChild(lineCanvas);
  linePanel.appendChild(lineWrapper);
  chartsRow.appendChild(linePanel);

  const barPanel = document.createElement("div");
  barPanel.className = "industry-profitability-chart-panel";
  const barHeader = document.createElement("div");
  barHeader.className = "industry-profitability-chart-header";
  const barTitle = document.createElement("h4");
  barTitle.textContent = "Ranking";
  barHeader.appendChild(barTitle);
  const barTop = buildTradeTopControl(cardPanelId, "bar", state.barTopN);
  barHeader.appendChild(barTop.controls);
  barPanel.appendChild(barHeader);
  const barWrapper = document.createElement("div");
  barWrapper.className = "chart-wrapper industry-profitability-bar-wrapper";
  const barCanvas = document.createElement("canvas");
  barCanvas.id = `trade-bar-${cardPanelId}`;
  barWrapper.appendChild(barCanvas);
  barPanel.appendChild(barWrapper);
  chartsRow.appendChild(barPanel);
  card.appendChild(chartsRow);
  sectionGrid.appendChild(card);

  lineTop.topInput.addEventListener("change", () => {
    state.lineTopN = parsePositiveIntegerInput(
      lineTop.topInput.value,
      state.lineTopN
    );
    lineTop.topInput.value = String(state.lineTopN);
    refresh();
  });
  barTop.topInput.addEventListener("change", () => {
    state.barTopN = parsePositiveIntegerInput(
      barTop.topInput.value,
      state.barTopN
    );
    barTop.topInput.value = String(state.barTopN);
    refresh();
  });

  function refresh() {
    const showProduct = state.breakdown === "PARTNER";
    const showPartner = state.breakdown === "PRODUCT";
    productSelect.style.display = showProduct ? "" : "none";
    if (productLabel) {
      productLabel.style.display = showProduct ? "" : "none";
    }
    partnerSelect.style.display = showPartner ? "" : "none";
    if (partnerLabel) {
      partnerLabel.style.display = showPartner ? "" : "none";
    }
    const breakdownLabel =
      (panel.breakdown_options || []).find(
        (option) => option.value === state.breakdown
      )?.label || state.breakdown;
    const crossCode =
      state.breakdown === "PARTNER"
        ? state.productCode
        : state.partnerCode;
    const titleSuffix = crossCode
      ? `${breakdownLabel} (${crossCode})`
      : breakdownLabel;
    const panelLabel = panel.panel_label || "Trade";
    cardTitle.textContent = `${panel.location} ${panelLabel} — ${titleSuffix}`;
    const bars = buildTradeBars(panel, state);
    const lineData = buildTradeLineData(panel, state);
    const colorByLabel = buildTradeColorByLabel(bars, lineData);
    renderTradeRankingLineChart(panel, lineCanvas, lineData, colorByLabel);
    if (bars.length > 0) {
      renderTradeRankingBarChart(
        panel,
        barCanvas,
        bars,
        panel.value_axis_label,
        colorByLabel,
        (bar) => {
          if (!applyTradeBarDrilldown(state, bar)) {
            return;
          }
          breakdownSelect.value = state.breakdown;
          productSelect.value = state.productCode;
          partnerSelect.value = state.partnerCode;
          refresh();
        }
      );
    }
  }
  refresh();
}

