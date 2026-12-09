/**
 * Comparison-period presets for recap date forms.
 * Frontend-only: fills Target / Previous date inputs then submits the GET form.
 * Business days follow weekday calendar (Mon–Fri), matching pandas BDay.
 */
(function (global) {
  const PERIOD_DAY = "day";
  const PERIOD_WEEK = "week";
  const PERIOD_MONTH = "month";
  const PERIOD_YEAR = "year";
  const PERIOD_CUSTOM = "custom";

  function parseISODate(iso) {
    const [year, month, day] = iso.split("-").map(Number);
    return new Date(year, month - 1, day);
  }

  function formatISODate(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, "0");
    const day = String(date.getDate()).padStart(2, "0");
    return `${year}-${month}-${day}`;
  }

  function isWeekday(date) {
    const day = date.getDay();
    return day !== 0 && day !== 6;
  }

  function addBusinessDays(from, count) {
    const result = new Date(from.getFullYear(), from.getMonth(), from.getDate());
    const step = count < 0 ? -1 : 1;
    let remaining = Math.abs(count);
    while (remaining > 0) {
      result.setDate(result.getDate() + step);
      if (isWeekday(result)) {
        remaining -= 1;
      }
    }
    return result;
  }

  function lastBusinessDayOnOrBefore(date) {
    const result = new Date(date.getFullYear(), date.getMonth(), date.getDate());
    while (!isWeekday(result)) {
      result.setDate(result.getDate() - 1);
    }
    return result;
  }

  function shiftCalendarMonths(date, months) {
    const year = date.getFullYear();
    const month = date.getMonth() + months;
    const day = date.getDate();
    const lastDayOfTargetMonth = new Date(year, month + 1, 0).getDate();
    return new Date(year, month, Math.min(day, lastDayOfTargetMonth));
  }

  function shiftCalendarYears(date, years) {
    const year = date.getFullYear() + years;
    const month = date.getMonth();
    const day = date.getDate();
    const lastDayOfTargetMonth = new Date(year, month + 1, 0).getDate();
    return new Date(year, month, Math.min(day, lastDayOfTargetMonth));
  }

  /**
   * @param {string} referenceIso
   * @param {string} period
   * @returns {string | null} Previous date as YYYY-MM-DD, or null for Custom.
   */
  function computePreviousDateIso(referenceIso, period) {
    if (!referenceIso || period === PERIOD_CUSTOM) {
      return null;
    }
    const target = parseISODate(referenceIso);
    switch (period) {
    case PERIOD_DAY:
      return formatISODate(addBusinessDays(target, -1));
    case PERIOD_WEEK:
      return formatISODate(
        new Date(target.getFullYear(), target.getMonth(), target.getDate() - 7),
      );
    case PERIOD_MONTH:
      return formatISODate(
        lastBusinessDayOnOrBefore(shiftCalendarMonths(target, -1)),
      );
    case PERIOD_YEAR:
      return formatISODate(
        lastBusinessDayOnOrBefore(shiftCalendarYears(target, -1)),
      );
    default:
      return null;
    }
  }

  /**
   * @param {string} period
   * @param {string} [referenceIso] Current target; defaults to the Target input / default as-of.
   * @returns {{ referenceDate: string, previousDate: string } | null}
   */
  function computeComparisonDates(period, referenceIso) {
    if (period === PERIOD_CUSTOM) {
      return null;
    }
    const referenceDateInput = document.getElementById("reference_date");
    const referenceDate =
      referenceIso ||
      (referenceDateInput && referenceDateInput.value) ||
      global.defaultReferenceDate;
    if (!referenceDate) {
      return null;
    }
    const previousDate = computePreviousDateIso(referenceDate, period);
    if (!previousDate) {
      return null;
    }
    return {
      referenceDate,
      previousDate,
    };
  }

  /**
   * True when previous is exactly one business day before reference (day comparison).
   * @param {string} referenceIso
   * @param {string} previousIso
   * @returns {boolean}
   */
  function isDayOverDayComparison(referenceIso, previousIso) {
    if (!referenceIso || !previousIso) {
      return false;
    }
    return computePreviousDateIso(referenceIso, PERIOD_DAY) === previousIso;
  }

  /**
   * @param {string} referenceIso
   * @returns {string} Previous business day as YYYY-MM-DD.
   */
  function previousBusinessDayIso(referenceIso) {
    return computePreviousDateIso(referenceIso, PERIOD_DAY);
  }

  function getComparisonPeriodSelect(selectId) {
    return document.getElementById(selectId || "comparisonPeriod");
  }

  function getSelectedPeriod(selectId) {
    const select = getComparisonPeriodSelect(selectId);
    if (!select || !select.value) {
      return PERIOD_DAY;
    }
    return select.value;
  }

  function setSelectedPeriod(period, selectId) {
    const select = getComparisonPeriodSelect(selectId);
    if (select) {
      select.value = period;
    }
  }

  function submitForm(formSelector, select) {
    const form =
      (formSelector && document.querySelector(formSelector)) ||
      (select && select.closest("form")) ||
      document.querySelector(".header-date-form");
    if (!form) {
      return;
    }
    if (typeof window.submitFormWithPageLoader === "function") {
      window.submitFormWithPageLoader(form);
    } else {
      form.submit();
    }
  }

  /**
   * Sync Previous from the active Compared-to preset and the Target date.
   * No-op when Compared to is Custom.
   * @param {{ selectId?: string }} [options]
   * @returns {boolean} True when Previous was updated.
   */
  function syncPreviousDateFromSelectedPeriod(options) {
    const opts = options || {};
    const period = getSelectedPeriod(opts.selectId);
    if (period === PERIOD_CUSTOM) {
      return false;
    }
    const referenceDateInput = document.getElementById("reference_date");
    const previousDateInput = document.getElementById("previous_date");
    if (!referenceDateInput || !previousDateInput || !referenceDateInput.value) {
      return false;
    }
    const previousDate = computePreviousDateIso(
      referenceDateInput.value,
      period,
    );
    if (!previousDate) {
      return false;
    }
    previousDateInput.value = previousDate;
    return true;
  }

  /**
   * @param {{ formSelector?: string, selectId?: string }} [options]
   */
  function initializeComparisonPeriodSelect(options) {
    const opts = options || {};
    const select = getComparisonPeriodSelect(opts.selectId);
    if (!select) {
      return;
    }

    select.addEventListener("change", function onComparisonPeriodChange() {
      const period = select.value;
      if (!period) {
        return;
      }
      if (period === PERIOD_CUSTOM) {
        return;
      }

      const dates = computeComparisonDates(period);
      if (!dates) {
        return;
      }

      const referenceDateInput = document.getElementById("reference_date");
      const previousDateInput = document.getElementById("previous_date");
      if (!referenceDateInput || !previousDateInput) {
        return;
      }

      // Keep the chosen Target; only Previous follows the Compared-to preset.
      previousDateInput.value = dates.previousDate;
      submitForm(opts.formSelector, select);
    });
  }

  /**
   * Wire Target / Previous date inputs for recap pages.
   * Target change recalculates Previous from the sticky Compared-to preset.
   * Previous change switches Compared to to Custom.
   * @param {{ formSelector?: string, selectId?: string }} [options]
   */
  function initializeRecapDateInputs(options) {
    const opts = options || {};
    const referenceDateInput = document.getElementById("reference_date");
    const previousDateInput = document.getElementById("previous_date");
    if (!referenceDateInput || !previousDateInput) {
      return;
    }

    referenceDateInput.addEventListener("change", () => {
      if (!referenceDateInput.value) {
        return;
      }
      syncPreviousDateFromSelectedPeriod(opts);
      submitForm(opts.formSelector, getComparisonPeriodSelect(opts.selectId));
    });

    previousDateInput.addEventListener("change", () => {
      if (!previousDateInput.value) {
        return;
      }
      setSelectedPeriod(PERIOD_CUSTOM, opts.selectId);
      submitForm(opts.formSelector, getComparisonPeriodSelect(opts.selectId));
    });
  }

  global.ComparisonPeriod = {
    PERIOD_DAY,
    PERIOD_WEEK,
    PERIOD_MONTH,
    PERIOD_YEAR,
    PERIOD_CUSTOM,
    computeComparisonDates,
    computePreviousDateIso,
    isDayOverDayComparison,
    previousBusinessDayIso,
    getSelectedPeriod,
    setSelectedPeriod,
    syncPreviousDateFromSelectedPeriod,
    initializeComparisonPeriodSelect,
    initializeRecapDateInputs,
  };
})(window);
