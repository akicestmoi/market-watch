"""Banque de France, ECB QSA, and OECD EO calendar / series config."""

# ---------------------------------------------------------------------------
# Publication revision markers (JP / FR / EN calendar title fragments)
# ---------------------------------------------------------------------------
"""Title fragments that mark a revised / second-print release day.

Used when a calendar also prefers first-print titles (e.g. 速報) so both slots
stay on the rolling schedule for JP / FR / US sources.
"""

PUBLICATION_REVISION_MARKERS: tuple[str, ...] = (
    "改訂",
    "révisé",
    "révisée",
    "révision",
    "définitif",
    "définitive",
    "chiffres détaillés",
    "revised",
    "revision",
    "second estimate",
    "third estimate",
    "final",
    "detailed figures",
)

# ---------------------------------------------------------------------------
# Banque de France (Webstat) — national business surveys
# ---------------------------------------------------------------------------
"""Banque de France Webstat CSV catalog export for economic series."""

BANQUE_DE_FRANCE_WEBSTAT_CSV_URL: str = (
    "https://webstat.banque-france.fr/export/csv/fr/catalog"
)
# Manufacturing industry average capacity utilisation rate (SA / CVS), percent.
BANQUE_DE_FRANCE_MFG_CAPACITY_UTILISATION_DATASET: str = "CONJ"
BANQUE_DE_FRANCE_MFG_CAPACITY_UTILISATION_TICKER: str = (
    "CONJ.M.N01.S.IN.000CZ.TUTSM000.10"
)
# Manufacturing new orders — EMC solde d'opinion on MoM change in orders (SA / CVS).
# Neutral 0; above 0 = more firms report rising orders than falling (not a euro amount).
BANQUE_DE_FRANCE_MFG_NEW_ORDERS_TICKER: str = "CONJ.M.N01.S.IN.000CZ.CRTEM100.10"
# General-government debt-security cash financing (Webstat SC1, S.13 / 1300).
# Gross / net are published; redemptions = gross − net (derived).
BANQUE_DE_FRANCE_SC1_DATASET: str = "SC1"
BANQUE_DE_FRANCE_GG_DEBT_SECURITIES_GROSS_TICKER: str = (
    "SC1.Q.FR.1300.F33000.N.8.Z01.E.Z"
)
BANQUE_DE_FRANCE_GG_DEBT_SECURITIES_NET_TICKER: str = "SC1.Q.FR.1300.F33000.N.4.Z01.E.Z"
BANQUE_DE_FRANCE_GG_DEBT_SECURITIES_REDEMPTIONS_TICKER: str = (
    "gg_debt_securities_redemptions"
)
# EMC publication list (dates); Webstat has no release calendar API.
BANQUE_DE_FRANCE_EMC_PUBLICATIONS_URL: str = (
    "https://www.banque-france.fr/fr/publications-et-recherche/"
    "nos-principales-publications/enquete-mensuelle-de-conjoncture"
)
# Market-calendar EMC embargo clock (Europe/Paris); page dates have no hour.
BANQUE_DE_FRANCE_EMC_PARIS_RELEASE_HOUR: int = 8
BANQUE_DE_FRANCE_EMC_PARIS_RELEASE_MINUTE: int = 45
# French month labels on BdF publication cards → month number.
BANQUE_DE_FRANCE_FRENCH_MONTH_NUMBER_BY_NAME: dict[str, int] = {
    "janvier": 1,
    "février": 2,
    "fevrier": 2,
    "mars": 3,
    "avril": 4,
    "mai": 5,
    "juin": 6,
    "juillet": 7,
    "août": 8,
    "aout": 8,
    "septembre": 9,
    "octobre": 10,
    "novembre": 11,
    "décembre": 12,
    "decembre": 12,
}

# ---------------------------------------------------------------------------
# ECB — quarterly sector accounts release calendar
# ---------------------------------------------------------------------------
"""ECB QSA household / NFC press slots (Frankfurt local wall time)."""

ECB_QSA_RELEASE_CALENDAR_URL: str = (
    "https://www.ecb.europa.eu/press/calendars/statscal/eaa/html/stprfi.en.html"
)
# First household/NFC QSA press release title fragment on the calendar page.
ECB_QSA_HOUSEHOLD_RELEASE_TITLE_FRAGMENT: str = (
    "Euro area households and non-financial corporations"
)

# ---------------------------------------------------------------------------
# OECD — Economic Outlook known upcoming slots
# ---------------------------------------------------------------------------
"""OECD EO full-volume dates when the live media-advisory page is blocked.

Usage of tuple: (year, month, day, hour, minute) in Europe/Paris.
December 2026 slot from the public EO release calendar (06:00 Paris).
"""

OECD_ECONOMIC_OUTLOOK_PARIS_RELEASE_DATETIMES: list[tuple[int, int, int, int, int]] = [
    (2026, 12, 2, 6, 0),
]
