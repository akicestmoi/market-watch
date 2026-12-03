"""INSEE BDM series CSV download and calendar config."""

from economic_overview.models.economic_indicators import (
    EconomicPublicationFrequencyChoices,
)

# ---------------------------------------------------------------------------
# INSEE
# ---------------------------------------------------------------------------
"""INSEE BDM series CSV download: frequency → ZIP member basename and URL template."""

INSEE_SERIES_CSV_URL_TEMPLATE: str = "https://bdm.insee.fr/series/{ticker}/csv"
# INSEE publication schedule (agenda-diffusion) search endpoint.
INSEE_PUBLICATION_SCHEDULE_URL: str = "https://www.insee.fr/fr/agenda-diffusion"
# ZIP member basename (no '.csv') for the values file inside each BDM series ZIP.
INSEE_CSV_NAME_BY_FREQUENCY: dict[EconomicPublicationFrequencyChoices, str] = {
    EconomicPublicationFrequencyChoices.MONTHLY: "valeurs_mensuelles",
    EconomicPublicationFrequencyChoices.QUARTERLY: "valeurs_trimestrielles",
    EconomicPublicationFrequencyChoices.ANNUAL: "valeurs_annuelles",
}


# Derived France household tickers (INSEE levels).
INSEE_RDB_NOMINAL_TICKER: str = "011794746"
INSEE_HH_FCE_CURRENT_PRICE_TICKER: str = "011794863"
INSEE_HH_FCE_CHAINED_VOLUME_TICKER: str = "011794864"
INSEE_REAL_RDB_TICKER: str = "011794746_real"


# Seeded 'technical_name' → one or more INSEE agenda labels (EN / FR).
# Usage of tuple: fixed ordered agenda titles whose release days are all kept.
INSEE_CALENDAR_TITLES_BY_TECHNICAL_NAME: dict[str, tuple[str, ...]] = {
    "Industrial producer price indices": (
        "Industrial Producer and Import Price Indices",
    ),
    # Keep first-estimate and detailed / revised national-accounts slots.
    "Quarterly national accounts - first estimate": (
        "Quarterly national accounts - first estimate",
        "Quarterly national accounts - detailed figures",
        "Comptes nationaux trimestriels - première estimation",
        "Comptes nationaux trimestriels - résultats détaillés",
    ),
    "Comptes nationaux trimestriels": (
        "Quarterly national accounts - first estimate",
        "Quarterly national accounts - detailed figures",
        "Comptes nationaux trimestriels - première estimation",
        "Comptes nationaux trimestriels - résultats détaillés",
    ),
    "Turnover in retail trade": ("Sales volume in wholesale and retail trade",),
    "General government expenditure": (
        "Debt of the general government according to the Maastricht definition",
    ),
    "General government revenue": (
        "Debt of the general government according to the Maastricht definition",
    ),
    "General government interest paid": (
        "Debt of the general government according to the Maastricht definition",
    ),
    "Net lending (+) or net borrowing (-) of general government": (
        "Debt of the general government according to the Maastricht definition",
    ),
}
