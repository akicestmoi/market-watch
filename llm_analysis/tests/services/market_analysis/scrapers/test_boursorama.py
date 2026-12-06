"""Tests for Boursorama close-wrap candidate collection."""

from core.models import LocationChoices
from llm_analysis.models import NewsSourceChoices
from llm_analysis.services.config import MARKET_CLOSE_TITLE_CUES_BY_SOURCE_REGION
from llm_analysis.services.market_analysis.scrapers.boursorama import (
    _BoursoramaCandidate,
    _collect_boursorama_candidates,
)


def test_collect_boursorama_candidates_prefers_close_over_open() -> None:
    """
    GIVEN Boursorama list HTML with Paris close and Wall Street open headlines
    WHEN _collect_boursorama_candidates is called with France close cues
    THEN only the Paris close wrap is kept
    """
    html: str = """
    <html><body>
      <ul>
        <li class="c-list-news__line">
          <span class="c-list-news__date">ven.</span>
          <div class="c-list-news__content">
            <p class="c-list-news__title">
              <a href="/bourse/actualites/la-bourse-de-paris-termine-en-hausse-1">
                La Bourse de Paris termine en hausse, portée par les résultats
              </a>
            </p>
            <strong class="c-source__name">AFP</strong>
          </div>
        </li>
        <li class="c-list-news__line">
          <p class="c-list-news__title">
            <a href="/bourse/actualites/wall-street-ouvre-en-baisse-2">
              Wall Street ouvre en baisse, plombée par Alphabet
            </a>
          </p>
          <strong class="c-source__name">Reuters</strong>
        </li>
        <li class="c-list-news__line">
          <p class="c-list-news__title">
            <a href="/bourse/actualites/l-europe-finit-en-baisse-3">
              L'Europe finit en baisse, l'IA fait plonger le Nasdaq de 3%
            </a>
          </p>
          <strong class="c-source__name">Reuters</strong>
        </li>
      </ul>
    </body></html>
    """
    candidates: list[_BoursoramaCandidate] = _collect_boursorama_candidates(
        html=html,
        close_cues=MARKET_CLOSE_TITLE_CUES_BY_SOURCE_REGION[
            (NewsSourceChoices.BOURSORAMA, LocationChoices.FR)
        ],
    )
    assert [
        (candidate.title, candidate.url, candidate.provider) for candidate in candidates
    ] == [
        (
            "La Bourse de Paris termine en hausse, portée par les résultats",
            "https://www.boursorama.com/bourse/actualites/la-bourse-de-paris-termine-en-hausse-1",
            "afp",
        )
    ]
