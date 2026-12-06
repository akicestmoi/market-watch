"""HTTP routes under /analysis/ for recap, chat, and article cache."""

from collections.abc import Sequence

from django.urls import URLPattern, path

from llm_analysis.views.analysis_cache import GetArticleAnalysisCacheView
from llm_analysis.views.article_extraction import ExtractArticleView
from llm_analysis.views.economic_analysis import (
    GenerateEconomicRecapView,
    GetEconomicRecapView,
)
from llm_analysis.views.llm_chat import AnalysisChatView
from llm_analysis.views.market_analysis import (
    GenerateDailyRecapView,
    GenerateWeeklyRecapView,
    GetDailyRecapView,
    GetWeeklyRecapView,
)

urlpatterns: Sequence[URLPattern] = [
    path(route="article", view=ExtractArticleView.as_view()),
    path(route="article-cache", view=GetArticleAnalysisCacheView.as_view()),
    path(route="chat", view=AnalysisChatView.as_view()),
    path(route="daily-recap", view=GetDailyRecapView.as_view()),
    path(route="daily-recap/generate", view=GenerateDailyRecapView.as_view()),
    path(route="economic-recap", view=GetEconomicRecapView.as_view()),
    path(route="economic-recap/generate", view=GenerateEconomicRecapView.as_view()),
    path(route="weekly-recap", view=GetWeeklyRecapView.as_view()),
    path(route="weekly-recap/generate", view=GenerateWeeklyRecapView.as_view()),
]
