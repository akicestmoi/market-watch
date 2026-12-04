# Bond auction conventions (US / France / Japan)

How Market Watch maps each country’s official auction results into the shared
`BondAuctionModel` fields. Field names stay technical (`stop_price`,
`stop_out_rate_pct`, …); the tables below use the market wording.

Code entry points:

- Scrapers: `bond_market_overview/services/scrapers/bond_auctions/`
- Upsert / queries: `bond_market_overview/services/bond_auctions.py`
- OAT yield-from-price / BTF price-from-rate: `core/services/calculations/fixed_income.py`

## Contents

1. [Shared field map](#1-shared-field-map)
2. [Auction format by country](#2-auction-format-by-country)
3. [Prices: published vs derived](#3-prices-published-vs-derived)
   1. [BTF price formula (ACT/360 prepaid money-market)](#31-btf-price-formula-act360-prepaid-money-market)
   2. [OAT yield-from-price (when AFT omits the marginal rate)](#32-oat-yield-from-price-when-aft-omits-the-marginal-rate)
4. [Rates: what each country stores](#4-rates-what-each-country-stores)
5. [Yield tail and US bid width](#5-yield-tail-and-us-bid-width)
6. [Amounts and bid-to-cover](#6-amounts-and-bid-to-cover)
7. [Tenor buckets](#7-tenor-buckets)
8. [What we intentionally skip](#8-what-we-intentionally-skip)

---

## 1. Shared field map

| Stored field | Market meaning |
| --- | --- |
| `stop_out_rate_pct` | Stop-out / cutoff / **marginal** rate (UI: **Auction rate** on US; **Stop-out rate** on FR/JP) |
| `realized_rate_pct` | Average / WA auction rate (UI: **Auction rate** on FR/JP; stored for US `avg_med_*` but not shown) |
| `low_rate_pct` | Best accepted rate when published (UI: **Lowest rate** on US only; empty for FR/JP) |
| `stop_price` | Stop-out / cutoff / **marginal** clean price (% of par) — UI **Highest Price** on FR/JP |
| `average_price` | **Average auction** clean price (% of par) — UI **Auction Price** |
| `low_price` | Best accepted clean price (when published) |
| `yield_tail_bps` | `(stop_out_rate_pct − realized_rate_pct) × 100` (FR/JP only) |
| `bond_type` | `ZERO_COUPON` (bills) vs `BOND` (coupon notes/bonds) |

Page chart secondary metric: FR/JP use `yield_tail_bps`; US charts **bid width**
`(stop_out_rate_pct − low_rate_pct) × 100` (not stored; computed at read time).

`bond_type` only says whether the security pays coupons. It does **not** encode
the auction format (single-price vs multiple-price).

---

## 2. Auction format by country

| Country | Conventional format | Stop-out / cutoff rate | Average / WA rate |
| --- | --- | --- | --- |
| **United States** | **Single-price (Dutch)** for bills, notes, and bonds | Highest accepted **yield** (notes/bonds) or highest accepted **discount rate** (bills). Every accepted competitive bid is **awarded** at that cutoff (UI **Auction rate**). | Fiscal Data also publishes `avg_med_*` (stored as `realized_rate_pct`); the page does **not** show it. |
| **France – OAT** | **Multiple-price (discriminatory)** | **Marginal rate** / stop price: worst accepted bid (highest yield / lowest price). Successful bidders pay the price they bid. | **Weighted-average rate** and **weighted-average price** across accepted competitive bids (UI **Auction rate** / **Auction Price**). |
| **France – BTF** | **Multiple-price on rate** | **Marginal rate** (ACT/360 prepaid money-market rate). AFT does **not** publish BTF prices. | **Weighted-average rate** (same quoting convention). Prices are **derived** from each rate. |
| **Japan – most JGBs** (2Y–30Y style sheets) | **Multiple-price (conventional)** | **Lowest accepted price** and its yield (“yield at the lowest accepted price”). | **Weighted-average price** and “yield at the average price”. |
| **Japan – uniform-price JGBs** (e.g. 40-year sheet) | **Uniform / Dutch-style** | **Price at the highest accepted yield** (common clearing price) and that yield. | **Same clearing price/yield** (no separate weighted-average columns). |
| **Japan – T-bills** | Results publish both levels | **Lowest accepted price** + yield at that price. | Published **average price** + yield at the average price. |

Important US nuance: Fiscal Data’s `high_yield` / `high_discnt_rate` is the
**stop-out** (the clearing level). It is **not** “the highest price”. In yield
space, a higher yield is a worse price for the issuer’s accepted book; the
matching clean price is `high_price`.

---

## 3. Prices: published vs derived

| Instrument | Average auction price (`average_price`) | Marginal / stop price (`stop_price`) |
| --- | --- | --- |
| 🇫🇷 France – OAT | Published weighted-average price | Published stop price |
| 🇫🇷 France – BTF | Derived from weighted-average rate | Derived from marginal rate |
| 🇯🇵 Japan – conventional multiple-price JGB | Published weighted-average price | Published lowest accepted price |
| 🇯🇵 Japan – uniform-price JGB | Common clearing price (same as stop) | Published clearing price |
| 🇯🇵 Japan – Treasury bills | Published average price | Published lowest accepted price |
| 🇺🇸 US – bills / notes / bonds | Published clearing price (same as stop) | Published clearing price (`high_price`, else `avg_med_price`) |

### 3.1 BTF price formula (ACT/360 prepaid money-market)

AFT / CNO quote BTF rates as prepaid ACT/360 money-market rates. Full formula
and worked example: [`CALCULATION_METHODOLOGY.md`](CALCULATION_METHODOLOGY.md)
§8.1 (`get_act_360_bill_clean_price_pct_from_rate`).

### 3.2 OAT yield-from-price (when AFT omits the marginal rate)

Annual Act/Act ICMA (ISMA) compounded yield from clean price. Full cashflow /
Newton solve and worked example: [`CALCULATION_METHODOLOGY.md`](CALCULATION_METHODOLOGY.md)
§8.2 (`get_annual_bond_yield_pct_from_clean_price`).

---

## 4. Rates: what each country stores

| Instrument | `stop_out_rate_pct` | `realized_rate_pct` | `low_rate_pct` |
| --- | --- | --- | --- |
| 🇫🇷 OAT | Published marginal rate, else yield from stop price | Published weighted-average rate, else yield from average price | Not published → empty |
| 🇫🇷 BTF | Published marginal rate | Published weighted-average rate | Empty |
| 🇯🇵 Multiple-price JGB | Yield at lowest accepted price | Yield at weighted-average price | Empty |
| 🇯🇵 Uniform-price JGB | Highest accepted yield | Same as stop-out | Empty |
| 🇯🇵 T-bill | Yield at lowest accepted price | Yield at average price | Empty |
| 🇺🇸 Note / Bond | `high_yield` (award / UI **Auction rate**) | `avg_med_yield` (stored; not shown) | `low_yield` (UI **Lowest rate**) when present |
| 🇺🇸 Bill | `high_discnt_rate` (award / UI **Auction rate**) | `avg_med_discnt_rate` (stored; not shown) | `low_discnt_rate` (UI **Lowest rate**) when present |

France’s realized rate is a **published weighted-average rate**.
Japan’s realized rate on multiple-price JGBs is the **yield that corresponds to
the weighted-average price** (MOF publishes that yield directly). Those are
related but not the same construction: one averages rates, the other quotes the
yield of an averaged price.

---

## 5. Yield tail and US bid width

| Country | Metric |
| --- | --- |
| 🇫🇷 France | `yield_tail_bps` = `(marginal − weighted average) × 100` when both rates exist |
| 🇯🇵 Japan | `yield_tail_bps` = `(stop-out yield − average-price yield) × 100` when both exist; **0** on uniform-price JGBs once averages are filled from the clearing level |
| 🇺🇸 United States | `yield_tail_bps` always empty (WI market tail is not free). Page charts **bid width** = `(high − low) × 100` from `stop_out_rate_pct` and `low_rate_pct` |

On FR/JP, **Highest Price** is the price-side counterpart of stop-out rate, and **Auction Price** is the price-side counterpart of the WA / average-price yield (UI **Auction rate**). Neither AFT nor MOF publishes a separate best-accepted level for our `low_rate_pct` / `low_price` fields (Japan’s “lowest accepted price” is the stop/marginal price, already mapped to `stop_price`).

---

## 6. Amounts and bid-to-cover

| Country | Face amounts | Bid-to-cover |
| --- | --- | --- |
| 🇺🇸 US | USD face from Fiscal Data | Published ratio, else bid / allotted |
| 🇫🇷 FR | EUR face (AFT publishes millions) | Published ratio preferred; else bid / amount served (AFT ratio excludes NCT2 tops-ups when “amount served” is used) |
| 🇯🇵 JP | JPY face (JGB sheets in 億円; T-bill sheets in billion yen) | bid / allotted (MOF does not always publish the ratio) |

---

## 7. Tenor buckets

Cards and charts use a fixed set only:

`1M` / `3M` / `6M` / `12M` / `2Y` / `3Y` / `5Y` / `7Y` / `10Y` / `20Y` / `>20Y`

`12M` is the one-year zero-coupon / bill bucket (not a coupon `1Y`).

Allocation is **nearest remaining maturity** between `auction_date` and
`maturity_date` (365-day year anchors; `>20Y` is centered near 30Y). The
announced term label is kept for display but does **not** pick the bucket.

The France page hides the `2Y` card/chart tenor: AFT no longer runs a dedicated
~2Y OAT auction, so that slot stayed stuck on old history.

---

## 8. What we intentionally skip

- US TIPS and FRNs
- France inflation-linked OAT€i / OATi columns
- Japan floating-rate and inflation-indexed JGB sheets
- Liquidity-enhancement / non-price-competitive-only calendar lines when they are not a standard competitive auction identity
