(() => {
  const pageDataNode = document.getElementById("bond-ownership-data");
  const root = document.getElementById("bond-ownership-root");
  if (!pageDataNode || !root || !pageDataNode.textContent) {
    return;
  }

  const pageData = JSON.parse(pageDataNode.textContent);
  if (!pageData.metrics || !pageData.metrics.length) {
    return;
  }

  const LOCATION_COLORS = {
    US: "#1d4ed8",
    FR: "#c2410c",
    JP: "#059669",
  };

  const METRIC_COLORS = {
    FOREIGN: "#1d4ed8",
    DOMESTIC_CENTRAL_BANK: "#c2410c",
    DOMESTIC_BANKS: "#059669",
    INSURANCE_AND_PENSIONS: "#7c3aed",
  };

  const PIE_COLORS = [
    "#1d4ed8",
    "#ea580c",
    "#059669",
    "#7c3aed",
    "#db2777",
    "#0891b2",
    "#ca8a04",
    "#dc2626",
    "#4f46e5",
    "#16a34a",
    "#d97706",
    "#0e7490",
    "#be185d",
    "#65a30d",
    "#9333ea",
    "#b45309",
    "#0369a1",
    "#e11d48",
    "#15803d",
    "#6d28d9",
    "#f97316",
    "#0f766e",
    "#a21caf",
    "#854d0e",
    "#334155",
  ];

  const PERIOD_1Y = "1y";
  const PERIOD_3Y = "3y";
  const PERIOD_5Y = "5y";
  const PERIOD_10Y = "10y";
  const PERIOD_MAX = "max";
  const PERIOD_YEARS = {
    [PERIOD_1Y]: 1,
    [PERIOD_3Y]: 3,
    [PERIOD_5Y]: 5,
    [PERIOD_10Y]: 10,
  };
  const Y_ZOOM_FULL = "full";
  const Y_ZOOM_FOCUS = "focus";
  const SHARE_TICK_STEP = 5;
  const PIE_LABEL_MIN_SHARE = 5;
  const QUARTER_END_BY_QUARTER = {
    1: [3, 31],
    2: [6, 30],
    3: [9, 30],
    4: [12, 31],
  };

  const defaultMetric =
    pageData.metrics.some((entry) => entry.metric === pageData.default_metric)
      ? pageData.default_metric
      : pageData.metrics[0].metric;
  let selectedBarMetric = defaultMetric;
  let selectedHistoryMetric = defaultMetric;

  let selectedInstrument =
    pageData.instruments && pageData.instruments.length
      ? pageData.instruments[0].instrument_type
      : "ALL";
  let selectedHistoryPeriod = PERIOD_10Y;
  let selectedCountryPeriod = PERIOD_10Y;
  let selectedCountry =
    pageData.pie_groups && pageData.pie_groups.length
      ? pageData.pie_groups[0].location
      : "US";
  let selectedPieYear = null;
  let selectedPieQuarter = null;
  let selectedBarYear = null;
  let selectedBarQuarter = null;
  let historyYZoom = Y_ZOOM_FOCUS;
  let countryYZoom = Y_ZOOM_FOCUS;
  let barChart = null;
  let historyChart = null;
  let countryMetricsChart = null;
  const pieCardRedraws = [];

  function formatSharePercent(value) {
    if (value === null || value === undefined || Number.isNaN(Number(value))) {
      return "—";
    }
    return `${Number(value).toFixed(1)}%`;
  }

  function createSection(title) {
    const section = document.createElement("section");
    section.className = "bond-auction-section";
    const heading = document.createElement("h2");
    heading.textContent = title;
    section.appendChild(heading);
    return section;
  }

  function createSectionWithInfo(title, infoText) {
    const section = document.createElement("section");
    section.className = "bond-auction-section bond-ownership-section-with-info";
    const header = document.createElement("div");
    header.className = "bond-ownership-section-header";
    const heading = document.createElement("h2");
    heading.textContent = title;
    header.appendChild(heading);

    if (infoText) {
      const infoWrapper = document.createElement("div");
      infoWrapper.className = "chart-info-wrapper";
      const infoButton = document.createElement("button");
      infoButton.type = "button";
      infoButton.className = "chart-info-button";
      infoButton.setAttribute("aria-label", "Show methodology note");
      infoButton.textContent = "i";
      const infoPanel = document.createElement("div");
      infoPanel.className = "chart-info-panel";
      infoPanel.hidden = true;
      const body = document.createElement("div");
      body.className = "chart-info-entry-body";
      body.textContent = infoText;
      infoPanel.appendChild(body);
      infoButton.addEventListener("click", (event) => {
        event.stopPropagation();
        const willOpen = infoPanel.hidden;
        document.querySelectorAll(".chart-info-panel").forEach((panel) => {
          panel.hidden = true;
        });
        if (willOpen) {
          infoPanel.hidden = false;
        }
      });
      document.addEventListener("click", (event) => {
        if (!infoWrapper.contains(event.target)) {
          infoPanel.hidden = true;
        }
      });
      infoWrapper.append(infoButton, infoPanel);
      header.appendChild(infoWrapper);
    }

    section.appendChild(header);
    return section;
  }

  function createLabeledSelect(labelText, selectNode) {
    const wrap = document.createElement("label");
    wrap.className = "bond-auction-control-field";
    const label = document.createElement("span");
    label.className = "bond-auction-control-label";
    label.textContent = labelText;
    wrap.appendChild(label);
    wrap.appendChild(selectNode);
    return wrap;
  }

  function getMetricCharts(metric) {
    return (
      pageData.metrics.find((entry) => entry.metric === metric) ||
      pageData.metrics[0]
    );
  }

  function getMetricLabel(metric) {
    return getMetricCharts(metric).label;
  }

  function createOwnerTypeSelect(selectedValue) {
    const select = document.createElement("select");
    select.className = "bond-auction-select bond-ownership-metric-select";
    select.setAttribute("aria-label", "Owner type");
    pageData.metrics.forEach((metricCharts) => {
      const option = document.createElement("option");
      option.value = metricCharts.metric;
      option.textContent = metricCharts.label;
      select.appendChild(option);
    });
    select.value = selectedValue;
    return select;
  }

  function createPeriodSelect(selectedValue) {
    const select = document.createElement("select");
    select.className = "bond-auction-select";
    select.setAttribute("aria-label", "Chart Period");
    [
      [PERIOD_1Y, "1Y"],
      [PERIOD_3Y, "3Y"],
      [PERIOD_5Y, "5Y"],
      [PERIOD_10Y, "10Y"],
      [PERIOD_MAX, "Max"],
    ].forEach(([value, label]) => {
      const option = document.createElement("option");
      option.value = value;
      option.textContent = label;
      select.appendChild(option);
    });
    select.value = selectedValue;
    return select;
  }

  function createCountrySelect(selectedValue) {
    const select = document.createElement("select");
    select.className = "bond-auction-select";
    select.setAttribute("aria-label", "Country");
    (pageData.pie_groups || []).forEach((group) => {
      const option = document.createElement("option");
      option.value = group.location;
      option.textContent = group.location_label;
      select.appendChild(option);
    });
    if (
      !(pageData.pie_groups || []).some(
        (group) => group.location === selectedValue
      )
    ) {
      selectedValue = select.options.length
        ? select.options[0].value
        : selectedValue;
    }
    select.value = selectedValue;
    return select;
  }

  function shareScale() {
    return {
      type: "linear",
      min: 0,
      max: 100,
      ticks: {
        callback(value) {
          return formatSharePercent(value);
        },
      },
    };
  }

  function listShareValuesFromDatasets(datasets) {
    const values = [];
    datasets.forEach((dataset) => {
      dataset.data.forEach((value) => {
        if (
          value !== null &&
          value !== undefined &&
          !Number.isNaN(Number(value))
        ) {
          values.push(Number(value));
        }
      });
    });
    return values;
  }

  function shareScaleForZoom(zoomMode, datasets) {
    if (zoomMode !== Y_ZOOM_FOCUS) {
      return shareScale();
    }
    const values = listShareValuesFromDatasets(datasets);
    if (!values.length) {
      return shareScale();
    }
    const dataMin = Math.min(...values);
    const dataMax = Math.max(...values);
    let min = Math.floor(dataMin / SHARE_TICK_STEP) * SHARE_TICK_STEP;
    let max = Math.ceil(dataMax / SHARE_TICK_STEP) * SHARE_TICK_STEP;
    if (min === max) {
      min = Math.max(0, min - SHARE_TICK_STEP);
      max = Math.min(100, max + SHARE_TICK_STEP);
    }
    min = Math.max(0, min);
    max = Math.min(100, max);
    return {
      type: "linear",
      min,
      max,
      ticks: {
        stepSize: SHARE_TICK_STEP,
        callback(value) {
          return formatSharePercent(value);
        },
      },
    };
  }

  function createYZoomControls({ zoomMode, onChange }) {
    const group = document.createElement("div");
    group.className = "bond-ownership-y-zoom";
    const zoomInButton = document.createElement("button");
    zoomInButton.type = "button";
    zoomInButton.className = "bond-ownership-y-zoom-button";
    zoomInButton.setAttribute("aria-label", "Zoom in on share scale");
    zoomInButton.textContent = "+";
    const zoomOutButton = document.createElement("button");
    zoomOutButton.type = "button";
    zoomOutButton.className = "bond-ownership-y-zoom-button";
    zoomOutButton.setAttribute("aria-label", "Zoom out to 0–100% share scale");
    zoomOutButton.textContent = "−";
    group.append(zoomInButton, zoomOutButton);

    const syncButtons = (mode) => {
      zoomInButton.disabled = mode === Y_ZOOM_FOCUS;
      zoomOutButton.disabled = mode === Y_ZOOM_FULL;
      zoomInButton.classList.toggle("is-active", mode === Y_ZOOM_FOCUS);
      zoomOutButton.classList.toggle("is-active", mode === Y_ZOOM_FULL);
    };

    zoomInButton.addEventListener("click", () => {
      onChange(Y_ZOOM_FOCUS);
    });
    zoomOutButton.addEventListener("click", () => {
      onChange(Y_ZOOM_FULL);
    });
    syncButtons(zoomMode);
    return { group, syncButtons };
  }

  function getPeriodStartIso(period, endIso) {
    if (period === PERIOD_MAX || !endIso) {
      return null;
    }
    const years = PERIOD_YEARS[period];
    if (!years) {
      return null;
    }
    const endDate = new Date(`${endIso}T00:00:00Z`);
    endDate.setUTCFullYear(endDate.getUTCFullYear() - years);
    return endDate.toISOString().slice(0, 10);
  }

  function getHistoryEndIso(metricCharts) {
    let latestIso = null;
    metricCharts.history.forEach((series) => {
      series.points.forEach((point) => {
        if (!latestIso || point.reference_date > latestIso) {
          latestIso = point.reference_date;
        }
      });
    });
    return latestIso;
  }

  function getYearQuarterFromReferenceDate(referenceDate) {
    const [yearText, monthText] = referenceDate.split("-");
    const year = Number(yearText);
    const month = Number(monthText);
    return {
      year,
      quarter: Math.floor((month - 1) / 3) + 1,
    };
  }

  function getReferenceDateForYearQuarter(year, quarter) {
    const end = QUARTER_END_BY_QUARTER[quarter];
    if (!end) {
      return null;
    }
    const [month, day] = end;
    return `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
  }

  function listYearsFromDates(referenceDates) {
    const years = new Set();
    referenceDates.forEach((referenceDate) => {
      years.add(getYearQuarterFromReferenceDate(referenceDate).year);
    });
    return Array.from(years).sort((left, right) => right - left);
  }

  function listQuartersForYear(referenceDates, year) {
    const quarters = new Set();
    referenceDates.forEach((referenceDate) => {
      const parsed = getYearQuarterFromReferenceDate(referenceDate);
      if (parsed.year === year) {
        quarters.add(parsed.quarter);
      }
    });
    return Array.from(quarters).sort((left, right) => right - left);
  }

  function createYearQuarterControls({
    referenceDates,
    defaultReferenceDate,
    yearAriaLabel,
    quarterAriaLabel,
    onChange,
  }) {
    const leftControls = document.createElement("div");
    leftControls.className = "bond-auction-controls-left";

    const yearSelect = document.createElement("select");
    yearSelect.className = "bond-auction-select";
    yearSelect.setAttribute("aria-label", yearAriaLabel);

    const quarterSelect = document.createElement("select");
    quarterSelect.className = "bond-auction-select";
    quarterSelect.setAttribute("aria-label", quarterAriaLabel);

    leftControls.append(
      createLabeledSelect("Year", yearSelect),
      createLabeledSelect("Quarter", quarterSelect)
    );

    const state = {
      year: null,
      quarter: null,
      referenceDate: null,
    };

    const sync = ({ preferredReferenceDate = null, emitChange = true } = {}) => {
      const years = listYearsFromDates(referenceDates);
      yearSelect.replaceChildren();
      years.forEach((year) => {
        const option = document.createElement("option");
        option.value = String(year);
        option.textContent = String(year);
        yearSelect.appendChild(option);
      });

      let preferred = preferredReferenceDate;
      if (!preferred || !referenceDates.includes(preferred)) {
        preferred = referenceDates.length ? referenceDates[0] : null;
      }
      const preferredParsed = preferred
        ? getYearQuarterFromReferenceDate(preferred)
        : null;
      state.year =
        preferredParsed && years.includes(preferredParsed.year)
          ? preferredParsed.year
          : years.length
            ? years[0]
            : null;
      if (state.year !== null) {
        yearSelect.value = String(state.year);
      }

      const quarters = state.year
        ? listQuartersForYear(referenceDates, state.year)
        : [];
      quarterSelect.replaceChildren();
      quarters.forEach((quarter) => {
        const option = document.createElement("option");
        option.value = String(quarter);
        option.textContent = `Q${quarter}`;
        quarterSelect.appendChild(option);
      });
      state.quarter =
        preferredParsed &&
        preferredParsed.year === state.year &&
        quarters.includes(preferredParsed.quarter)
          ? preferredParsed.quarter
          : quarters.length
            ? quarters[0]
            : null;
      if (state.quarter !== null) {
        quarterSelect.value = String(state.quarter);
      }
      state.referenceDate =
        state.year !== null && state.quarter !== null
          ? getReferenceDateForYearQuarter(state.year, state.quarter)
          : null;
      if (emitChange) {
        onChange(state);
      }
    };

    yearSelect.addEventListener("change", () => {
      state.year = Number(yearSelect.value);
      const quarters = listQuartersForYear(referenceDates, state.year);
      quarterSelect.replaceChildren();
      quarters.forEach((quarter) => {
        const option = document.createElement("option");
        option.value = String(quarter);
        option.textContent = `Q${quarter}`;
        quarterSelect.appendChild(option);
      });
      // Quarters are newest-first, so index 0 is the latest quarter in that year.
      state.quarter = quarters.length ? quarters[0] : null;
      if (state.quarter !== null) {
        quarterSelect.value = String(state.quarter);
      }
      state.referenceDate =
        state.year !== null && state.quarter !== null
          ? getReferenceDateForYearQuarter(state.year, state.quarter)
          : null;
      onChange(state);
    });

    quarterSelect.addEventListener("change", () => {
      state.quarter = Number(quarterSelect.value);
      state.referenceDate =
        state.year !== null && state.quarter !== null
          ? getReferenceDateForYearQuarter(state.year, state.quarter)
          : null;
      onChange(state);
    });

    sync({ preferredReferenceDate: defaultReferenceDate, emitChange: false });
    return { leftControls, sync, getState: () => state };
  }

  const pieShareLabels = {
    id: "pieShareLabels",
    afterDatasetsDraw(chart) {
      const dataset = chart.data.datasets[0];
      const meta = chart.getDatasetMeta(0);
      const ctx = chart.ctx;
      ctx.save();
      ctx.font = "600 11px Inter, sans-serif";
      ctx.fillStyle = "#ffffff";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      meta.data.forEach((arc, index) => {
        const share = Number(dataset.data[index]);
        if (!(share >= PIE_LABEL_MIN_SHARE)) {
          return;
        }
        const midpoint = (arc.startAngle + arc.endAngle) / 2;
        const radius = (arc.innerRadius + arc.outerRadius) / 2;
        const x = arc.x + Math.cos(midpoint) * radius;
        const y = arc.y + Math.sin(midpoint) * radius;
        ctx.fillText(formatSharePercent(share), x, y);
      });
      ctx.restore();
    },
  };

  function getSelectedPieReferenceDate() {
    if (selectedPieYear === null || selectedPieQuarter === null) {
      return null;
    }
    return getReferenceDateForYearQuarter(selectedPieYear, selectedPieQuarter);
  }

  function renderPieCard(group) {
    const card = document.createElement("article");
    card.className = "bond-ownership-pie-card";

    const heading = document.createElement("h3");
    heading.textContent = group.location_label;
    card.appendChild(heading);

    const quarter = document.createElement("p");
    quarter.className = "bond-ownership-quarter";
    card.appendChild(quarter);

    const drawingZone = document.createElement("div");
    drawingZone.className = "bond-ownership-pie-drawing";

    const wrap = document.createElement("div");
    wrap.className = "bond-ownership-pie-wrap";
    const canvas = document.createElement("canvas");
    wrap.appendChild(canvas);
    drawingZone.appendChild(wrap);

    const empty = document.createElement("p");
    empty.className = "bond-auction-empty";
    empty.hidden = true;
    empty.textContent = "No holder data for this instrument.";
    drawingZone.appendChild(empty);

    const legend = document.createElement("ul");
    legend.className = "bond-ownership-legend";
    drawingZone.appendChild(legend);

    const unavailable = document.createElement("div");
    unavailable.className = "bond-ownership-pie-unavailable";
    const unavailableMessage = document.createElement("p");
    unavailableMessage.textContent = "No chart";
    unavailable.appendChild(unavailableMessage);
    drawingZone.appendChild(unavailable);

    card.appendChild(drawingZone);

    let pieChart = null;
    const draw = () => {
      const instrumentPies = (group.instruments || []).find(
        (entry) => entry.instrument_type === selectedInstrument
      );
      const referenceDate = getSelectedPieReferenceDate();
      const pieQuarter =
        instrumentPies && referenceDate
          ? instrumentPies.quarters.find(
            (entry) => entry.reference_date === referenceDate
          )
          : null;
      const hasInstrument = Boolean(instrumentPies);
      const hasQuarter = Boolean(pieQuarter);
      const slices = pieQuarter ? pieQuarter.slices : [];
      const hasSlices = hasQuarter && slices.length > 0;
      card.classList.toggle("is-unavailable", !hasInstrument || !hasQuarter);
      wrap.hidden = !hasSlices;
      empty.hidden = !hasInstrument || !hasQuarter || hasSlices;
      legend.replaceChildren();
      if (pieChart) {
        pieChart.destroy();
        pieChart = null;
      }
      if (!hasInstrument || !hasQuarter) {
        quarter.textContent = "";
        return;
      }
      quarter.textContent = pieQuarter.reference_quarter
        ? `Quarter: ${pieQuarter.reference_quarter}`
        : "No stored quarter";
      if (!hasSlices) {
        return;
      }
      const colors = slices.map(
        (_slice, index) => PIE_COLORS[index % PIE_COLORS.length]
      );
      slices.forEach((slice, index) => {
        const item = document.createElement("li");
        const swatch = document.createElement("span");
        swatch.className = "bond-ownership-swatch";
        swatch.style.backgroundColor = colors[index];
        const name = document.createElement("span");
        name.textContent = slice.label;
        const share = document.createElement("span");
        share.textContent = formatSharePercent(slice.share_percent);
        item.append(swatch, name, share);
        legend.appendChild(item);
      });
      pieChart = new Chart(canvas.getContext("2d"), {
        type: "pie",
        data: {
          labels: slices.map((slice) => slice.label),
          datasets: [
            {
              data: slices.map((slice) => slice.share_percent),
              backgroundColor: colors,
              borderColor: "#ffffff",
              borderWidth: 1,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { display: false },
            tooltip: {
              callbacks: {
                label(context) {
                  const share = pieQuarter.slices[context.dataIndex];
                  const label = share ? share.label : context.label;
                  return `${label}: ${formatSharePercent(
                    share ? share.share_percent : context.parsed
                  )}`;
                },
              },
            },
          },
        },
        plugins: [pieShareLabels],
      });
    };

    pieCardRedraws.push(draw);
    draw();
    return card;
  }

  function listPieReferenceDates() {
    const dates = new Set();
    (pageData.pie_groups || []).forEach((group) => {
      (group.instruments || []).forEach((instrumentPies) => {
        instrumentPies.quarters.forEach((quarter) => {
          dates.add(quarter.reference_date);
        });
      });
    });
    return Array.from(dates).sort((left, right) => right.localeCompare(left));
  }

  function listBarQuarterOptions(metricCharts) {
    const dates = new Set();
    metricCharts.history.forEach((series) => {
      series.points.forEach((point) => {
        dates.add(point.reference_date);
      });
    });
    return Array.from(dates).sort((left, right) => right.localeCompare(left));
  }

  function listBarPointsForQuarter(metricCharts, referenceDate) {
    const points = [];
    metricCharts.history.forEach((series) => {
      const point = series.points.find(
        (entry) => entry.reference_date === referenceDate
      );
      if (!point) {
        return;
      }
      points.push({
        location: series.location,
        location_label: series.location_label,
        share_percent: point.share_percent,
      });
    });
    points.sort((left, right) => {
      if (right.share_percent !== left.share_percent) {
        return right.share_percent - left.share_percent;
      }
      return left.location.localeCompare(right.location);
    });
    return points;
  }

  function renderPies() {
    const section = createSection("Sovereign debt holders");
    const controls = document.createElement("div");
    controls.className = "bond-auction-controls";

    const pieDates = listPieReferenceDates();
    const yearQuarterControls = createYearQuarterControls({
      referenceDates: pieDates,
      defaultReferenceDate: pageData.default_pie_reference_date || pieDates[0] || null,
      yearAriaLabel: "Pie year",
      quarterAriaLabel: "Pie quarter",
      onChange(state) {
        selectedPieYear = state.year;
        selectedPieQuarter = state.quarter;
        pieCardRedraws.forEach((redraw) => redraw());
      },
    });
    const initialPieState = yearQuarterControls.getState();
    selectedPieYear = initialPieState.year;
    selectedPieQuarter = initialPieState.quarter;

    const rightControls = document.createElement("div");
    rightControls.className = "bond-auction-controls-right";
    const instrumentSelect = document.createElement("select");
    instrumentSelect.className = "bond-auction-select";
    instrumentSelect.setAttribute("aria-label", "Instrument");
    (pageData.instruments || []).forEach((instrument) => {
      const option = document.createElement("option");
      option.value = instrument.instrument_type;
      option.textContent = instrument.instrument_label;
      instrumentSelect.appendChild(option);
    });
    instrumentSelect.value = selectedInstrument;
    rightControls.appendChild(createLabeledSelect("Instrument", instrumentSelect));

    controls.append(yearQuarterControls.leftControls, rightControls);
    section.appendChild(controls);

    const grid = document.createElement("div");
    grid.className = "bond-ownership-pies";
    pageData.pie_groups.forEach((group) => {
      grid.appendChild(renderPieCard(group));
    });
    section.appendChild(grid);

    instrumentSelect.addEventListener("change", () => {
      selectedInstrument = instrumentSelect.value;
      pieCardRedraws.forEach((redraw) => redraw());
    });
    return section;
  }

  const barShareLabels = {
    id: "barShareLabels",
    afterDatasetsDraw(chart) {
      const dataset = chart.data.datasets[0];
      const meta = chart.getDatasetMeta(0);
      const ctx = chart.ctx;
      ctx.save();
      ctx.font = "12px Inter, sans-serif";
      ctx.fillStyle = "#0f172a";
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      meta.data.forEach((bar, index) => {
        ctx.fillText(formatSharePercent(dataset.data[index]), bar.x + 6, bar.y);
      });
      ctx.restore();
    },
  };

  function getSelectedBarReferenceDate() {
    if (selectedBarYear === null || selectedBarQuarter === null) {
      return null;
    }
    return getReferenceDateForYearQuarter(selectedBarYear, selectedBarQuarter);
  }

  function drawBar(metricCharts, wrap, canvas, empty) {
    const referenceDate = getSelectedBarReferenceDate();
    const points = referenceDate
      ? listBarPointsForQuarter(metricCharts, referenceDate)
      : [];
    const hasPoints = points.length > 0;
    wrap.hidden = !hasPoints;
    empty.hidden = hasPoints;
    if (barChart) {
      barChart.destroy();
      barChart = null;
    }
    if (!hasPoints) {
      return;
    }
    barChart = new Chart(canvas.getContext("2d"), {
      type: "bar",
      data: {
        labels: points.map((point) => point.location_label),
        datasets: [
          {
            data: points.map((point) => point.share_percent),
            backgroundColor: points.map(
              (point) => LOCATION_COLORS[point.location] || "#2563eb"
            ),
            borderWidth: 0,
            maxBarThickness: 36,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        layout: {
          padding: { right: 52 },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              label(context) {
                return formatSharePercent(context.parsed.x);
              },
            },
          },
        },
        scales: {
          x: shareScale(),
        },
      },
      plugins: [barShareLabels],
    });
  }

  function buildHistoryChartData(metricCharts, period) {
    const endIso = getHistoryEndIso(metricCharts);
    const startIso = getPeriodStartIso(period, endIso);
    const quarters = [];
    const seenDates = new Set();
    metricCharts.history.forEach((series) => {
      series.points.forEach((point) => {
        if (startIso && point.reference_date < startIso) {
          return;
        }
        if (seenDates.has(point.reference_date)) {
          return;
        }
        seenDates.add(point.reference_date);
        quarters.push(point);
      });
    });
    quarters.sort((left, right) =>
      left.reference_date.localeCompare(right.reference_date)
    );
    return {
      labels: quarters.map((point) => point.reference_quarter),
      datasets: metricCharts.history.map((series) => {
        const shareByDate = new Map(
          series.points.map((point) => [point.reference_date, point.share_percent])
        );
        return {
          label: series.location_label,
          data: quarters.map((point) =>
            shareByDate.has(point.reference_date)
              ? shareByDate.get(point.reference_date)
              : null
          ),
          borderColor: LOCATION_COLORS[series.location] || "#2563eb",
          backgroundColor: LOCATION_COLORS[series.location] || "#2563eb",
          tension: 0.15,
          spanGaps: false,
          pointRadius: 2,
          pointHoverRadius: 5,
        };
      }),
    };
  }

  function drawHistory(
    metricCharts,
    period,
    zoomMode,
    zoomGroup,
    wrap,
    canvas,
    empty
  ) {
    const hasPoints = metricCharts.history.some((series) => series.points.length);
    zoomGroup.classList.toggle("is-hidden", !hasPoints);
    wrap.hidden = !hasPoints;
    empty.hidden = hasPoints;
    if (historyChart) {
      historyChart.destroy();
      historyChart = null;
    }
    if (!hasPoints) {
      return;
    }
    const chartData = buildHistoryChartData(metricCharts, period);
    historyChart = new Chart(canvas.getContext("2d"), {
      type: "line",
      data: chartData,
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
          mode: "nearest",
          intersect: true,
        },
        plugins: {
          legend: {
            display: true,
            position: "top",
          },
          tooltip: {
            enabled: true,
            mode: "nearest",
            intersect: true,
            callbacks: {
              label(context) {
                return `${context.dataset.label}: ${formatSharePercent(context.parsed.y)}`;
              },
            },
          },
        },
        scales: {
          y: shareScaleForZoom(zoomMode, chartData.datasets),
        },
      },
    });
  }

  function getCountryLabel(locationCode) {
    const group = (pageData.pie_groups || []).find(
      (entry) => entry.location === locationCode
    );
    return group ? group.location_label : locationCode;
  }

  function buildCountryMetricsChartData(period) {
    const endDates = [];
    pageData.metrics.forEach((metricCharts) => {
      const series = metricCharts.history.find(
        (entry) => entry.location === selectedCountry
      );
      if (!series) {
        return;
      }
      series.points.forEach((point) => {
        endDates.push(point.reference_date);
      });
    });
    endDates.sort();
    // Newest date across every metric for this country.
    const endIso = endDates.length ? endDates[endDates.length - 1] : null;
    const startIso = getPeriodStartIso(period, endIso);
    const quarters = [];
    const seenDates = new Set();
    pageData.metrics.forEach((metricCharts) => {
      const series = metricCharts.history.find(
        (entry) => entry.location === selectedCountry
      );
      if (!series) {
        return;
      }
      series.points.forEach((point) => {
        if (startIso && point.reference_date < startIso) {
          return;
        }
        if (seenDates.has(point.reference_date)) {
          return;
        }
        seenDates.add(point.reference_date);
        quarters.push(point);
      });
    });
    quarters.sort((left, right) =>
      left.reference_date.localeCompare(right.reference_date)
    );
    return {
      labels: quarters.map((point) => point.reference_quarter),
      datasets: pageData.metrics.map((metricCharts) => {
        const series = metricCharts.history.find(
          (entry) => entry.location === selectedCountry
        );
        const shareByDate = new Map(
          (series ? series.points : []).map((point) => [
            point.reference_date,
            point.share_percent,
          ])
        );
        return {
          label: metricCharts.label,
          data: quarters.map((point) =>
            shareByDate.has(point.reference_date)
              ? shareByDate.get(point.reference_date)
              : null
          ),
          borderColor: METRIC_COLORS[metricCharts.metric] || "#2563eb",
          backgroundColor: METRIC_COLORS[metricCharts.metric] || "#2563eb",
          tension: 0.15,
          spanGaps: false,
          pointRadius: 2,
          pointHoverRadius: 5,
        };
      }),
    };
  }

  function drawCountryMetrics(period, zoomMode, zoomGroup, wrap, canvas, empty) {
    const hasPoints = pageData.metrics.some((metricCharts) =>
      metricCharts.history.some(
        (series) =>
          series.location === selectedCountry && series.points.length > 0
      )
    );
    zoomGroup.classList.toggle("is-hidden", !hasPoints);
    wrap.hidden = !hasPoints;
    empty.hidden = hasPoints;
    if (countryMetricsChart) {
      countryMetricsChart.destroy();
      countryMetricsChart = null;
    }
    if (!hasPoints) {
      return;
    }
    const chartData = buildCountryMetricsChartData(period);
    countryMetricsChart = new Chart(canvas.getContext("2d"), {
      type: "line",
      data: chartData,
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: {
          mode: "nearest",
          intersect: true,
        },
        plugins: {
          legend: {
            display: true,
            position: "top",
          },
          tooltip: {
            enabled: true,
            mode: "nearest",
            intersect: true,
            callbacks: {
              label(context) {
                return `${context.dataset.label}: ${formatSharePercent(context.parsed.y)}`;
              },
            },
          },
        },
        scales: {
          y: shareScaleForZoom(zoomMode, chartData.datasets),
        },
      },
    });
  }

  function createChartSubcard(titleText) {
    const panel = document.createElement("div");
    panel.className = "bond-ownership-chart-panel";
    const header = document.createElement("div");
    header.className = "bond-ownership-chart-header";
    const title = document.createElement("h4");
    title.textContent = titleText;
    const controls = document.createElement("div");
    controls.className = "bond-ownership-chart-controls";
    header.append(title, controls);
    panel.appendChild(header);
    const column = document.createElement("div");
    column.className = "bond-ownership-chart-column";
    panel.appendChild(column);
    return { panel, title, header, controls, column };
  }

  function formatShareByCountryTitle(metric) {
    return `${getMetricLabel(metric)} share by country`;
  }

  function formatCrossCountryHistoryTitle(metric) {
    return `${getMetricLabel(metric)} cross-country history`;
  }

  function formatCountryOwnershipHistoryTitle(locationCode) {
    return `${getCountryLabel(locationCode)} all ownership history`;
  }

  function renderCrossCountry() {
    const section = createSectionWithInfo(
      "Cross-country comparison",
      pageData.methodological_note
    );

    const charts = document.createElement("div");
    charts.className = "bond-ownership-charts";

    const barSubcard = createChartSubcard(
      formatShareByCountryTitle(selectedBarMetric)
    );
    const barOwnerSelect = createOwnerTypeSelect(selectedBarMetric);
    barSubcard.controls.appendChild(
      createLabeledSelect("Owner type", barOwnerSelect)
    );
    let yearQuarterControls = null;
    const barWrap = document.createElement("div");
    barWrap.className = "bond-ownership-chart-frame";
    const barCanvas = document.createElement("canvas");
    barWrap.appendChild(barCanvas);
    const barEmpty = document.createElement("p");
    barEmpty.className = "bond-auction-empty";
    barEmpty.hidden = true;
    barEmpty.textContent = "No data for this quarter.";
    barSubcard.column.append(barWrap, barEmpty);

    const historySubcard = createChartSubcard(
      formatCrossCountryHistoryTitle(selectedHistoryMetric)
    );
    const historyOwnerSelect = createOwnerTypeSelect(selectedHistoryMetric);
    const historyPeriodSelect = createPeriodSelect(selectedHistoryPeriod);
    const historyZoomControls = createYZoomControls({
      zoomMode: historyYZoom,
      onChange(mode) {
        historyYZoom = mode;
        historyZoomControls.syncButtons(mode);
        drawHistoryCard();
      },
    });
    historySubcard.controls.classList.add(
      "bond-ownership-chart-controls-with-zoom"
    );
    historySubcard.controls.append(
      createLabeledSelect("Owner type", historyOwnerSelect),
      createLabeledSelect("Chart Period", historyPeriodSelect),
      historyZoomControls.group
    );
    const historyWrap = document.createElement("div");
    historyWrap.className = "bond-ownership-chart-frame";
    const historyCanvas = document.createElement("canvas");
    historyWrap.appendChild(historyCanvas);
    const historyEmpty = document.createElement("p");
    historyEmpty.className = "bond-auction-empty";
    historyEmpty.hidden = true;
    historyEmpty.textContent = "No history for this owner type.";
    historySubcard.column.append(historyWrap, historyEmpty);

    const countrySubcard = createChartSubcard(
      formatCountryOwnershipHistoryTitle(selectedCountry)
    );
    const countrySelect = createCountrySelect(selectedCountry);
    selectedCountry = countrySelect.value;
    const countryPeriodSelect = createPeriodSelect(selectedCountryPeriod);
    const countryZoomControls = createYZoomControls({
      zoomMode: countryYZoom,
      onChange(mode) {
        countryYZoom = mode;
        countryZoomControls.syncButtons(mode);
        drawCountryCard();
      },
    });
    countrySubcard.controls.classList.add(
      "bond-ownership-chart-controls-with-zoom"
    );
    countrySubcard.controls.append(
      createLabeledSelect("Country", countrySelect),
      createLabeledSelect("Chart Period", countryPeriodSelect),
      countryZoomControls.group
    );
    const countryWrap = document.createElement("div");
    countryWrap.className = "bond-ownership-chart-frame";
    const countryCanvas = document.createElement("canvas");
    countryWrap.appendChild(countryCanvas);
    const countryEmpty = document.createElement("p");
    countryEmpty.className = "bond-auction-empty";
    countryEmpty.hidden = true;
    countryEmpty.textContent = "No history for this country.";
    countrySubcard.column.append(countryWrap, countryEmpty);

    charts.append(barSubcard.panel, historySubcard.panel, countrySubcard.panel);
    section.appendChild(charts);

    const drawBarCard = () => {
      barSubcard.title.textContent = formatShareByCountryTitle(selectedBarMetric);
      drawBar(
        getMetricCharts(selectedBarMetric),
        barWrap,
        barCanvas,
        barEmpty
      );
    };

    const drawHistoryCard = () => {
      selectedHistoryMetric = historyOwnerSelect.value;
      selectedHistoryPeriod = historyPeriodSelect.value;
      historySubcard.title.textContent = formatCrossCountryHistoryTitle(
        selectedHistoryMetric
      );
      drawHistory(
        getMetricCharts(selectedHistoryMetric),
        selectedHistoryPeriod,
        historyYZoom,
        historyZoomControls.group,
        historyWrap,
        historyCanvas,
        historyEmpty
      );
    };

    const drawCountryCard = () => {
      selectedCountry = countrySelect.value;
      selectedCountryPeriod = countryPeriodSelect.value;
      countrySubcard.title.textContent =
        formatCountryOwnershipHistoryTitle(selectedCountry);
      drawCountryMetrics(
        selectedCountryPeriod,
        countryYZoom,
        countryZoomControls.group,
        countryWrap,
        countryCanvas,
        countryEmpty
      );
    };

    const mountYearQuarterControls = (metricCharts) => {
      const referenceDates = listBarQuarterOptions(metricCharts);
      const defaultReferenceDate =
        metricCharts.comparison.reference_date || referenceDates[0] || null;
      if (yearQuarterControls) {
        yearQuarterControls.leftControls.remove();
      }
      yearQuarterControls = createYearQuarterControls({
        referenceDates,
        defaultReferenceDate,
        yearAriaLabel: "Bar year",
        quarterAriaLabel: "Bar quarter",
        onChange(state) {
          selectedBarYear = state.year;
          selectedBarQuarter = state.quarter;
          drawBarCard();
        },
      });
      yearQuarterControls.leftControls.classList.add(
        "bond-ownership-chart-year-quarter"
      );
      const initialState = yearQuarterControls.getState();
      selectedBarYear = initialState.year;
      selectedBarQuarter = initialState.quarter;
      barSubcard.controls.appendChild(yearQuarterControls.leftControls);
    };

    barOwnerSelect.addEventListener("change", () => {
      selectedBarMetric = barOwnerSelect.value;
      mountYearQuarterControls(getMetricCharts(selectedBarMetric));
      drawBarCard();
    });
    historyOwnerSelect.addEventListener("change", drawHistoryCard);
    historyPeriodSelect.addEventListener("change", drawHistoryCard);
    countrySelect.addEventListener("change", drawCountryCard);
    countryPeriodSelect.addEventListener("change", drawCountryCard);

    mountYearQuarterControls(getMetricCharts(selectedBarMetric));
    drawBarCard();
    drawHistoryCard();
    drawCountryCard();
    return section;
  }

  root.replaceChildren(renderCrossCountry(), renderPies());
})();
