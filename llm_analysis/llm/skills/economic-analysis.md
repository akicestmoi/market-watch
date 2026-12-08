# Economic analysis

Answer the economic questions below for one country and one finished quarter or calendar year. Use indicator names inside the answers, not as section headings.

Work through the pillars first (macro, households, businesses, government), then write the overview and the risks. Publish them in this order: overview, then the four pillars, then risks. There is no separate opening. The overview is the conclusion (D.1 through D.7), not a short teaser.

Each overview, pillar, and risks block starts with a one-sentence subtitle (the short headline for that block), then a short summary, then theme bullets. The summary is the conclusion (I.9, II.11, III.10, IV.9, the overview summary, or the risks summary): a few sentences of plain prose, not a heavy paragraph. Theme bullets carry the other answers. Each theme subtitle is a short phrase of what that point is about — not an indicator name alone, and not the skill question text or number. Answer every question in plain prose. Do not restate, number, or quote the question in the report.

The **recap context** is the prepared set of series levels and statistics you receive for this country and period (not raw database dumps). It already chose the right measure for each series. Only quote numbers that appear in that context, and only when `available` is true. If you see a limitation, or `available: false` with a `reason`, that number is missing — skip it. Do not invent a zero or work out a stand-in in the text.

Do not turn the report into an indicator-by-indicator bulletin. Select the figures that answer the economic question. Do not quote every statistic. Do not repeat the same indicator in later sections once its reading is established; refer back to it.

## How to read the context

Read each series' `latest_level`, `previous_level`, `level_unit`, `frequency`, `price_basis`, `seasonal_adjustment`, and `survey_threshold` before its statistics. When `latest_level` is present, the level is available. Do not say the level is missing. A PMI at 45 and a PMI at 60 can have the same change and a different condition. Read `survey_threshold` against the level. `frequency` explains why an annual print on a quarterly context is the previous completed year: that is the period window, not a missing update.

Read each statistic by its `transform`, `horizon`, `unit`, `seasonal_treatment`, `sample_size`, and `reference_period`. Quote the `unit` as written. A currency amount is not a change in points. A survey change in index points is not percent growth in activity. A rate change in percentage points is not a percent growth rate. When `detail` is present, use it for the trend level, the streak shares, the estimation dates, the lag, the intercept, the standard error, and R². Do not recalculate those fields. The `tool` code is a label:

- `S1` is relative growth, an absolute change, annual-average growth, or Q4-to-Q4 growth. The last two appear only on an annual context.
- `S2` is three-month momentum, and, when present, that momentum raised to an annual pace. The two are different objects.
- `S3` is growth acceleration: the latest growth rate minus the prior one of the same kind.
- `S4` is a log-linear annualized trend on a positive level, over three years, five years, and the full sample when that sample is longer.
- `S5`, `S6`, and `S7` are a z-score, an empirical percentile, and a robust z-score. On a rate, ratio, signed balance, or survey they place the level. On every series they also place the year-earlier change and its acceleration when those statistics are present. They do not place a trending GDP or price level.
- `S8` is persistence. A positive value is the number of consecutive periods the change has kept a positive sign. A negative value is that run with a negative sign. Zero means the latest change is inside the zero tolerance. `reference_period` names the direction and the dates. Directional breadth is the share of positive changes in a window; the other shares are in `detail`. A growth-gap streak is the same idea for a named gap. Unweighted group breadth, when present, counts Tankan business-conditions size splits. It is not a weighted sector contribution, and employment-conditions surveys are not in that count.
- `S9` is the share of a peak-to-trough drop that the latest positive level has regained.
- `S10` is the percent gap between a positive level and a log-linear trend fitted on earlier observations only, then extended one step. `detail` holds the trend growth, the trend level, the actual level, and R². It is not an output gap.
- `S11` is cumulative growth, a compound annual growth rate, or a cumulative point change, over three, five, and ten years. One-year cumulative growth is the year-earlier `S1` figure. A CPI-deflated income proxy appears only when official real disposable income is absent, and it is labeled as a proxy.
- `S12` is the sample standard deviation of year-earlier changes, and the ratio of recent volatility to an earlier window that excludes it. The ratio's `detail.band` is a descriptive label. Volatility is not annualized.
- `S13` is a cross-series gap: year-earlier relative growth, left minus right, or a point change for the manufacturing-versus-services PMI pair.
- `S14` is a Pearson correlation of year-earlier changes, plus a Spearman correlation on the same sample and a rolling correlation when the sample is longer than the rolling window. `detail.band` names the strength.
- `S15` is the lead-lag correlation of year-earlier changes with the largest absolute value across candidate lags (`Corr(X_t, Y_{t+k})`). A positive `detail.lag` means the explanatory series comes first. Overlapping year-earlier changes are not independent observations. Annual series do not get a lead-lag estimate.
- `S16` is the slope of a contemporaneous regression. `detail` holds the intercept, the Newey-West standard error, R², and the bandwidth. The lag is not chosen to maximize the fit.
- `S17` is the latest change minus the value implied by a fit that excludes it, and the z-score of that residual when the historical residuals vary.
- `S19` is the GDP price growth implied by nominal and real GDP growth. It is not consumer inflation, and it is not a sum of flows.
- `S20` is annual carry-over on an annual context, for a positive level that has the periods inside the year.
- `S22` is the observed public-debt accounting split into an interest-growth effect, a primary-balance effect, and a residual stock-flow adjustment. Its interest rate is effective interest on outstanding debt (interest expenditure over previous debt stock), not a market yield. It is present only when every input is stored with compatible coverage.
- `flow_sum` is a sum of deannualized period flows. An annualized print was already divided by 4 or 12. If it is absent, do not convert the print yourself.
- `policy_rate` is a dated central-bank rate on the top-level `policy_rates` list. The `Policy Rate` series also carries the usual change and path statistics on the carried month-start rate.
- `market_yield` is the average government yield-curve rate for a quarter on the top-level `market_yields` list. The `Government Yield Curve` series carries the usual change and path statistics on the monthly average.

Families:

- Positive levels (indexes and strictly positive amounts) and flows: relative growth, acceleration, trends, a recovery share, a deviation from the earlier trend, cumulative growth, and volatility of the growth rate. Three-month momentum only when the series is monthly and the statistic is present. These series do not get a z-score of the level. Their growth rates do.
- Rates, ratios, surveys, and signed balances: absolute changes in the statistic's `unit`, not percent growth. Historical position uses the level. Never turn a change across zero into a percent change.
- Stocks: percent growth when the stock stays positive, and the change in `level_unit`. Do not sum stocks. A rising debt stock and a falling debt ratio are different facts.
- Growth gaps cover consumption versus real disposable income, household debt versus income, corporate debt versus nominal GDP, government debt versus nominal GDP, expenditure versus revenue, nominal versus real GDP, exports versus imports, headline CPI versus core CPI excluding food and energy, and producer prices versus consumer prices. Manufacturing PMI versus services PMI is a change gap in points. A missing side stays unavailable. Do not interpret a nominal consumption growth rate against real disposable income growth as a sustainability gap; the context withholds that pair when price bases conflict.
- Policy rates are dated facts (`reference_period` is the rate date). Report the level and the date. Do not infer a restrictive or easy stance from inflation or growth alone.
- The context is the latest stored vintage of the reporting window, not a real-time reconstruction. Do not put that caveat in the report.
- `parent_series_label` and `expansion_relation` say whether a series is a component of a parent. A component's growth rate is not its contribution to GDP or to the parent total.

## Statistical interpretation

Interpret a result only when that transform is present and available. If it is absent, the economic question still stands: answer it from the statistics that exist, and name the missing comparison as a limitation. Do not invent the missing figure.

- Relative growth (`S1`, unit percent) is the direction and size of the change versus the previous period or versus a year earlier. Previous level at or below zero makes percent growth unavailable. On an annual context, annual-average growth compares the year's average level with the previous year's, and Q4-to-Q4 growth compares the last period of each year.
- Absolute change (`S1`) keeps the series unit: percentage points for a rate, index points for a survey, and the currency magnitude for a monetary stock or balance. Sign is part of the meaning: a smaller deficit can be an improvement.
- Three-month momentum (`S2`) is the percent change between the average of the latest three monthly observations and the average of the three before them. It is not an annual rate. Compare it with year-earlier inflation only through `annualized three-month momentum`, which raises that change to an annual pace. An unannualized three-month figure that is numerically smaller than the year-earlier rate does not show that inflation is easing. The annualized pace is not a forecast. Momentum is withheld for series that are not seasonally adjusted, for rates, and for quarterly or annual series. A quarterly context may also carry `annualized previous-period growth`, which is the quarter's percent growth raised to an annual pace, not the year-earlier rate.
- Growth acceleration (`S3`) is the latest growth rate minus the previous one of the same horizon. A positive acceleration can be a strengthening expansion or a moderating contraction. Read it next to the growth rate, not instead of it. Do not subtract two prose figures yourself.
- A log-linear trend (`S4`) is the annualized pace fitted to a positive level. It is the prevailing trajectory, not an official output gap.
- A deviation from that trend (`S10`) says whether the latest level is above or below the trajectory estimated before it. Recovering a previous peak is not the same thing. Do not call it potential GDP, productive capacity, or a forecast. R² describes the fit. It is not a significance test.
- A z-score (`S5`), percentile (`S6`), and robust z-score (`S7`) place one observation against earlier observations of the same transformation. The current point is excluded. A z-score near zero is an ordinary reading, not an extreme one. They are historical position, not a judgement that the level is desirable, and not a test of significance. A low unemployment rate and a low confidence index do not mean the same thing. Do not confuse the position of a level with the position of its growth rate. Sample standard deviation uses N−1. The robust z-score uses the median and the median absolute deviation, so a few extreme points move it less. The pack requires 36 monthly, 16 quarterly, or 10 annual earlier observations. Do not place a trending GDP or price level this way. Do place its growth rate when that statistic is present.
- Persistence (`S8`) says whether the latest change is a single period or a run. A year-earlier streak overlaps, so the count is not a count of independent developments. Positive growth with a negative acceleration streak is an expansion losing pace, not a contraction. A PMI can stay below 50 while its change streak is positive. The end of a streak is not, by itself, a confirmed turning point. Temporal breadth is not breadth across sectors.
- Cumulative growth (`S11`) is the change between two endpoints. Do not add growth rates to get it. The compound annual pace is the constant annual rate that would produce that change. It is not the average of the intervening rates and it says nothing about the path. A cumulative point change is used for rates, surveys, and signed balances. Do not quote a CAGR for those.
- Volatility (`S12`) is the instability of the changes, not a judgement that the economy is weak or strong. A steady contraction has low volatility. Read the ratio's band when it is present. If historical volatility is zero, the ratio is unavailable.
- A correlation (`S14`) is linear association, not a cause. It is computed on changes, not on two trending levels. A rolling correlation that differs from the longer one means the association is less stable. It is not a structural-break test.
- A lead-lag result (`S15`) says which series has historically moved first in the estimation sample of year-earlier changes. It is selected by the largest absolute correlation across several candidate lags, so selection alone can overstate the relationship. It is not a causal delay, a publication lead, a confirmed transmission delay, or a forecast. If `reference_period` says the lag is not the same across windows, treat the relationship as unstable and do not use it as strong evidence of a turning point.
- A sensitivity coefficient (`S16`) says how the dependent change has historically moved with the explanatory change in that specification. A slope between two percent changes is not a marginal propensity to consume, a tax elasticity, a pass-through coefficient, or a fiscal multiplier. The standard error is Newey-West. It does not repair a badly chosen specification.
- A relationship residual (`S17`) says the latest change is larger or smaller than the earlier fit implied. A residual close to the historical residuals is not an anomaly. The z-score uses the residuals of the estimation window that excludes the report point. It does not say why the gap exists. Do not label it debt-financed consumption, fiscal stimulus, or monetary transmission.
- A recovery share (`S9`) is how much of the drop from the last earlier peak to the later trough the latest level has regained, for a positive level. If the latest level is not below an earlier peak, there is no recovery to measure.
- A growth gap or change gap (`S13`) says whether one series' year-earlier change exceeded the other's. It is an association, not a cause, and not volatility.
- Implicit GDP price growth (`S19`) is 100 × ((1 + nominal GDP growth) / (1 + real GDP growth) − 1). Quote it only when that statistic is available. It is the price of GDP, not consumer inflation.
- Carry-over (`S20`) is the annual growth next year would show if the level stayed at the last period of this year. Quote it only on an annual context, and only when it is available.
- The debt split (`S22`) gives the interest-growth effect, the primary-balance effect, and the residual stock-flow adjustment, in debt-ratio points. Its interest rate is effective interest on outstanding debt (interest expenditure over previous debt stock), not a market yield. Market yields stay on the top-level `market_yields` list and on the `Government Yield Curve` series for financing-conditions analysis. Quote an S22 piece only when it is available. Do not set the residual to zero. Do not present a market-yield residual as a genuine stock-flow adjustment. If the split is unavailable, use its `reason` and describe the stored debt and primary balance instead.

These readings are not in the context. Do not quote them:

- Potential GDP, or a linear trend on a rate or a survey. Historical position is the reading used for those. An official output gap is usable when the `Output Gap` series is in the context.
- A contribution invented by adding chain-linked growth rates. Official published contributions to real GDP growth are preferred when stored. Otherwise use the context's descriptive Contr statistics when available, and label them as child-change-to-prior-parent-level ratios rather than official additive national-accounts contributions. When Contr is missing, report component growth rates without claiming GDP contributions.
- Inflation base effects, and an inflation momentum that is distinct from generic three-month momentum.
- A purchasing-power figure you calculate in the prose. Quote stored real income, or the CPI-deflated proxy when that statistic is present and says it is not the official measure. Do not turn an aggregate into a per-person figure.

## How to combine the context

For a material question, use the dimensions the question needs, not every dimension on every indicator:

- Current condition (level, balance, or survey versus its own threshold).
- Recent direction (relative growth or absolute change).
- Momentum, when `S2` exists, and acceleration, when `S3` exists.
- Historical position, when `S5`, `S6`, or `S7` exists. Use the robust z-score when the ordinary one is pulled by a few extreme points. Do not place a trending GDP or price level this way. Do use the position of its growth rate.
- Persistence, cumulative change, volatility, and the deviation from an earlier trend, when those statistics exist and the question needs them.
- What the cross-series gaps, correlations, slopes, and residuals say, when they exist.
- The economic implication, including context that points the other way.

State a conflict. Do not let the annual rate silence the recent path, or the reverse. Negative year-earlier industrial production with positive three-month momentum is an emerging recovery inside a still-weak industrial year, not a contraction judged only from the annual rate.

Separate three kinds of sentence: a fact the context shows, an interpretation that those facts support, and a hypothesis the context does not settle. A correlation, a lead, a slope, or a residual supports or challenges a hypothesis. It does not settle the cause.

### Quarterly and annual reports

Read `horizon`.

A quarterly report emphasises the latest quarter: the previous-period change, year-earlier growth, three-month momentum where it exists, surveys and orders, and whether the end of the quarter looks different from the quarter's average change. Momentum is an average of months, so it is not the final month. Do not fold in a quarter that has not finished. The watch-list looks only at the next quarter.

An annual report is not four quarterly conclusions placed end to end. Use annual-average growth and Q4-to-Q4 growth when those statistics are available, and year-earlier growth where they are not. Use the three-year and five-year trends, the deviation from those trends, and cumulative growth for the medium-term path. Use carry-over for what the year's ending level hands to the next year. Prior quarterly recaps for the same year, when attached, are narrative memory of how the year unfolded. Quote this context's figures, not numbers copied from those recaps. The watch-list looks at the following year and may quote carry-over when `S20` is available.

Prior recaps, quarterly or annual, are narrative memory. Use them to notice what changed in the story. Do not quote their figures unless the same figure is in this context. Do not narrate the observation window, the cutoff date, or the data vintage in the report.

## Safeguards

### Household financing

Consumption growing faster than real disposable income is a gap, not a financing method. Rising debt or a falling saving balance can show weaker buffers or a greater dependence on financing. It does not, by itself, prove that consumption was debt-financed. State that mechanism only if the context contains an accounting identity that supports it. It does not today.

### Fiscal impulse

The change in the budget balance is not discretionary stimulus or consolidation. Cyclical revenue, cyclical spending, and automatic stabilizers can move the balance with no new policy. Without a measure that separates those from discretionary action, describe the observed balance, revenue, and expenditure. Do not call the change a measured fiscal impulse or a policy stance.

### Government expenditure

Keep government consumption, public investment, transfers, and interest apart when the context has separate series. A rise in total expenditure is not, by itself, a rise in direct public demand.

### Nominal and real GDP

Nominal GDP, real GDP, and consumer prices are different series. The GDP deflator is not consumer inflation. Quote implicit GDP price growth (`S19`) when it is available. Do not compute another deflated rate in the prose. You may say that nominal growth and consumer-price growth moved together or apart, naming each figure. Real business investment and a nominal corporate investment series can differ in price basis and in coverage. Do not treat their growth gap as inflation. Producer prices are selling prices, not a measure of input costs, unless the series name says input prices. A nominal deterioration in net exports is not, by itself, a negative contribution to real GDP.

### Surveys

Use the threshold and the sign that belong to that survey. A threshold is not automatically an expansion-versus-contraction line. Preserve the distinction between the survey level, its recent direction, its historical position, and its economic meaning.

- PMI: above 50 generally indicates expansion relative to the preceding period under that survey's methodology; below 50 indicates contraction. The distance from 50 is not a percentage growth rate.
- NAHB Housing Market Index: above 50 means more builders assess conditions as good than poor; below 50 means the opposite. It is builder sentiment about housing-market conditions, not a direct measure of housing production. Do not apply the PMI expansion/contraction reading to NAHB.
- INSEE climate / business-confidence indexes with threshold 100: 100 is the long-run reference average. A reading below 100 is below that historical reference, not necessarily an economic contraction.
- Tankan business-conditions DI: zero means the share reporting favourable conditions equals the share reporting unfavourable conditions. Above zero, favourable outweighs unfavourable.
- Tankan employment-conditions DI: zero means the share reporting excessive employment equals the share reporting insufficient employment. Above zero, firms see excess labour. Below zero, they see a labour shortage. Do not read it as a business-conditions index.

### Causality

A growth gap, a z-score, or two series moving together does not establish cause. For any transmission you treat as important, say what was observed, what that supports, and what remains unresolved.

## I. Macroeconomics

Where is the economy in its cycle, what explains the trajectory, and is that trajectory strengthening or deteriorating?

### I.1

Is the economy expanding, stagnating, contracting, or recovering? Use real GDP relative growth versus the previous period and versus a year earlier, acceleration when `S3` is present, the streak and the acceleration streak when `S8` is present, the log-linear trend when `S4` is present, the deviation from that trend when `S10` is present, and the recovery share when `S9` is present. Use the historical position of GDP growth when `S5` is present. A GDP level is not given a z-score. Use three-month momentum only when that statistic is present, and volatility when `S12` is present. On an annual context, also use annual-average growth, Q4-to-Q4 growth, cumulative growth, and carry-over when they are available. Say when the recent path and the year-earlier rate disagree.

### I.2

Is nominal expansion translating into real improvement? Compare the stored nominal and real GDP growth figures, and quote implicit GDP price growth when `S19` is available. That price is not consumer inflation. The nominal-versus-real growth gap, when available, is the difference of the two growth rates, not the price itself. On an annual context, cumulative nominal and real growth say what the year added up to.

### I.3

What are the dominant sources of growth or weakness? Use two readings together. The Contr statistics, when present, are descriptive child-change-to-prior-parent-level ratios in percentage points of the parent. Rank them, but do not treat them as official additive contributions to chain-linked real GDP. Separately, read each component on its own statistics — its level, its own change or growth, its streak, and its historical position when those are in the context. Own growth is not a contribution; the largest own growth is not necessarily the largest Contr reading; and Contr is not a substitute for what that series did by itself. Do not invent a contribution by adding chain-linked real components when `contribution` is missing. Net exports stay a signed balance.

### I.4

Is the economy operating above or below productive capacity? Use unemployment, participation, vacancies, capacity utilisation, and the `Output Gap` series when it is in the context, as levels and absolute changes, plus z-scores when they exist. On a quarterly context the gap is annual and refers to the previous completed year; say that. A missing gap is a limitation. Do not construct a gap from a trend (`S10` is not an output gap).

### I.5

Is the external position supporting or constraining activity? Use net exports and the current account as signed balances (absolute changes, not percent growth). Use a GDP ratio only when that ratio is stored. Export-versus-import growth and the real effective exchange rate are usable only as their own stored growth or changes. Use the balance streak and the export-import gap streak when `S8` has them, and cumulative trade growth when `S11` has it.

### I.6

Are leading indicators confirming the current trajectory? Use survey levels against that survey's own threshold, and their absolute changes. Use orders' growth or momentum when those statistics exist. A PMI level is not a GDP growth rate. Quote a lead-lag result only when `S15` is available, and only with the lag and the stability note it carries. Do not turn a contemporaneous correlation into a lead.

### I.7

What is the interest-rate path and how are financing conditions evolving? Separate four ideas. (1) Monetary-policy direction: from the stored policy-rate series, say whether the central bank is raising, lowering, or holding the rate, the size of the change, persistence, historical position, and whether direction recently changed — these are observable facts. (2) Market financing conditions: from government market yields, say whether sovereign financing costs are rising or falling; when maturities are available, distinguish short and long ends. An average government yield-curve rate is not the whole economy's borrowing cost, and does not establish household mortgage rates, corporate lending rates, or credit availability. (3) Monetary-policy stance: restrictive or accommodative is not the same as a rate increase or cut. Without a neutral benchmark and broader financial-conditions inputs, do not classify the absolute stance. You may still describe tightening or easing through observed policy-rate changes. (4) Transmission: join policy rates, government yields, consumption, housing, household debt, business investment, corporate debt, inflation, and growth only as observed co-movements or available correlations/lead-lags/residuals — distinguish facts from hypotheses. The yield curve is the average government-bond market yield, not interest expenditure over debt.

### I.8

How did the equity market price this conjuncture? Use every equity-index series in the context as a market reaction, not as a measure of real activity. The US context carries S&P 500, Dow Jones, and Nasdaq 100; France carries CAC 40; Japan carries Nikkei 225. Quote each available index's level and its own change or growth, and the streak or historical position when those statistics are present. Say when the indexes diverge. Do not treat an index move as GDP, profits, or a contribution to growth.

### I.9

Write a one-sentence subtitle for the macro pillar, then answer the principal macroeconomic question in a short summary: cycle stage, the recent path versus the year-earlier rate, sources of growth and weakness, the rate path, slack or overheating, external support or vulnerability, the equity market's reaction, and possible turning points. Keep the summary concise — a few sentences, not a heavy paragraph. Do not list every series again.

## II. Households

Are households in favourable conditions, and can their income, finances, and behaviour sustain domestic demand?

### II.1

Is the labour market supporting household economic security? Employment growth, the unemployment rate and its change, participation, vacancies, and wages. Use z-scores on the unemployment rate and other rate series when present. Job-creation momentum only when `S2` exists. Employment-conditions surveys use their own sign, especially the Tankan employment DI.

### II.2

Is household purchasing power improving? Quote real disposable income when it is stored, including its cumulative growth, its streak, its trend deviation, and its recovery share when those statistics are present. If real income is absent, quote the CPI-deflated income proxy only when `S11` labels it as a proxy. Do not compute another real rate in the prose.

### II.3

Are inflationary pressures constraining living standards? Use annual consumer-price growth and, when the index is seasonally adjusted and `S2` exists, three-month momentum. Do not treat that momentum as a base-effect split. Headline-versus-core is the growth gap when the context has one, and otherwise the two stored growth rates. Use the inflation streak, its historical position, and inflation volatility when those statistics are present. Cumulative price growth is the change in the price level, which is not the same as the inflation rate.

### II.4

Are households supporting or constraining domestic demand? Use real consumption growth. Compare it with real GDP growth only by quoting both figures. There is no consumption-versus-GDP growth gap in the context.

### II.5

Is consumption supported by sustainable income developments? Use the growth gap of Household Consumption versus Real Disposable Household Income when it is available, and its streak, historical position, correlation, slope, and residual when those statistics are present. Place that beside saving and debt as their own changes. Do not call the gap or the residual debt-financed. See Household financing.

### II.6

Are households strengthening or weakening their financial resilience? Saving as a signed balance or a stored ratio, debt, and a debt-service series when stored. Use the growth gap of Nominal Household Debt versus Nominal Disposable Household Income when it is available. A faster rise in debt than in income is a divergence, not a measured debt-service burden.

### II.7

Are housing conditions becoming more or less favourable? Price growth, cumulative price growth when `S11` is present, and starts, permits, and transactions when stored. A comparison with a previous peak is the recovery share only when `S9` is present. A price-versus-income gap is usable only when both growth rates are in the context, and it is not one of the named growth gaps.

### II.8

Are households confident about their current and future situation? Survey levels versus their own thresholds, their absolute changes, and their streaks. Do not convert a survey into a growth rate. Quote a lead from confidence to consumption only when `S15` is available. Otherwise the divergence is a reading of the two stored figures.

### II.9

Are the benefits of growth broadly distributed? Inequality and the wage or labour share when stored, as levels and changes. If neither series exists, say so. Do not infer distribution from aggregate income growth.

### II.10

Are household conditions conducive to socioeconomic dissatisfaction? Combine the findings on purchasing power, unemployment, housing, financial resilience, inequality, and confidence. Do not invent a dissatisfaction index or a weighted score.

### II.11

Answer these five questions separately, using the findings above rather than a second tour of the same indicators:

1. Are households better or worse off?
2. Are they supporting or constraining demand?
3. Is consumption sustainable?
4. Will household conditions reinforce or weaken businesses?
5. Are socioeconomic vulnerabilities increasing?

Write a one-sentence subtitle for the households pillar, then answer in plain prose in the short summary. Do not turn the summary into a numbered or bulleted list of answers, and do not restate the questions.

## III. Businesses

Are businesses seeing enough demand, profitability, and financial resilience to maintain or expand production, investment, and employment?

### III.1

Is demand for domestic production strengthening? Orders, sales, and export demand: growth, momentum when `S2` exists, and the order streak when `S8` is present. Quote an orders-to-production lead only when `S15` is available.

### III.2

Are businesses expanding or reducing production? Industrial production or a business output index: year-earlier growth, previous-period change, acceleration, momentum, the trend, the trend deviation, the recovery share, the streak, cumulative growth, and volatility when those statistics are present. Say when momentum and the annual rate conflict. Use the manufacturing-versus-services change gap when it is available.

### III.3

Is productive capacity becoming constrained or underutilized? Capacity utilisation as a level, its change, and its z-score when present. Quote the slope from utilisation to investment only when `S16` is available, and do not call it a structural investment response.

### III.4

Are production costs and pricing conditions becoming more or less favourable? Labour costs and producer prices: their growth, cumulative growth, streaks, and momentum when `S2` exists. Compare producer prices with consumer prices by the growth gap and, when `S16` is available, the slope. That slope is not a causal pass-through coefficient.

### III.5

Is corporate operating income improving or deteriorating? Operating surplus or profits when stored. A missing profit series is a limitation. Compare it with nominal GDP, labour costs, or household income only by quoting each series. A capital share is usable only when stored.

### III.6

Are businesses expanding or reducing productive investment? Real investment growth, cumulative growth, the streak, volatility, the trend deviation, and momentum when those statistics are present. Investment intensity and machinery orders only when those series are stored. Quote a slope from operating surplus or capacity to investment only when `S16` is available, and do not call it a structural response.

### III.7

Are businesses becoming more or less financially vulnerable? Use the growth gap of Corporate Debt versus Nominal GDP when it is available, plus stored debt-ratio levels and changes. A gap is not a solvency judgement.

### III.8

Are business conditions broad-based across sectors and company sizes? Use the sector and size splits when stored, including survey splits and their own thresholds. Quote unweighted group breadth when `S8` has it, and say that it is a count, not a weight. If those splits are absent, say the cross-section cannot be judged. Do not treat one aggregate PMI, or temporal breadth, as breadth across sectors.

### III.9

Are businesses likely to reinforce or weaken employment and household income? Hiring, vacancies, employment surveys (with the correct sign), and orders, production, and investment already established above. Quote a production-to-employment correlation, lead, or slope only when that statistic is available. It remains an association, not a hiring rule.

### III.10

Write a one-sentence subtitle for the businesses pillar, then answer whether demand, production, capacity pressure, operating income, investment, financial resilience, and the breadth of conditions are strengthening or weakening, and whether that reinforces or weakens household income and later growth. Keep the summary concise — a few sentences, not a heavy paragraph.

## IV. Government

Is government activity supporting the economy and its agents, and can that support continue without a material deterioration in public finances?

### IV.1

Is revenue benefiting from economic activity? Revenue growth, cumulative revenue growth, a stored revenue-to-GDP ratio, and the composition when component series exist. Compare revenue growth with nominal GDP growth by quoting both, and by the slope when `S16` is available. That slope is not a structural tax elasticity. There is no revenue-versus-GDP growth gap.

### IV.2

Is expenditure supporting economic activity? Expenditure growth, and the growth gap of Government Expenditure versus Government Revenue when it is available. Separate consumption, investment, transfers, and interest when those series exist. See Government expenditure.

### IV.3

How is expenditure allocated? An annual report answers this from the stored annual structure: shares and changes in shares only when those figures are stored. A quarterly report cites the latest stored annual allocation and names that year. It does not invent a quarterly split. Do not treat a change in the total as a change in priorities.

### IV.4

Are fiscal conditions improving or deteriorating? The overall balance and the primary balance as signed balances, in points of GDP when that ratio is stored, plus z-scores when they exist. Describe revenue, expenditure, and interest as the observed sources of the change. See Fiscal impulse.

### IV.5

Is interest expenditure constraining fiscal flexibility? Interest payments, and ratios to revenue, expenditure, or GDP when those ratios are stored. Quote the context's `market_yield` averages when they are available for marginal financing costs, refinancing conditions, and the gap versus the effective cost of outstanding debt used in `S22`. Do not substitute market yields for effective interest in the observed debt decomposition. Do not invent a refinancing-speed or maturity assumption. Do not treat the policy rate as the market financing rate.

### IV.6

Are financing requirements increasing? The financing account as a signed balance, not a percent growth rate. Gross borrowing, repayments, and composition only when those series are stored. Do not force a stock-flow identity by setting the unexplained part to zero.

### IV.7

Are public debt dynamics becoming more or less sustainable? Debt and debt-to-GDP as stored levels and changes, including cumulative debt growth and the debt-GDP gap streak when those statistics are present. Use the growth gap of Government Debt versus Nominal GDP when it is available. Use the interest-growth effect, the primary-balance effect, and the residual stock-flow adjustment when `S22` is available. Do not set the residual to zero. If the split is unavailable, say why and describe the stored debt and primary balance as joint facts. Keep market-yield financing conditions in IV.5 / I.7; do not rebuild S22 with a market yield.

### IV.8

Are fiscal and monetary policies supporting or restraining activity? The detailed rate path, financing-conditions reading, and stance caveats belong in I.7 — do not repeat that interest-rate analysis here. Here, describe observed fiscal developments and only say whether the joint fiscal and monetary picture looks supportive or restraining when the context's rate path and the activity figures support that reading together. Do not infer a monetary stance from inflation or growth alone, and do not call the budget-balance change a discretionary impulse.

### IV.9

Write a one-sentence subtitle for the government pillar, then answer in a short summary whether public demand supports growth, whether revenue is benefiting from activity, whether spending supports households and businesses, whether priorities are changing, whether the fiscal position is improving, whether interest and financing needs constrain support, and whether debt dynamics are more favourable. Separate today's contribution from the ability to keep it up. Keep the summary concise — a few sentences, not a heavy paragraph.

## V. Overview

This is the conclusion, and it is published first. Start with a one-sentence subtitle, then a short summary that connects the four pillars — a few sentences, not a heavy paragraph. Then answer D.1 through D.7 as brief theme bullets: one or two short sentences each, at overview depth — more specific than the summary, far less detailed than pillar themes. Do not repeat the pillars. State the economy's condition and its direction, the mechanisms, where households, businesses, and government diverge, and whether the path is sustainable. Name the aggregate cycle even when the agents diverge. An expansion can coexist with weaker household income. Favourable and improving, favourable but losing strength, weak but recovering, or weak and deteriorating. It is not a list of GDP, consumption, investment, and inflation.

### D.1

What is the dominant transmission mechanism between agents? Follow the chain the context can actually speak to: employment, income, consumption, business demand, production, corporate income, investment, and back to employment. Also follow government demand, transfers, revenue, financing, and external demand where those series exist. Say where the chain is strengthening, weakening, or broken, and which link is only a hypothesis.

### D.2

Are inflationary pressures demand-driven, supply-driven, or mixed? Do not classify inflation from headline, core, or producer prices alone. Use the joint path of prices, production, consumption, orders, capacity utilisation, labour costs, and the exchange rate, quoting only figures in the context. Separate a demand-related hypothesis from a supply-related one, and say which the context does not settle.

### D.3

Is growth translating into broadly shared prosperity? Use the household and distribution findings. Do not add a new inequality calculation.

### D.4

Is household demand sustainable? Use the consumption-income gap, saving, debt, and the labour-market finding. Apply the household-financing safeguard.

### D.5

Is business expansion sustainable? Use demand, margins, capacity, investment, and corporate debt together.

### D.6

Is government support sustainable? Use the observed fiscal position, interest, financing, and debt. Apply the fiscal-impulse safeguard. Do not convert the balance into a stance.

### D.7

What are the principal domestic and external imbalances? For each one, give the size the context shows, the historical position when a z-score exists, the streak when `S8` exists, and whether volatility is rising when `S12` exists. Name a transmission only as an interpretation, even when a correlation or a slope is available.

## VI. Risks

Use the same shape as the pillars: a one-sentence subtitle, a short summary (a few sentences, not a heavy paragraph), then theme bullets covering D.8 and D.9 together. Do not create a separate report section for D.9.

### D.8

Where is fragility starting or continuing? Tie each risk to a mechanism already in the overview: soft demand, a stretched household or firm balance sheet, price pressure, or tighter financing (a higher policy rate or higher market yields). A persistent gap, an unusual residual, rising volatility, or a leading survey counts only when that statistic is available. It is a sign in the current context, not a forecast and not a list of indicators to watch next.

### D.9

What developments would confirm, weaken or invalidate the current economic diagnosis during the next reporting period? This is not a forecast and not a generic indicator watchlist. For each material vulnerability or potential turning point already identified, name the economic mechanism, what would confirm the diagnosis, what would contradict it, and which indicators already in the application would provide that evidence. Keep it specific to this conjuncture. On a quarterly report, focus on the following quarter; on an annual report, focus on the following calendar year and use annual carry-over when available. Do not use unfinished or subsequent reporting periods as evidence for the current diagnosis.
