function formatPieReturnLabel(dailyReturn) {
  return `${dailyReturn >= 0 ? "+" : ""}${dailyReturn.toFixed(1)}%`;
}

function listPieCalloutEntries(slices, dataset, arcs) {
  const entries = [];
  arcs.forEach((arc, index) => {
    if (!arc || arc.hidden) {
      return;
    }
    const slice = slices[index];
    const value = dataset.data[index];
    if (!slice || typeof value !== "number" || value <= 0) {
      return;
    }
    const outerRadius = typeof arc.outerRadius === "number" ? arc.outerRadius : 0;
    const innerRadius = typeof arc.innerRadius === "number" ? arc.innerRadius : 0;
    if (!(outerRadius > 0)) {
      return;
    }
    const sliceAngle = Math.abs(arc.endAngle - arc.startAngle);
    if (sliceAngle < PIE_LABEL_MIN_ANGLE) {
      return;
    }
    const midAngle = (arc.startAngle + arc.endAngle) / 2;
    entries.push({
      arc,
      slice,
      midAngle,
      outerRadius,
      innerRadius,
      returnLabel: formatPieReturnLabel(slice.daily_return),
      labelName: slice.name,
    });
  });
  return entries;
}

function placePieCalloutAtRadius(callout, labelRadius, drawBounds) {
  callout.labelRadius = labelRadius;
  const rawX = callout.centerX + Math.cos(callout.midAngle) * labelRadius;
  const rawY = callout.centerY + Math.sin(callout.midAngle) * labelRadius;
  // Clamp to the full canvas (padding zone), not the doughnut chartArea,
  // so full-name labels can sit outside the pie.
  callout.labelX = Math.min(
    Math.max(rawX, drawBounds.left + PIE_CALLOUT_EDGE_PAD),
    drawBounds.right - PIE_CALLOUT_EDGE_PAD,
  );
  callout.labelY = Math.min(
    Math.max(rawY, drawBounds.top + PIE_CALLOUT_EDGE_PAD),
    drawBounds.bottom - PIE_CALLOUT_EDGE_PAD,
  );
}

function doPieCalloutsOverlap(leftCallout, rightCallout) {
  return (
    Math.hypot(
      leftCallout.labelX - rightCallout.labelX,
      leftCallout.labelY - rightCallout.labelY,
    ) < PIE_CALLOUT_MIN_GAP
  );
}

function resolvePieCalloutOverlapsOutward(callouts, drawBounds) {
  const baseExtra = PIE_LABEL_LINE_LENGTH + PIE_LABEL_TEXT_GAP;
  const maxRadiusByOuter = (outerRadius) =>
    outerRadius + baseExtra + PIE_CALLOUT_MAX_EXTRA_RADIUS;

  callouts.forEach((callout) => {
    placePieCalloutAtRadius(callout, callout.outerRadius + baseExtra, drawBounds);
  });

  for (let pass = 0; pass < 16; pass += 1) {
    let movedOutward = false;
    for (let leftIndex = 0; leftIndex < callouts.length; leftIndex += 1) {
      for (
        let rightIndex = leftIndex + 1;
        rightIndex < callouts.length;
        rightIndex += 1
      ) {
        const leftCallout = callouts[leftIndex];
        const rightCallout = callouts[rightIndex];
        if (!doPieCalloutsOverlap(leftCallout, rightCallout)) {
          continue;
        }
        // On overlap, push the nearer label further out — never inward.
        const nearerCallout =
          leftCallout.labelRadius <= rightCallout.labelRadius
            ? leftCallout
            : rightCallout;
        const nextRadius = nearerCallout.labelRadius + PIE_CALLOUT_RADIUS_STEP;
        if (nextRadius > maxRadiusByOuter(nearerCallout.outerRadius)) {
          continue;
        }
        placePieCalloutAtRadius(nearerCallout, nextRadius, drawBounds);
        movedOutward = true;
      }
    }
    if (!movedOutward) {
      break;
    }
  }
}

function measureMaxPieLabelWidth(ctx, names) {
  ctx.save();
  ctx.font = "bold 11px sans-serif";
  let maxWidth = 0;
  names.forEach((name) => {
    maxWidth = Math.max(maxWidth, ctx.measureText(String(name || "")).width);
  });
  ctx.restore();
  return maxWidth;
}

function computePieCalloutPadding(ctx, sliceNames) {
  const maxLabelWidth = measureMaxPieLabelWidth(ctx, sliceNames);
  // Reserve room outside the doughnut so full names fit on the canvas.
  const side = Math.ceil(
    PIE_LABEL_LINE_LENGTH +
      PIE_LABEL_TEXT_GAP +
      PIE_LABEL_LINE_TO_TEXT_GAP +
      maxLabelWidth +
      PIE_CALLOUT_EDGE_PAD +
      8,
  );
  const vertical = Math.ceil(
    PIE_LABEL_LINE_LENGTH + PIE_LABEL_TEXT_GAP + PIE_CALLOUT_EDGE_PAD + 14,
  );
  return { top: vertical, right: side, bottom: vertical, left: side };
}

function syncPieFitLayout(chart, sliceNames) {
  // Must run outside Chart.js layout — mutating options inside beforeLayout
  // trips the options proxy and stack-overflows on update/click.
  const nextPadding = computePieCalloutPadding(chart.ctx, sliceNames);
  const prev = chart.options.layout?.padding || {};
  if (
    prev.top === nextPadding.top &&
    prev.right === nextPadding.right &&
    prev.bottom === nextPadding.bottom &&
    prev.left === nextPadding.left &&
    chart.options.radius === "100%"
  ) {
    return;
  }
  chart.options.layout = {
    ...(chart.options.layout || {}),
    padding: nextPadding,
  };
  chart.options.radius = "100%";
}

function drawPieOutsideCallout(ctx, callout) {
  const edgeX = callout.centerX + Math.cos(callout.midAngle) * callout.outerRadius;
  const edgeY = callout.centerY + Math.sin(callout.midAngle) * callout.outerRadius;
  const elbowX =
    callout.centerX +
    Math.cos(callout.midAngle) * (callout.outerRadius + PIE_LABEL_LINE_LENGTH);
  const elbowY =
    callout.centerY +
    Math.sin(callout.midAngle) * (callout.outerRadius + PIE_LABEL_LINE_LENGTH);

  ctx.beginPath();
  ctx.moveTo(edgeX, edgeY);
  ctx.lineTo(elbowX, elbowY);
  if (Math.abs(callout.labelY - elbowY) > 1 || Math.abs(callout.labelX - elbowX) > 1) {
    ctx.lineTo(callout.labelX, callout.labelY);
  }
  ctx.strokeStyle = "#64748b";
  ctx.lineWidth = 1;
  ctx.stroke();

  const textX =
    callout.labelX +
    (callout.isRight ? PIE_LABEL_LINE_TO_TEXT_GAP : -PIE_LABEL_LINE_TO_TEXT_GAP);
  ctx.fillStyle = PIE_OUTSIDE_LABEL_COLOR;
  ctx.textAlign = callout.isRight ? "left" : "right";
  ctx.textBaseline = "middle";
  ctx.font = "bold 11px sans-serif";
  ctx.fillText(callout.labelName, textX, callout.labelY);
}

function drawPieInnerReturnValue(ctx, callout) {
  const radius =
    callout.innerRadius + (callout.outerRadius - callout.innerRadius) * 0.55;
  const x = callout.centerX + Math.cos(callout.midAngle) * radius;
  const y = callout.centerY + Math.sin(callout.midAngle) * radius;
  ctx.fillStyle = PIE_INNER_VALUE_COLOR;
  ctx.font = "bold 13px sans-serif";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(callout.returnLabel, x, y);
}

const sectorPieSliceLabelsPlugin = {
  id: "sectorPieSliceLabels",
  afterDatasetsDraw(chart) {
    const slices = chart._sectorAnalysisSlices;
    const dataset = chart.data.datasets[0];
    const chartArea = chart.chartArea;
    if (!slices || !dataset || !Array.isArray(dataset.data) || !chartArea) {
      return;
    }
    const meta = chart.getDatasetMeta(0);
    if (!meta || !Array.isArray(meta.data)) {
      return;
    }
    const entries = listPieCalloutEntries(slices, dataset, meta.data);
    if (!entries.length) {
      return;
    }
    // The first visible arc carries the shared doughnut center.
    const centerX = entries[0].arc.x;
    const centerY = entries[0].arc.y;
    const callouts = entries.map((entry) => ({
      ...entry,
      centerX,
      centerY,
      isRight: Math.cos(entry.midAngle) >= 0,
      labelRadius: entry.outerRadius + PIE_LABEL_LINE_LENGTH + PIE_LABEL_TEXT_GAP,
      labelX: 0,
      labelY: 0,
    }));
    const drawBounds = {
      left: 0,
      right: chart.width,
      top: 0,
      bottom: chart.height,
    };
    resolvePieCalloutOverlapsOutward(callouts, drawBounds);
    const { ctx } = chart;
    ctx.save();
    callouts.forEach((callout) => {
      drawPieOutsideCallout(ctx, callout);
      drawPieInnerReturnValue(ctx, callout);
    });
    ctx.restore();
  },
};

const topMoversBarLabelsPlugin = {
  id: "topMoversBarLabels",
  afterDatasetsDraw(chart) {
    const topMovers = chart._sectorAnalysisTopMovers;
    const meta = chart.getDatasetMeta(0);
    if (!topMovers || !meta || !Array.isArray(meta.data)) {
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
      const mover = topMovers[index];
      if (!mover) {
        return;
      }
      const barLeft = Math.min(bar.x, bar.base);
      const barRight = Math.max(bar.x, bar.base);
      if (barRight - barLeft < 36) {
        return;
      }
      const returnLabel = formatPieReturnLabel(mover.daily_return);
      ctx.fillText(returnLabel, (barLeft + barRight) / 2, bar.y);
    });
    ctx.restore();
  },
};

