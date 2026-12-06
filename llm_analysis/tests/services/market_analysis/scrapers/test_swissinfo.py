"""Tests for the Swissinfo scraper."""

from datetime import date

from llm_analysis.services.market_analysis.scrapers.common import ArticleLink
from llm_analysis.services.market_analysis.scrapers.swissinfo import (
    _parse_swissinfo_market_wrap_card,
)


def test_parse_swissinfo_market_wrap_for_date() -> None:
    """
    GIVEN Swissinfo listing HTML with Markets Wrap cards on multiple dates
    WHEN _parse_swissinfo_market_wrap_card is called for a target date
    THEN the Markets Wrap card for that date is returned
    """
    html: str = """
    <html><body>
      <article class="teaser-wide-card">
        <h3 class="teaser-wide-card__title">Other story</h3>
        <time class="teaser-wide-card__published" datetime="2026-10-23T10:00:00+02:00">
          Oct 23, 2026
        </time>
        <a class="teaser-wide-card__link" href="https://www.swissinfo.ch/eng/other/1"></a>
      </article>
      <article class="teaser-wide-card">
        <h3 class="teaser-wide-card__title">
          Stocks Fall as Oil Rally Keeps a Lid on Treasuries: Markets Wrap
        </h3>
        <time class="teaser-wide-card__published" datetime="2026-10-23T22:05:55+02:00">
          Oct 23, 2026
        </time>
        <a class="teaser-wide-card__link"
           href="https://www.swissinfo.ch/eng/stocks-fall-as-oil-rally-keeps-a-lid-on-treasuries%3a-markets-wrap/92260391">
        </a>
      </article>
      <article class="teaser-wide-card">
        <h3 class="teaser-wide-card__title">Older Markets Wrap</h3>
        <time class="teaser-wide-card__published" datetime="2026-10-22T22:00:00+02:00">
          Oct 22, 2026
        </time>
        <a class="teaser-wide-card__link"
           href="https://www.swissinfo.ch/eng/older-markets-wrap/1"></a>
      </article>
    </body></html>
    """
    article_link: ArticleLink | None = _parse_swissinfo_market_wrap_card(
        html=html, reporting_date=date(year=2026, month=10, day=23)
    )
    assert article_link == ArticleLink(
        title="Stocks Fall as Oil Rally Keeps a Lid on Treasuries: Markets Wrap",
        url="https://www.swissinfo.ch/eng/"
        "stocks-fall-as-oil-rally-keeps-a-lid-on-treasuries%3a-markets-wrap/92260391",
    )


def test_parse_swissinfo_market_wrap_maps_overnight_publish_to_us_session_date() -> (
    None
):
    """
    GIVEN a Markets Wrap published early Saturday morning in Europe
    WHEN _parse_swissinfo_market_wrap_card is called for the Friday US session
    THEN that overnight wrap is returned
    """
    html: str = """
    <html><body>
      <article class="teaser-wide-card">
        <h3 class="teaser-wide-card__title">
          Stocks Slump as Wall Street Gets AI Wake-Up Call: Markets Wrap
        </h3>
        <time class="teaser-wide-card__published" datetime="2026-10-31T01:32:36+01:00">
          October 31, 2026 - 01:32
        </time>
        <a class="teaser-wide-card__link"
           href="https://www.swissinfo.ch/eng/stocks-slump-as-wall-street-gets-ai-wake-up-call%3a-markets-wrap/92299351">
        </a>
      </article>
    </body></html>
    """
    article_link: ArticleLink | None = _parse_swissinfo_market_wrap_card(
        html=html, reporting_date=date(year=2026, month=10, day=30)
    )
    assert article_link == ArticleLink(
        title="Stocks Slump as Wall Street Gets AI Wake-Up Call: Markets Wrap",
        url="https://www.swissinfo.ch/eng/"
        "stocks-slump-as-wall-street-gets-ai-wake-up-call%3a-markets-wrap/92299351",
    )
