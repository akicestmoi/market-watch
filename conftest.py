"""Root pytest hooks shared across all Django apps."""

import pytest
from django.urls import URLResolver, get_resolver

import market_analysis.services.llm_interaction as llm_interaction
import market_analysis.services.llm_market_recap.article_analysis as article_analysis


@pytest.fixture(scope="session", autouse=True)
def preload_django_urlconf_and_pydantic_ai() -> None:
    """Import URLConf and lazy 'pydantic_ai' symbols before any freezegun patch.

    Loading these under '@freeze_time' can make 'pydantic_ai' build
    'TypeAdapter[datetime](type=datetime)' against freezegun's 'FakeDatetime' and fail.
    Warm them once with real 'datetime' for the whole suite.
    """
    url_resolver: URLResolver = get_resolver()
    _ = url_resolver.urlconf_module
    # Lazy 'Agent' / 'Tool' stay unloaded after URLConf; force them now.
    assert article_analysis.Agent is not None
    assert llm_interaction.Agent is not None
    assert llm_interaction.Tool is not None
