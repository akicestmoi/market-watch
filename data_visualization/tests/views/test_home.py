"""Tests for the Market Watch landing page."""

from django.test import Client, TestCase

from core.testing import DjangoTemplateTestResponse, read_file_content

_EXPECTED_HTML: bytes = read_file_content(
    file_path="data_visualization/tests/mock_web_data/home/landing.html"
)


class TestHomeView(TestCase):
    """Test cases for home_view."""

    def setUp(self) -> None:
        """Set up test fixtures."""
        self.client: Client = Client()
        self.base_url: str = "/"

    def test_home_view_success(self) -> None:
        """
        GIVEN the Market Watch landing page
        WHEN accessing the root URL
        THEN the home template renders with Get started
        """
        response: DjangoTemplateTestResponse = self.client.get(path=self.base_url)
        assert response.status_code == 200
        assert response.content == _EXPECTED_HTML
