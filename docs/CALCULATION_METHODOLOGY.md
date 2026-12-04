# Calculation Methodology

Formulas used for sector analysis, economic-indicator display transforms,
fixed-income price / yield helpers, market-recap materiality, yield-curve
shape, and FX peer-basket metrics.
Probability-matrix futures math lives separately in [`PROBABILITY_MATRIX_METHODOLOGY.md`](PROBABILITY_MATRIX_METHODOLOGY.md). Indicator catalog / units live in [`ECONOMIC_INDICATORS.md`](ECONOMIC_INDICATORS.md). Auction field mapping (which published rate / price lands where) lives in [`BOND_AUCTION_CONVENTIONS.md`](BOND_AUCTION_CONVENTIONS.md). How LLM recap context *uses* these fields: [`market_analysis/llm/instructions/recap_system.md`](../market_analysis/llm/instructions/recap_system.md) and [`market_analysis/llm/skills/market-analysis.md`](../market_analysis/llm/skills/market-analysis.md).

Code references:

- Sector day aggregates (ingest): `market_overview/services/sector_analysis.py`
- Single-name weights (scrapers): `market_overview/services/scrapers/weights/`
- Sector page payload (UI): `data_visualization/services/sector_analysis.py`
- Generic series helpers: `core/services/calculations/time_series.py`
- Fixed-income bill price / bond yield: `core/services/calculations/fixed_income.py`
- Magnitude math (z-score / abs percentile / bands): `core/services/calculations/statistical_analysis.py`
- FX peer-basket math: `core/services/calculations/fx_metrics.py`
- FX session metrics + heatmap (UI): `data_visualization/services/market_recap/`
- Recap materiality wiring: `market_analysis/services/llm_market_recap/market_technical.py`
- Indicator mode maps: `data_visualization/services/time_series.py`
- Rel / Contr (charts): `data_visualization/services/economic_charts/indicator_breakdown.py`
- Rel / Contr (recap UI): `data_visualization/static/data_visualization/js/economic_recap/`

## Contents

1. [As-of date (shared convention)](#1-as-of-date-shared-convention)
2. [Sector analysis](#2-sector-analysis)
   1. [Single-name day inputs](#21-single-name-day-inputs)
   2. [Subsector day aggregates](#22-subsector-day-aggregates)
   3. [Sector day aggregates](#23-sector-day-aggregates)
   4. [Holding-period return (Best / Worst performers)](#24-holding-period-return-best--worst-performers)
3. [Economic indicators — stored levels](#3-economic-indicators--stored-levels)
4. [Economic indicators — period-over-period modes](#4-economic-indicators--period-over-period-modes)
5. [Economic indicators — YTD modes](#5-economic-indicators--ytd-modes)
   1. [YTD ladder (cumulative sum)](#51-ytd-ladder-cumulative-sum)
   2. [YTD display modes](#52-ytd-display-modes)
6. [Economic indicators — vsGDP](#6-economic-indicators--vsgdp)
7. [Economic indicators — Share (Rel) / Contribution (Contr)](#7-economic-indicators--share-rel--contribution-contr)
   1. [Share — Rel modes](#71-share--rel-modes)
   2. [Contribution — Contr modes](#72-contribution--contr-modes)
   3. [YTD Rel / Contr](#73-ytd-rel--contr)
   4. [Worked mini-example](#74-worked-mini-example)
8. [Fixed income — bills and annual coupon bonds](#8-fixed-income--bills-and-annual-coupon-bonds)
   1. [ACT/360 prepaid bill → clean price](#81-act360-prepaid-bill--clean-price)
   2. [Annual Act/Act ICMA bond yield from clean price](#82-annual-actact-icma-bond-yield-from-clean-price)
   3. [Newton yield solve](#83-newton-yield-solve)
9. [Market chart period windows (equities / rates UI)](#9-market-chart-period-windows-equities--rates-ui)
10. [Worked examples](#10-worked-examples)
11. [Historical materiality (DoD magnitude)](#11-historical-materiality-dod-magnitude)
12. [Yield curve shape](#12-yield-curve-shape)
13. [FX peer-basket metrics](#13-fx-peer-basket-metrics)

---

## 1. As-of date (shared convention)

Many pages expose a single **as-of** (or section) date at the top. That date is always the **end** of any trailing or YTD window — never the start.

Choosing a past as-of rewinds the whole view to that moment: day pies, contributions, best/worst ranks, and history charts all use data through that end date. Sector history lookback is `SECTOR_ANALYSIS_HISTORY_CALENDAR_DAYS` (400) so YTD windows remain available late in the year.

| Symbol | Meaning |
| --- | --- |
| \(T\) | As-of / section end date (trading day when equity data is used) |
| \(P_t\) | Price (or index level) at the close of trading day \(t\) |
| \(r_t\) | Simple daily return in **percent** for day \(t\): \(r_t = (P_t / P_{t-1} - 1) \times 100\) |

---

## 2. Sector analysis

### 2.1 Single-name day inputs

| Symbol | Meaning |
| --- | --- |
| \(i\) | One equity (ticker) in the index |
| \(P_{i,t}\) | Close price of name \(i\) on trading day \(t\) |
| \(r_{i,T}\) | Simple day return of name \(i\) on as-of day \(T\), in **percent** |
| \(w_i\) | Name \(i\)’s **share of the equity index**, stored in **percent** (sum ≈ 100 across the index). Scraped once per ingest window and reused for every day in that window |
| \(c_i\) | Name \(i\)’s **contribution** to the index day move, in percentage points (pp) |

#### Where \(w_i\) comes from

We do **not** derive weights from prices or free-float market caps in this repo. Each ingest scrapes a published **percent weight** per ticker from a source that already tracks that index (or a close ETF proxy), maps symbols onto our Yahoo catalog tickers, and joins those weights to the single-name catalog. Missing catalog tickers are reported; weights are **not** renormalized to force a sum of 100.

| Equity index | Source | What we read as \(w_i\) | Code |
| --- | --- | --- | --- |
| **S&P 500 (SPX)** | iShares **IVV** latest-holdings CSV | Equity rows’ `Market Weight` (percent of the fund) | `market_overview/services/scrapers/weights/ivv.py` |
| **CAC 40** | whichindex CAC 40 constituents page | Constituent weight column (percent of the index proxy) | `market_overview/services/scrapers/weights/cac.py` |
| **Nikkei 225** | Official Nikkei weight CSV | `Weight` cell (e.g. `1.5067%` → `1.5067`) | `market_overview/services/scrapers/weights/nikkei.py` |

For a multi-day ingest window, weights are scraped **once** and reused on every trading day in that window (returns still vary by day).

For each ticker on day \(T\):

\[
r_{i,T} = \Big(\frac{P_{i,T}}{P_{i,T-1}} - 1\Big) \times 100
\]

| Quantity | Formula | Unit | Meaning |
| --- | --- | --- | --- |
| Name share | \(w_i\) (scraped; see table above) | % of index | Slice of the benchmark that name represents |
| Name contribution | \(c_i = (w_i / 100) \cdot r_{i,T}\) | percentage points (pp) of index | How many pp that name adds to the index day move |

Identity linking share, return, and contribution:

\[
c_i = \underbrace{\frac{w_i}{100}}_{\text{share as a fraction}} \times r_{i,T}
\qquad\Longleftrightarrow\qquad
r_{i,T} = \frac{c_i}{w_i / 100}\quad(w_i \neq 0)
\]

So a 2% weight name up 5% contributes \(0.02 \times 5 = 0.10\) pp to the index.

### 2.2 Subsector day aggregates

For names \(i\) in one (sector, subsector) bucket:

| Symbol | Meaning |
| --- | --- |
| \(W\) | Subsector share of the index (%) — sum of member weights |
| \(R\) | Share-weighted average day return of the subsector (%) |
| \(C\) | Subsector contribution to the index day move (pp) |

\[
W = \sum_i w_i
\]

\[
R = \frac{\sum_i w_i \, r_{i,T}}{W}
\]

\[
C = \sum_i c_i = \sum_i \frac{w_i}{100} \, r_{i,T}
\]

Also \(C = (W / 100) \cdot R\) when \(W > 0\) (same algebra as the name-level identity).

**Top 3 equities** inside a subsector: largest \(|c_i|\) (contribution magnitude), not largest \(|r_{i,T}|\) and not largest \(w_i\).

### 2.3 Sector day aggregates

Roll up stored subsector aggregates the same way (share-weighted return; contributions add). Here \(s\) indexes subsectors inside one sector:

\[
W_{\text{sector}} = \sum_s W_s,
\quad
R_{\text{sector}} = \frac{\sum_s W_s R_s}{W_{\text{sector}}},
\quad
C_{\text{sector}} = \sum_s C_s
\]

Pies use **share** \(W\) / \(W_{\text{sector}}\) for slice size and color from **daily return** \(R\). Tooltips also show contribution \(C\). Line / history points store \(R_{\text{sector}}\) per date.

### 2.4 Holding-period return (Best / Worst performers)

Best / Worst are ranked on **pure return** over a window — **not** contribution-weighted.

| Symbol | Meaning |
| --- | --- |
| \(t_0\) | Window **start** trading day (see table below) |
| \(T\) | Window **end** (page as-of date) |
| \(P_t\) | Sector (or name) close / level on day \(t\) |
| \(r_t\) | Stored simple daily return in percent on day \(t\) |
| \(R_{[t_0, T]}\) | Holding-period return from after \(t_0\) through \(T\), in percent |
| \(I_t\) | Rebased history index level on day \(t\) (\(I_{t_0} = 100\)) |

Definition (price form):

\[
R_{[t_0, T]} = \Big(\frac{P_T}{P_{t_0}} - 1\Big) \times 100
\]

Equivalent form from stored daily percent returns \(r_t\) on trading days **after** \(t_0\) through \(T\):

\[
R_{[t_0, T]} = \Bigg(\prod_{t \in (t_0, T]} \Big(1 + \frac{r_t}{100}\Big) - 1\Bigg) \times 100
\]

Missing \(r_t\) for a sector on a day → skip that day in that sector’s product only (do not treat as 0).

#### Window start \(t_0\) (end is always \(T\))

Week / Month are **trailing**, not WTD / MTD.

| Toggle | \(t_0\) | Notes |
| --- | --- | --- |
| **Week** | Last trading day on or before \(T - 7\) calendar days | Trailing ~1 week |
| **Month** | Last trading day on or before \(T - 1\) calendar month (`relativedelta(months=-1)`) | Trailing ~1 month; equivalent to \(P_T / P_{T-1\text{ month}} - 1\) |
| **YTD** | Last trading day of the **previous calendar year** (or first available trading day of the current year if that close is missing) | Calendar year-to-date through \(T\) |

**Best 3** = highest \(R_{[t_0,T]}\). **Worst 3** = lowest \(R_{[t_0,T]}\). The merged bar chart shows Best (highest at top) then Worst (best-of-worst at top of that block, worst-of-worst at the bottom).

Week / Month / YTD / **Period** controls are **independent per bottom card** (default **YTD**). Period uses a picked start date as \(t_0\) (end remains the page as-of). The performers history chart and the historical multi-select chart both rebase to an **index of 100 at \(t_0\)**, then compound each later daily return:

\[
I_{t_0} = 100,
\qquad
I_t = 100 \times \prod_{u \in (t_0, t]} \Big(1 + \tfrac{r_u}{100}\Big)
\]

Changing the section as-of date moves \(T\); Week / Month / YTD recompute from that new end point. The page payload is Redis-cached (versioned by stored move / earnings state).

---

## 3. Economic indicators — stored levels

Published values are stored as **raw levels** (amounts, indexes, rates, …). Display modes are transforms of those levels. Flow vs stock and SAAR vs period-level conventions are documented in [`ECONOMIC_INDICATORS.md`](ECONOMIC_INDICATORS.md).

| Symbol | Meaning |
| --- | --- |
| \(x_t\) | Stored published level of the indicator at period \(t\) (the raw amount, index, or rate) |
| \(x_{t-k}\) | Same series’ level at the **exact** calendar period \(k\) months earlier (`period - relativedelta(months=k)`) |
| \(k\) | Lookback in **calendar months** between the two periods being compared |
| \(\rho\) | Annualization exponent (`annualized_ratio` in code). For quarterly SAAR-style change, \(\rho = 4\) |

Gaps are not bridged by “previous available observation”: if \(x_{t-k}\) is missing, that change point is dropped.

Generic change helper (`calculate_value_change`):

| Type | Formula | What it measures |
| --- | --- | --- |
| Absolute | \(x_t - x_{t-k}\) | Level difference in the same unit as \(x\) |
| Percent | \((x_t / x_{t-k} - 1) \times 100\) | Percent change of the level |
| BPS | \((x_t - x_{t-k}) \times 100\) | Basis points; used when \(x\) is already a percent rate |
| Annualized percent | \(\big((x_t / x_{t-k})^{\rho} - 1\big) \times 100\) | Compounded change scaled to an annual rate |

---

## 4. Economic indicators — period-over-period modes

Each mode picks \(k\) (and optionally \(\rho\)) and applies the matching change type from §3 to the stored levels \(x\).

| Mode | Lookback \(k\) (months) | Metric |
| --- | --- | --- |
| **Raw** | — | The stored level itself: \(x_t\) |
| **MoM** | 1 | Percent change vs the prior month |
| **QoQ** | 3 | Percent change vs the period 3 months earlier |
| **QoQy** | 3 | Annualized percent with \(\rho = 4\) (quarterly SAAR-style) |
| **YoY** | 12 | Percent change vs the same calendar month / quarter one year earlier |

Annual-frequency series treat QoQ / QoQy like YoY (\(k = 12\)).

---

## 5. Economic indicators — YTD modes

### 5.1 YTD ladder (cumulative sum)

For flow-style series, build a **running calendar year-to-date sum** \(S_t\): the sum of period levels from the start of the calendar year through period \(t\).

| Symbol | Meaning |
| --- | --- |
| \(x_{\tau}\) | Stored (or period-amount) level at each ladder step \(\tau\) in the year |
| \(S_t\) | YTD cumulative sum through period \(t\): \(S_t = \sum_{\tau \in \text{year through } t} x_{\tau}\) |
| \(S_{y,m}\) | Same idea labeled by calendar year \(y\) and month stamp \(m\) (e.g. \(S_{2026,11}\) = Jan–Nov 2026 cumulative) |

Step size depends on publication frequency:

| Frequency | Step (months) | Expected months in year |
| --- | --- | --- |
| Monthly | 1 | Jan, Feb, … |
| Quarterly | 3 | Jan, Apr, Jul, Oct |
| Annual | 12 | Jan only |

Rules:

- Sum starts at period 1 of each calendar year and must stay **contiguous**.
- A missing / out-of-order period **stops** that year (later months are not added).
- Each point keeps its own period date; the value is the cumulative sum through that period.

SAAR / annualized quarterly levels are converted to **period amounts** (÷4) before YTD summing when the mode needs period flows.

### 5.2 YTD display modes

| Mode | Math |
| --- | --- |
| **YTDRaw** | The YTD cumulative level itself: \(S_t\) |
| **YTDYoY** | Percent change of this year’s YTD sum vs the same YTD stamp one year earlier: \((S_{y,m} / S_{y-1,m} - 1) \times 100\) |
| **YTDvsGDP** | \(S^{\text{outstanding}}_t / S^{\text{GDP}}_t \times 100\) after unit alignment; SAAR legs converted to period amounts before summing |

---

## 6. Economic indicators — vsGDP

| Symbol | Meaning |
| --- | --- |
| \(\text{outstanding}_t\) | Level of the series being compared to GDP at period \(t\) (after K/M/B alignment and any annualization scaling below) |
| \(\text{GDP}_t\) | Matching GDP level at the same period \(t\) (same unit alignment / scaling rules) |

\[
\text{vsGDP}_t = \frac{\text{outstanding}_t}{\text{GDP}_t} \times 100
\]

After aligning K/M/B magnitudes. Annualization:

| Outstanding | GDP | Scaling |
| --- | --- | --- |
| Stock | Period-level quarterly GDP | ×4 GDP |
| Stock | SAAR / annualized GDP | No ×4 |
| Flow, period level | SAAR GDP | ×4 flow |
| Flow, SAAR or annual | SAAR / annualized GDP | No ×4 |
| Flow, SAAR or annual | Period-level quarterly GDP | ×4 GDP |

Annual-frequency **flows** use a calendar-year GDP denominator: **sum** of quarters for period-level GDP; **mean** of quarterly SAAR for SAAR GDP. Stocks are never ×4’d.

---

## 7. Economic indicators — Share (Rel) / Contribution (Contr)

Used when a **child** series sits under a **parent** (e.g. Real GDP components, expenditure shares). Amount magnitudes (K / M / B) are aligned before dividing. Periods with missing child, missing parent, or parent level \(0\) are skipped.

| Symbol | Meaning |
| --- | --- |
| \(x^{\text{child}}_t\) | Child series level at period \(t\) (component / subcategory) |
| \(x^{\text{parent}}_t\) | Parent series level at period \(t\) (aggregate the child belongs to) |
| \(k\) | Lookback in calendar months (same convention as §3–§4) |

### 7.1 Share — Rel modes

Share answers: *what fraction of the parent is this child at time \(t\)?*

\[
\text{Share}_t = \frac{x^{\text{child}}_t}{x^{\text{parent}}_t} \times 100
\]

| Property | Detail |
| --- | --- |
| Unit | Percent of parent (not pp of growth) |
| Modes | Rel QoQ, Rel YoY, YTDRelQoQ, YTDRelYoY |
| Level math | Always the same ratio above — QoQ / YoY only pick the calendar lookback used when the UI shows Current vs Previous share |
| Composition pies | Same share formula on overlapping periods (charts); annual pies keep January-stamped year totals only |

Lookback \(k\) for Current / Previous share comparison:

| Variant | \(k\) (months) |
| --- | --- |
| QoQ | 3 (annual-frequency series: treat like YoY, \(k = 12\)) |
| YoY | 12 |

### 7.2 Contribution — Contr modes

Contribution answers: *how many percentage points of the parent’s prior level does the child’s change over the lookback explain?*

\[
\text{Contr}_t = \frac{x^{\text{child}}_t - x^{\text{child}}_{t-k}}{\lvert x^{\text{parent}}_{t-k}\rvert} \times 100
\]

| Property | Detail |
| --- | --- |
| Unit | Percentage points (pp) of the prior parent level |
| Modes | Contr QoQ, Contr YoY, YTDContrQoQ, YTDContrYoY |
| Lookback \(k\) | Same table as Rel (3 for QoQ, 12 for YoY) |
| Requires | Both child and parent observed at \(t\) **and** at \(t-k\) |

Economic Charts Rel/Contr line transforms use the signed prior parent in the denominator when nonzero; Economic Recap uses \(\lvert x^{\text{parent}}_{t-k}\rvert\) so a negative parent level (e.g. some net-export windows) does not flip the contribution sign spuriously.

### 7.3 YTD Rel / Contr

For YTDRel* / YTDContr*:

1. Convert SAAR / annualized quarterly **flows** to period amounts when needed.
2. Build a **calendar YTD cumulative sum** \(S^{\text{child}}\) and \(S^{\text{parent}}\) (same ladder rules as §5).
3. Apply the Share or Contr formula with \(x^{\text{child}} \leftarrow S^{\text{child}}\) and \(x^{\text{parent}} \leftarrow S^{\text{parent}}\) (Contr still uses lookback \(k\) on those YTD series).

### 7.4 Worked mini-example

Parent GDP \(x^{\text{parent}} = 100\), child GFCF \(x^{\text{child}} = 20\) → Share \(= 20\%\).

One quarter later: \(x^{\text{child}}_t = 22\), \(x^{\text{parent}}_{t-k} = 100\), \(k = 3\):

\[
\text{Contr} = \frac{22 - 20}{100} \times 100 = 2\text{ pp}
\]

---

## 8. Fixed income — bills and annual coupon bonds

Helpers in `core/services/calculations/fixed_income.py`. Auction scrapers call
these when a source publishes a rate that must become a clean price, or a clean
price that must become a yield (see [`BOND_AUCTION_CONVENTIONS.md`](BOND_AUCTION_CONVENTIONS.md)).

### 8.1 ACT/360 prepaid bill → clean price

Short bills quoted as a **prepaid ACT/360 money-market rate** (e.g. French BTF)
convert to a clean price per 100 face.

| Symbol | Meaning |
| --- | --- |
| \(r\) | Money-market rate in **percent** |
| \(d\) | Exact calendar day count from settlement to maturity (ACT/360 numerator) |
| \(P\) | Clean price per 100 face |

\[
P = \frac{100}{1 + \dfrac{r}{100}\cdot\dfrac{d}{360}}
\]

Rounded commercially to **7** decimal places
(`get_act_360_bill_clean_price_pct_from_rate`).

### 8.2 Annual Act/Act ICMA bond yield from clean price

For annual fixed-coupon bonds (usual OAT convention), solve the flat annually
compounded yield so the discounted cashflows match **dirty** price. Mirrors
QuantLib `bondYield(cleanPrice, ActualActual(ISMA), Compounded, Annual)`
(`get_annual_bond_yield_pct_from_clean_price`).

| Symbol | Meaning |
| --- | --- |
| \(P_{\text{clean}}\) | Clean price per 100 face |
| \(c\) | Annual coupon rate in **percent** (coupon cash amount on 100 face is \(c\)) |
| \(t_s\) | Settlement date |
| \(t_m\) | Maturity date (also the final coupon / redemption date) |
| \(t_0\) | Previous coupon anniversary (strictly before settlement) |
| \(t_1, t_2, \ldots, t_n\) | Remaining annual coupon dates strictly after settlement; \(t_n = t_m\) |
| \(AI\) | Accrued interest from \(t_0\) to \(t_s\) |
| \(P_{\text{dirty}}\) | Dirty price: \(P_{\text{clean}} + AI\) |
| \(y\) | Flat annually compounded yield as a **decimal** (code returns \(y \times 100\) percent) |
| \(CF_i\) | Cashflow on date \(t_i\): coupon \(c\) on each date; final cashflow also adds 100 redemption |

**Day-count (Act/Act ICMA, annual frequency).** Inside one coupon period
\([t_{i-1}, t_i]\), a stub from \(a\) to \(b\) has year fraction:

\[
w(a,b; t_{i-1}, t_i) = \frac{(b - a)\text{ in days}}{(t_i - t_{i-1})\text{ in days}}
\]

**Accrued interest** on 100 face:

\[
AI = c \cdot w(t_0, t_s; t_0, t_1)
\]

**Dirty price from a trial yield.** Let
\(w_1 = w(t_s, t_1; t_0, t_1)\) be the stub fraction from settlement to the
next coupon. Discount remaining cashflows at flat annual compounding:

\[
P_{\text{dirty}}(y) =
\sum_{i=1}^{n}
\frac{CF_i}{(1 + y)^{\,w_1 + (i-1)}}
\]

No curve bootstrap or spline — one constant yield discounts every cashflow.
The unknown is \(y\) such that \(P_{\text{dirty}}(y)\) equals the target dirty
price; that root is found with Newton’s method (§8.3).

### 8.3 Newton yield solve

Target dirty price:

\[
P^{\star} = P_{\text{clean}} + AI
\]

Define the pricing error as a function of the trial yield \(y\):

\[
f(y) = P_{\text{dirty}}(y) - P^{\star}
\]

We need the root \(f(y) = 0\). Newton’s method updates a guess \(y_k\) by
following the local tangent of \(f\):

\[
y_{k+1} = y_k - \frac{f(y_k)}{f'(y_k)}
\]

**Why Newton.** \(P_{\text{dirty}}(y)\) is smooth and strictly decreasing in
\(y\) for \(y > -1\) (higher yield → lower present value), so there is a
unique sensible root and the Newton step converges quickly from a decent
start.

**Derivative.** There is no closed-form \(f'(y)\) in code. Approximate it with
a small forward bump \(\varepsilon\):

\[
\varepsilon = \max\big(|y| \cdot 10^{-6},\, 10^{-8}\big),
\qquad
f'(y) \approx \frac{P_{\text{dirty}}(y + \varepsilon) - P_{\text{dirty}}(y)}{\varepsilon}
\]

If the bump derivative is exactly \(0\), the solve aborts (flat pricing
surface — should not happen for a normal coupon bond).

**Initial guess.**

\[
y_0 = \max\Big(\frac{c}{\max(P_{\text{clean}},\, 1)},\, -0.5 + 10^{-6}\Big)
\]

That is roughly “coupon over price”, floored so compounding stays away from
the singularity at \(y = -1\).

**Stopping rules**

| Rule | Detail |
| --- | --- |
| Success | \(\lvert f(y_k)\rvert \le 10^{-10}\) (default `accuracy`) |
| Failure | More than 100 iterations (default `max_iterations`) without hitting the tolerance |
| Clamp | After each step, if \(y \le -1\), reset to \(-1 + 10^{-6}\) so \((1+y)\) stays positive |

The public helper returns the converged yield in **percent**: \(y \times 100\).

---

## 9. Market chart period windows (equities / rates UI)

Separate from sector Best/Worst toggles. Chart range chips typically mean:

| Chip | Window end | Window start (approx.) |
| --- | --- | --- |
| 1W / 1M / … | Selected as-of | Trailing calendar lookback |
| YTD | Selected as-of | Start of that calendar year |

Same rule: the UI date is the **end** of the plotted window.

---

## 10. Worked examples

### Sector share and contribution (one day)

One name with index share \(w_i = 4\%\) and day return \(r_{i,T} = +2.5\%\):

\[
c_i = \frac{4}{100} \times 2.5 = 0.10\text{ pp of the index}
\]

Two names in a subsector with \((w_i, r_{i,T}) = (4\%,+2.5\%)\) and \((6\%,-1\%)\):

\[
W = 10\%,\quad
R = \frac{4\cdot 2.5 + 6\cdot(-1)}{10} = 0.4\%,\quad
C = 0.10 + (-0.06) = 0.04\text{ pp}
\]

### Sector Month return

As-of \(T =\) 2026-03-20. Month window start \(t_0 =\) last trading day on/before 2026-02-20.

If closes are \(P_{t_0} = 100\), \(P_T = 104\):

\[
R_{[t_0,T]} = (104 / 100 - 1) \times 100 = 4\%
\]

If daily percent returns \(r_t\) between those closes compound to the same path, the product formula yields \(4\%\) as well.

### Indicator YTDYoY (monthly)

\(S_{2026,11}\) = Jan–Nov 2026 YTD cumulative sum of monthly levels \(x\); \(S_{2025,11}\) = Jan–Nov 2025 YTD cumulative sum:

\[
\text{YTDYoY} = \Big(\frac{S_{2026,11}}{S_{2025,11}} - 1\Big) \times 100
\]

### ACT/360 bill clean price

Settlement 2026-11-04, maturity 2027-02-03 → \(d = 91\) days. Rate \(r = 2.795\%\):

\[
P = \frac{100}{1 + 0.02795 \cdot 91/360} = 99.2984427
\]

### Annual Act/Act ICMA yield from clean price

OAT-like annual coupon \(c = 3.70\), clean price \(P_{\text{clean}} = 91.81\),
settlement 2026-11-09, maturity 2036-11-25. Solving §8.2 yields about
\(4.74\%\) (within 1 bp of a published weighted-average auction rate for that
print).

---

## 11. Historical materiality (DoD magnitude)

Used for market-recap / LLM context on asset DoD moves and sector
`daily_return` series. Config windows and thresholds live in
`market_analysis/services/config.py`. Core magnitude helpers live in
`core/services/calculations/statistical_analysis.py`.

### 11.1 Change units (must match DoD conventions)

| Asset | Current change \(x_t\) |
| --- | --- |
| Price assets (equities, FX, commodities, crypto, sectors) | \(100 \times (P_t / P_{t-1} - 1)\) (%) |
| Yields / rates | \(100 \times (y_t - y_{t-1})\) (bps) |
| Volatility indices | \(V_t - V_{t-1}\) (pts) |

### 11.2 Windows

- Short: **15** prior valid trading observations (`MATERIALITY_WINDOW_SHORT`).
- Mid: **60** prior valid trading observations (`MATERIALITY_WINDOW_RECENT`).
- Long: **252** prior valid trading observations (`MATERIALITY_WINDOW_YEAR`).
- Exclude the current observation from every window.
- Do not zero-fill missing sessions. Full window required or the statistic is null.

### 11.3 Z-score (sample stdev)

\[
\bar{x} = \frac{1}{N}\sum_k x_k,\qquad
s = \sqrt{\frac{1}{N-1}\sum_k (x_k - \bar{x})^2},\qquad
z = \frac{x_{\text{current}} - \bar{x}}{s}
\]

\(z\) is null when \(s = 0\). Computed for every full window as
`z_score_15d` / `z_score_60d` / `z_score_252d`. Abs(\(z\)) bands: ordinary /
moderate / notable / unusual / exceptional (`MagnitudeBand`).

### 11.4 Absolute-move percentile

\[
\text{abs\_percentile} = 100 \times \frac{\#\{|x_{\text{hist}}| \le |x_{\text{current}}|\}}{N}
\]

Ties count as ≤. Not a forecast probability. Same three windows as z-score.

### 11.5 Combined materiality

Absolute thresholds: **> ±1.25%**, **> ±5bps**, **> ±5pts**.

```
is_material =
  absolute_threshold_exceeded
  OR abs(z_score_15d) >= 2
  OR abs(z_score_60d) >= 2
  OR abs(z_score_252d) >= 2
  OR abs_change_percentile_15d >= 95
  OR abs_change_percentile_60d >= 95
  OR abs_change_percentile_252d >= 95
```

`materiality_reasons` lists which rules fired. LLM context attaches the block
**only when `is_material`**. Statistical unusualness ≠ causality.

---

## 12. Yield curve shape

Curves: US (`UST*`), DE (`BUND*`), FR (`OAT*`), JP (`JGB*`) — 2Y / 5Y / 10Y.

\[
\text{spread}_{2s10s} = y_{10} - y_{2},\qquad
\Delta\text{spread}_{2s10s} = d_{10} - d_{2}
\]

\[
\text{butterfly}_{2,5,10} = 2\,y_{5} - y_{2} - y_{10},\qquad
\Delta\text{butterfly} = 2\,d_{5} - d_{2} - d_{10}
\]

Shape labels when \(|\Delta\text{spread}_{2s10s}| \ge 5\) bps:

| Label | Meaning |
| --- | --- |
| Bull steepening | Yields fall; short falls more than long |
| Bull flattening | Yields fall; long falls more than short |
| Bear steepening | Yields rise; long rises more than short |
| Bear flattening | Yields rise; short rises more than long |
| Twist steepening / flattening | Short and long move in opposite directions |

Call out 2s10s when \(|\Delta| \ge 7\) bps; butterfly when
\(|\Delta\text{butterfly}| \ge 5\) bps.

---

## 13. FX peer-basket metrics

Basket `FX_MATRIX_ORDER`: EUR, USD, GBP, JPY, CHF, AUD, CNY (equal weight).
Display heatmap uses **ordinary %** pairwise cells for direction. Signed
strength / RMS / dispersion / coherence use bilateral **log** returns.

### 13.1 Bilateral log return

\(P_{i,j}\) = units of \(j\) per unit of \(i\).

\[
r_{i,j} = 100 \times \ln\!\Big(\frac{P_{i,j,t}}{P_{i,j,t-1}}\Big)
\]

True **0** = unchanged (included). Missing price = null (not coerced to 0).
Incomplete basket → null aggregates (`matrix_complete=false`).

### 13.2 Per currency \(i\) (\(M-1\) peers)

\[
\text{strength}_i = \operatorname{mean}_j(r_{i,j}),\qquad
\text{rms}_i = \sqrt{\operatorname{mean}_j(r_{i,j}^2)}
\]

\[
\text{dispersion}_i = \sqrt{\operatorname{mean}_j\big((r_{i,j} - \text{strength}_i)^2\big)},\qquad
\text{coherence}_i = \frac{\text{strength}_i}{\text{rms}_i}
\]

(\(\text{coherence}_i\) null if \(\text{rms}_i = 0\).) Identity:
\(\text{rms}^2 = \text{strength}^2 + \text{dispersion}^2\).

Historical materiality (§11) may attach to strength / rms / dispersion when
windows are complete and the move is material.
