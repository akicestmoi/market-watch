"""Home / landing page view."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render


def home_view(request: HttpRequest) -> HttpResponse:
    """Render the Market Watch landing page."""
    return render(request=request, template_name="home.html")
