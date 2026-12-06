"""Tests for the Newsquawk US Market Wrap scraper."""

from datetime import date

from llm_analysis.services.market_analysis.scrapers.common import ArticleLink
from llm_analysis.services.market_analysis.scrapers.newsquawk import (
    _parse_newsquawk_us_market_wrap_card,
)


def test_parse_newsquawk_us_market_wrap_for_date() -> None:
    """
    GIVEN Newsquawk headlines HTML with a dated US Market Wrap
    WHEN _parse_newsquawk_us_market_wrap_card is called for that date
    THEN the wrap card is returned
    """
    wrap_title: str = (
        "US Market Wrap: NDX briefly enters correction as weak tech earnings "
        "spark AI rout"
    )
    html: str = f"""
    <html><body>
      <article class="group">
        <a href="/headlines/other">
          <time datetime="2026-10-30T19:00:00.000Z">19:00</time>
          <h2>US FX Wrap: Dollar mixed</h2>
        </a>
      </article>
      <article class="group">
        <a href="/headlines/ndx-briefly-enters-correction">
          <time datetime="2026-10-30T20:32:10.000Z">20:32</time>
          <h2>{wrap_title}</h2>
        </a>
      </article>
    </body></html>
    """
    article_link: ArticleLink | None = _parse_newsquawk_us_market_wrap_card(
        html=html, reporting_date=date(year=2026, month=10, day=30)
    )
    assert article_link == ArticleLink(
        title="US Market Wrap: NDX briefly enters correction as weak tech "
        "earnings spark AI rout",
        url="https://www.newsquawk.com/headlines/ndx-briefly-enters-correction",
    )
