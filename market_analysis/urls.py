"""HTTP routes under /analysis/ for recap, chat, and article cache."""

from collections.abc import Sequence

from django.urls import URLPattern, path

from market_analysis.views.analysis_cache import GetArticleAnalysisCacheView
from market_analysis.views.article_extraction import ExtractArticleView
from market_analysis.views.llm_chat import AnalysisChatView
from market_analysis.views.market_analysis import (
    GenerateDailyRecapView,
    GetDailyRecapView,
)
from market_analysis.views.weekly_recap import (
    GenerateWeeklyRecapView,
    GetWeeklyRecapView,
)

urlpatterns: Sequence[URLPattern] = [
    path(route="recap", view=GetDailyRecapView.as_view()),
    path(route="recap/generate", view=GenerateDailyRecapView.as_view()),
    path(route="weekly-recap", view=GetWeeklyRecapView.as_view()),
    path(route="weekly-recap/generate", view=GenerateWeeklyRecapView.as_view()),
    path(route="chat", view=AnalysisChatView.as_view()),
    path(route="article-cache", view=GetArticleAnalysisCacheView.as_view()),
    path(route="article", view=ExtractArticleView.as_view()),
]
