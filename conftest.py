"""Root pytest hooks shared across all Django apps."""

import pytest
from django.urls import URLResolver, get_resolver

from market_analysis.services.llm_interaction import (
    Agent as LlmInteractionAgent,
)
from market_analysis.services.llm_interaction import (
    Tool as LlmInteractionTool,
)
from market_analysis.services.llm_market_recap.article_analysis import (
    Agent as ArticleAnalysisAgent,
)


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
    assert LlmInteractionAgent is not None
    assert ArticleAnalysisAgent is not None
    assert LlmInteractionTool is not None
