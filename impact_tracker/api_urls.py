
from django.urls import path

from .api_views import impact_summary

app_name = "impact_tracker_api"

urlpatterns = [
    path(
        "summary/",
        impact_summary,
        name="summary",
    ),
]
