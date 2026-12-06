"""Tests for The Edge Global+Markets scraper."""

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from llm_analysis.services.market_analysis.scrapers.common import ArticleLink
from llm_analysis.services.market_analysis.scrapers.the_edge import (
    _extract_the_edge_article_text,
    _parse_the_edge_global_markets_card,
)


def test_parse_the_edge_global_markets_card_for_kuala_lumpur_date() -> None:
    """
    GIVEN The Edge __NEXT_DATA__ with Global Markets flashes
    WHEN _parse_the_edge_global_markets_card is called for the KL publish date
    THEN the matching global wrap is returned and thematic non-wraps are skipped
    """
    kuala_lumpur: ZoneInfo = ZoneInfo(key="Asia/Kuala_Lumpur")
    created_ms: int = int(
        datetime(
            year=2026, month=10, day=30, hour=7, minute=16, tzinfo=kuala_lumpur
        ).timestamp()
        * 1000
    )
    thematic_ms: int = int(
        datetime(
            year=2026, month=10, day=30, hour=12, minute=0, tzinfo=kuala_lumpur
        ).timestamp()
        * 1000
    )
    next_data: dict[str, object] = {
        "props": {
            "pageProps": {
                "corporateData": [
                    {
                        "nid": 1,
                        "title": "Swiss stocks becoming a haven from AI fears",
                        "created": thematic_ms,
                        "flash": "Global Markets",
                        "alias": "node/1",
                    },
                    {
                        "nid": 823879,
                        "title": (
                            "Tech giants' spending spooks investors and "
                            "drives bond rally"
                        ),
                        "created": created_ms,
                        "flash": "Global Markets",
                        "alias": "node/823879",
                    },
                ]
            }
        }
    }
    html: str = (
        "<html><body>"
        f'<script id="__NEXT_DATA__" type="application/json">'
        f"{json.dumps(obj=next_data)}"
        "</script>"
        "</body></html>"
    )
    article_link: ArticleLink | None = _parse_the_edge_global_markets_card(
        html=html, reporting_date=date(year=2026, month=10, day=30)
    )
    assert article_link == ArticleLink(
        title="Tech giants' spending spooks investors and drives bond rally",
        url="https://theedgemalaysia.com/node/823879",
    )


def test_extract_the_edge_article_text_from_next_data() -> None:
    """
    GIVEN an Edge article page __NEXT_DATA__ with HTML content
    WHEN _extract_the_edge_article_text is called
    THEN the article body text is returned without page chrome
    """
    next_data: dict[str, object] = {
        "props": {
            "pageProps": {
                "data": {
                    "title": "Tech giants spending",
                    "content": (
                        "<div><p>LONDON/SINGAPORE (Oct 30): Tech shares slumped."
                        "</p><p>US bonds surged.</p></div>"
                    ),
                }
            }
        }
    }
    html: str = (
        "<html><body><nav>Ignore nav</nav>"
        f'<script id="__NEXT_DATA__" type="application/json">'
        f"{json.dumps(obj=next_data)}"
        "</script>"
        "</body></html>"
    )
    assert (
        _extract_the_edge_article_text(html=html)
        == "LONDON/SINGAPORE (Oct 30): Tech shares slumped.\nUS bonds surged."
    )
