(() => {
  const pageDataNode = document.getElementById("bond-auction-data");
  const root = document.getElementById("bond-auction-root");
  if (!pageDataNode || !root) {
    return;
  }

  const pageData = JSON.parse(pageDataNode.textContent);
  const defaultReferenceDate = window.defaultReferenceDate || pageData.reference_date;
  const isUs = pageData.location === "US";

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

  const AUCTION_FORMAT_NOTES = {
    US:
      "US Treasury auctions use a single-price format. Competitive bids are accepted from the most aggressive yield up until the offering is filled. Auction rate is the highest accepted yield (or discount rate for bills): that cutoff is what every accepted bidder is awarded. Lowest rate is the most aggressive accepted bid. Bid width is Auction rate minus Lowest rate, in basis points. Rejected bids above the cutoff are not published as a yield.",
    FR:
      "French AFT auctions use a multiple-price format: each accepted bid pays its own price. Stop-out rate is the weakest accepted rate (or the marginal BTF rate). Auction rate is the weighted-average rate across accepted bids. The yield tail (stop-out rate minus auction rate) shows how wide the accepted book was. Highest Price is the stop/marginal clean price; Auction Price is the weighted-average clean price (the price-side counterparts of stop-out rate and auction rate). AFT does not publish a separate best-accepted (lowest) rate or price.",
    JP:
      "Most Japanese JGB and T-bill auctions use a multiple-price format. Stop-out rate is the yield at the lowest accepted price (the marginal level); Auction rate is the average-price yield; the yield tail is that gap in basis points. Highest Price and Auction Price are the matching clean prices. Some JGB lines use a single-price format where stop-out rate and auction rate are the same clearing yield. MOF does not publish a separate best-accepted (highest price / lowest yield) level. Bid-to-cover is competitive bids divided by accepted competitive amounts.",
  };

  const secondaryChartMetric = isUs ? "bid_width_bps" : "yield_tail_bps";
  const secondaryChartLabel = isUs ? "Bid width (bps)" : "Tail (bps)";

  let historyChart = null;
  let selectedTenor = "10Y";
  let selectedPeriod = PERIOD_5Y;

  function formatAmount(value) {
    if (value === null || value === undefined) {
      return "—";
    }
    return new Intl.NumberFormat("en-US", {
      notation: "compact",
      maximumFractionDigits: 2,
    }).format(value);
  }

  function formatNumber(value, digits = 2) {
    if (value === null || value === undefined) {
      return "—";
    }
    return Number(value).toFixed(digits);
  }

  function formatTenorBucket(tenor) {
    if (tenor === ">20Y") {
      return "> 20Y";
    }
    return tenor;
  }

  function parseIsoDate(value) {
    return new Date(`${value}T00:00:00`);
  }

  function toIsoDate(dateValue) {
    const year = dateValue.getFullYear();
    const month = String(dateValue.getMonth() + 1).padStart(2, "0");
    const day = String(dateValue.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  }

  function getPeriodStart(period, referenceDate) {
    if (period === PERIOD_MAX) {
      return null;
    }
    const years = PERIOD_YEARS[period];
    if (years === undefined) {
      return null;
    }
    const end = parseIsoDate(referenceDate);
    const start = new Date(end);
    start.setFullYear(start.getFullYear() - years);
    return toIsoDate(start);
  }

  function createSection(title, note) {
    const section = document.createElement("section");
    section.className = "bond-auction-section";
    const heading = document.createElement("h2");
    heading.textContent = title;
    section.appendChild(heading);
    if (note) {
      const noteNode = document.createElement("p");
      noteNode.className = "bond-auction-section-note";
      noteNode.textContent = note;
      section.appendChild(noteNode);
    }
    return section;
  }

  function getBidWidthBps(auction) {
    if (
      auction.stop_out_rate_pct === null ||
      auction.stop_out_rate_pct === undefined ||
      auction.low_rate_pct === null ||
      auction.low_rate_pct === undefined
    ) {
      return null;
    }
    return (auction.stop_out_rate_pct - auction.low_rate_pct) * 100;
  }

  function getRateHeaderCells() {
    if (isUs) {
      return `
        <th>Auction rate</th>
        <th>Lowest rate</th>
        <th>Bid width (bps)</th>
      `;
    }
    return `
      <th>Stop-out rate</th>
      <th>Auction rate</th>
      <th>Tail (bps)</th>
    `;
  }

  function getPriceHeaderCells() {
    if (isUs) {
      return "<th>Auction Price</th>";
    }
    return `
      <th>Highest Price</th>
      <th>Auction Price</th>
    `;
  }

  function getRateCells(auction) {
    if (isUs) {
      return `
        <td>${formatNumber(auction.stop_out_rate_pct, 3)}</td>
        <td>${formatNumber(auction.low_rate_pct, 3)}</td>
        <td>${formatNumber(getBidWidthBps(auction), 1)}</td>
      `;
    }
    return `
      <td>${formatNumber(auction.stop_out_rate_pct, 3)}</td>
      <td>${formatNumber(auction.realized_rate_pct, 3)}</td>
      <td>${formatNumber(auction.yield_tail_bps, 1)}</td>
    `;
  }

  function getPriceCells(auction) {
    if (isUs) {
      return `<td>${formatNumber(auction.average_price, 3)}</td>`;
    }
    return `
      <td>${formatNumber(auction.stop_price, 3)}</td>
      <td>${formatNumber(auction.average_price, 3)}</td>
    `;
  }

  function buildAuctionRow(auction, { isPrior }) {
    const row = document.createElement("tr");
    if (isPrior) {
      row.className = "bond-auction-prior-row";
    }
    row.innerHTML = `
      <td>${auction.auction_date}</td>
      <td>${formatTenorBucket(auction.tenor_bucket)}</td>
      <td>${auction.security_identifier}</td>
      <td>${auction.bond_type}</td>
      <td>${auction.status}</td>
      <td>${formatAmount(auction.announced_amount)}</td>
      <td>${formatAmount(auction.amount_bid)}</td>
      <td>${formatAmount(auction.amount_allotted)}</td>
      <td>${formatNumber(auction.bid_to_cover)}</td>
      ${getRateCells(auction)}
      ${getPriceCells(auction)}
      <td>${auction.maturity_date}</td>
    `;
    return row;
  }

  function appendDayResultsTable(container, auctions) {
    if (!auctions.length) {
      const empty = document.createElement("p");
      empty.className = "bond-auction-empty";
      empty.textContent = "No auctions on this date.";
      container.appendChild(empty);
      return;
    }

    const wrap = document.createElement("div");
    wrap.className = "bond-auction-table-wrap";
    const table = document.createElement("table");
    table.className = "bond-auction-table";
    table.innerHTML = `
      <thead>
        <tr>
          <th>Auction Date</th>
          <th>Tenor</th>
          <th>Security</th>
          <th>Type</th>
          <th>Status</th>
          <th>Announced</th>
          <th>Bid</th>
          <th>Allotted</th>
          <th>Bid-to-Cover</th>
          ${getRateHeaderCells()}
          ${getPriceHeaderCells()}
          <th>Maturity</th>
        </tr>
      </thead>
    `;
    const tbody = document.createElement("tbody");
    auctions.forEach((auction) => {
      tbody.appendChild(buildAuctionRow(auction, { isPrior: false }));
      if (auction.prior) {
        tbody.appendChild(buildAuctionRow(auction.prior, { isPrior: true }));
      }
    });
    table.appendChild(tbody);
    wrap.appendChild(table);
    container.appendChild(wrap);
  }

  function renderDayResults(container) {
    const section = createSection("Daily Auction Results");
    appendDayResultsTable(section, pageData.day_results || []);
    container.appendChild(section);
  }

  function getTenorCardRateRows(auction) {
    if (isUs) {
      return `
        <div><dt>Auction rate</dt><dd>${formatNumber(auction.stop_out_rate_pct, 3)}</dd></div>
        <div><dt>Lowest rate</dt><dd>${formatNumber(auction.low_rate_pct, 3)}</dd></div>
        <div><dt>Bid width (bps)</dt><dd>${formatNumber(getBidWidthBps(auction), 1)}</dd></div>
      `;
    }
    return `
      <div><dt>Stop-out rate</dt><dd>${formatNumber(auction.stop_out_rate_pct, 3)}</dd></div>
      <div><dt>Auction rate</dt><dd>${formatNumber(auction.realized_rate_pct, 3)}</dd></div>
      <div><dt>Tail (bps)</dt><dd>${formatNumber(auction.yield_tail_bps, 1)}</dd></div>
    `;
  }

  function getTenorCardPriceRows(auction) {
    if (isUs) {
      return `
        <div><dt>Auction Price</dt><dd>${formatNumber(auction.average_price, 3)}</dd></div>
      `;
    }
    return `
      <div><dt>Highest Price</dt><dd>${formatNumber(auction.stop_price, 3)}</dd></div>
      <div><dt>Auction Price</dt><dd>${formatNumber(auction.average_price, 3)}</dd></div>
    `;
  }

  function renderLatestByTenor(container) {
    const formatNote =
      AUCTION_FORMAT_NOTES[pageData.location] || AUCTION_FORMAT_NOTES.US;
    const section = createSection("Latest by tenor", formatNote);
    const latestByTenor = pageData.latest_by_tenor || [];
    if (!latestByTenor.length) {
      const empty = document.createElement("p");
      empty.className = "bond-auction-empty";
      empty.textContent = "No completed auctions yet for this region.";
      section.appendChild(empty);
      container.appendChild(section);
      return;
    }

    const row = document.createElement("div");
    row.className = "bond-auction-tenor-cards";
    latestByTenor.forEach((auction) => {
      const card = document.createElement("article");
      card.className = "bond-auction-tenor-card";
      card.innerHTML = `
        <h3>${formatTenorBucket(auction.tenor_bucket)}</h3>
        <dl>
          <div><dt>Auction date</dt><dd>${auction.auction_date}</dd></div>
          <div><dt>Bid-to-Cover</dt><dd>${formatNumber(auction.bid_to_cover)}</dd></div>
          ${getTenorCardRateRows(auction)}
          ${getTenorCardPriceRows(auction)}
          <div><dt>Announced</dt><dd>${formatAmount(auction.announced_amount)}</dd></div>
          <div><dt>Bid</dt><dd>${formatAmount(auction.amount_bid)}</dd></div>
          <div><dt>Allotted</dt><dd>${formatAmount(auction.amount_allotted)}</dd></div>
          <div><dt>Maturity</dt><dd>${auction.maturity_date}</dd></div>
        </dl>
      `;
      row.appendChild(card);
    });
    section.appendChild(row);
    container.appendChild(section);
  }

  function getSeriesPoints(metric) {
    const series = pageData.result_series.find(
      (entry) => entry.metric === metric && entry.tenor_bucket === selectedTenor
    );
    if (!series) {
      return [];
    }
    const start = getPeriodStart(selectedPeriod, pageData.reference_date);
    if (start === null) {
      return series.points;
    }
    return series.points.filter((point) => point.auction_date >= start);
  }

  function getAlignedChartRows() {
    const bidToCoverByDate = new Map(
      getSeriesPoints("bid_to_cover").map((point) => [point.auction_date, point.value])
    );
    const secondaryByDate = new Map(
      getSeriesPoints(secondaryChartMetric).map((point) => [
        point.auction_date,
        point.value,
      ])
    );
    const dates = Array.from(
      new Set([...bidToCoverByDate.keys(), ...secondaryByDate.keys()])
    ).sort();
    return dates.map((auctionDate) => ({
      auctionDate,
      bidToCover: bidToCoverByDate.has(auctionDate)
        ? bidToCoverByDate.get(auctionDate)
        : null,
      secondaryValue: secondaryByDate.has(auctionDate)
        ? secondaryByDate.get(auctionDate)
        : null,
    }));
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

  function renderHistoryChart(container) {
    const section = createSection("Historical Auction Results");

    const controls = document.createElement("div");
    controls.className = "bond-auction-controls";

    const rightControls = document.createElement("div");
    rightControls.className = "bond-auction-controls-right";

    const tenorSelect = document.createElement("select");
    tenorSelect.className = "bond-auction-select";
    tenorSelect.setAttribute("aria-label", "Tenor");
    pageData.tenor_buckets.forEach((tenor) => {
      const option = document.createElement("option");
      option.value = tenor;
      option.textContent = formatTenorBucket(tenor);
      tenorSelect.appendChild(option);
    });
    if (!pageData.tenor_buckets.includes(selectedTenor)) {
      selectedTenor = pageData.tenor_buckets[0] || "10Y";
    }
    tenorSelect.value = selectedTenor;

    const periodSelect = document.createElement("select");
    periodSelect.className = "bond-auction-select";
    periodSelect.setAttribute("aria-label", "Chart Period");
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
      periodSelect.appendChild(option);
    });
    periodSelect.value = selectedPeriod;

    rightControls.appendChild(createLabeledSelect("Tenor", tenorSelect));
    rightControls.appendChild(createLabeledSelect("Chart Period", periodSelect));
    controls.appendChild(rightControls);
    section.appendChild(controls);

    const wrap = document.createElement("div");
    wrap.className = "bond-auction-chart-wrap";
    const canvas = document.createElement("canvas");
    wrap.appendChild(canvas);
    section.appendChild(wrap);

    const empty = document.createElement("p");
    empty.className = "bond-auction-empty";
    empty.hidden = true;
    empty.textContent = "No completed results in this window.";
    section.appendChild(empty);

    container.appendChild(section);

    const redraw = () => {
      const rows = getAlignedChartRows();
      const hasValues = rows.some(
        (row) => row.bidToCover !== null || row.secondaryValue !== null
      );
      empty.hidden = hasValues;
      wrap.hidden = !hasValues;
      if (historyChart) {
        historyChart.destroy();
        historyChart = null;
      }
      if (!hasValues) {
        return;
      }
      historyChart = new Chart(canvas.getContext("2d"), {
        type: "line",
        data: {
          labels: rows.map((row) => row.auctionDate),
          datasets: [
            {
              label: `Bid-to-cover · ${formatTenorBucket(selectedTenor)}`,
              data: rows.map((row) => row.bidToCover),
              borderColor: "#1e3a5f",
              backgroundColor: "rgba(30, 58, 95, 0.12)",
              tension: 0.2,
              pointRadius: 3,
              pointHoverRadius: 5,
              pointHitRadius: 6,
              yAxisID: "y",
              spanGaps: true,
            },
            {
              label: `${secondaryChartLabel} · ${formatTenorBucket(selectedTenor)}`,
              data: rows.map((row) => row.secondaryValue),
              borderColor: "#c2410c",
              backgroundColor: "rgba(194, 65, 12, 0.08)",
              tension: 0.2,
              pointRadius: 3,
              pointHoverRadius: 5,
              pointHitRadius: 6,
              yAxisID: "y1",
              spanGaps: true,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          interaction: {
            mode: "nearest",
            intersect: true,
            axis: "xy",
          },
          plugins: {
            legend: {
              display: true,
              position: "top",
            },
            tooltip: {
              mode: "nearest",
              intersect: true,
              axis: "xy",
            },
          },
          scales: {
            y: {
              type: "linear",
              display: true,
              position: "left",
              title: {
                display: true,
                text: "Bid-to-cover",
              },
            },
            y1: {
              type: "linear",
              display: true,
              position: "right",
              title: {
                display: true,
                text: secondaryChartLabel,
              },
              grid: {
                drawOnChartArea: false,
              },
            },
          },
        },
      });
    };

    tenorSelect.addEventListener("change", () => {
      selectedTenor = tenorSelect.value;
      redraw();
    });
    periodSelect.addEventListener("change", () => {
      selectedPeriod = periodSelect.value;
      redraw();
    });

    redraw();
  }

  function wireHeaderControls() {
    document.querySelectorAll(".region-btn[data-region]").forEach((button) => {
      button.addEventListener("click", () => {
        const region = button.getAttribute("data-region");
        const params = new URLSearchParams(window.location.search);
        params.set("region", region);
        if (!params.get("reference_date")) {
          params.set("reference_date", pageData.reference_date);
        }
        if (typeof window.setLocationSearch === "function") {
          window.setLocationSearch(params.toString());
        } else {
          window.location.search = params.toString();
        }
      });
    });

    const form = document.getElementById("bond-auction-date-form");
    const dateInput = document.getElementById("reference_date");
    if (dateInput && form) {
      dateInput.addEventListener("change", () => {
        if (!dateInput.value) {
          return;
        }
        if (typeof window.submitFormWithPageLoader === "function") {
          window.submitFormWithPageLoader(form);
        } else {
          form.submit();
        }
      });
    }

    const lastButton = document.getElementById("lastBtn");
    if (lastButton && form && dateInput) {
      lastButton.addEventListener("click", () => {
        dateInput.value = defaultReferenceDate;
        if (typeof window.submitFormWithPageLoader === "function") {
          window.submitFormWithPageLoader(form);
        } else {
          form.submit();
        }
      });
    }
  }

  root.innerHTML = "";
  renderDayResults(root);
  renderLatestByTenor(root);
  renderHistoryChart(root);
  wireHeaderControls();
})();
