"""Tests for the Boursier scraper."""

from llm_analysis.services.market_analysis.scrapers.boursier import (
    _parse_boursier_cloture_link,
)
from llm_analysis.services.market_analysis.scrapers.common import ArticleLink


def test_parse_boursier_cloture_link() -> None:
    """
    GIVEN a Boursier listing page HTML with a Clôture Paris link
    WHEN _parse_boursier_cloture_link is called
    THEN the Clôture Paris article URL and title are returned
    """
    cloture_href: str = (
        "/actualites/news/cloture-paris-le-cac-40-en-baisse-kering-et-safran-"
        "chutent-996757.html"
    )
    html: str = f"""
    <html><body>
      <a href="/actualites/news/autre-996000.html">Autre titre</a>
      <a href="{cloture_href}">
        Clôture Paris: le CAC 40 en baisse, Kering et Safran chutent
      </a>
    </body></html>
    """
    article_link: ArticleLink | None = _parse_boursier_cloture_link(
        html=html, base_url="https://www.boursier.com/actualites/news-du-jour/20261023"
    )
    assert article_link is not None
    assert article_link["url"].endswith("996757.html")
    assert article_link["title"].startswith("Clôture Paris")
